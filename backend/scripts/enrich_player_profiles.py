"""Enrich the players collection with verified biographical metadata and photos.

Repeatable, non-destructive steps:

1. ``collect`` -- resolve players via an ID-only chain (Cricsheet id -> Cricsheet
   register ESPNcricinfo id -> Wikidata ``wdt:P2697`` -> English Wikipedia
   sitelink), cache the infobox wikitext, resolve the Wikidata ``wdt:P18``
   image -> Wikimedia Commons file page + imageinfo, and build the curated
   metadata file. Unmatched or ambiguous players are reported separately and
   never merged by name. Existing player documents and statistics are never
   modified here.
2. ``build`` -- rebuild the metadata file from the cached snapshot and index
   without any network access. Idempotent.
3. ``apply`` -- merge metadata into MongoDB ``players`` documents idempotently.
   Verified values only fill missing fields; a verified value is never
   overwritten by a missing or conflicting value. Supports ``--dry-run``.

The photo steps are restricted to players that already have enriched profile
metadata (``collect --photos`` / ``collect --photos-only``); the other players
are never scanned for photographs.

Sources: English Wikipedia (CC BY-SA 4.0) via the MediaWiki API, Wikidata (CC0)
for sitelinks and image (P18) statements, Wikimedia Commons for image info,
Cricsheet register (ODbL) for identity mapping. Cricsheet match statistics
remain untouched.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import io
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterable, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pymongo import ASCENDING
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import Settings
from app.db.mongodb import close_mongodb, initialize_mongodb
from app.services.player_profile import (
    PHOTO_SOURCE,
    PROFILE_SOURCE,
    commons_filename_from_url,
    profile_from_infobox,
    verify_photo_candidate,
)
from scripts.init_mongodb import DATABASE_NAME

USER_AGENT = "BeyondXiEnrichment/1.0 (local development)"
DEFAULT_CACHE_DIR = PROJECT_ROOT / "data" / "external" / "player_profiles"
REGISTER_URL = "https://cricsheet.org/register/people.csv"
WIKIDATA_ENDPOINT = "https://query.wikidata.org/sparql"
COMMONS_API_ENDPOINT = "https://commons.wikimedia.org/w/api.php"
REQUEST_DELAY_SECONDS = 1.0
TOP_CANDIDATE_LIMIT = 200
# Width requested from Commons for the photo displayed in the profile header.
PHOTO_THUMB_WIDTH = 320
# Wikimedia asks API clients to send a descriptive User-Agent and stay well
# under one request per second for batch queries.
COMMONS_BATCH_SIZE = 40

PROFILE_FIELDS = (
    "country",
    "date_of_birth",
    "playing_role",
    "batting_style",
    "bowling_style",
)
PROVENANCE_FIELDS = (
    "profile_source",
    "profile_source_id",
    "profile_source_url",
    "profile_verified_at",
)
PHOTO_FIELDS = (
    "photo_url",
    "photo_source",
    "photo_source_url",
    "photo_license",
    "photo_license_url",
    "photo_attribution",
    "photo_description",
    "photo_verified_at",
)
# A photograph is only considered complete when these fields are present.
PHOTO_REQUIRED_FIELDS = (
    "photo_url",
    "photo_source",
    "photo_source_url",
    "photo_license",
)


# --------------------------------------------------------------------------
# HTTP helpers (rate-limited, retrying on transient failures)
# --------------------------------------------------------------------------


def _http_request(
    url: str,
    *,
    data: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 60,
    attempts: int = 6,
) -> bytes:
    request_headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
    if headers:
        request_headers.update(headers)
    for attempt in range(attempts):
        request = urllib.request.Request(url, data=data, headers=request_headers)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            if error.code in (429, 500, 502, 503, 504) and attempt < attempts - 1:
                time.sleep(REQUEST_DELAY_SECONDS * (attempt + 1) * 3)
                continue
            raise
        except urllib.error.URLError:
            if attempt < attempts - 1:
                time.sleep(REQUEST_DELAY_SECONDS * (attempt + 1) * 3)
                continue
            raise
    raise RuntimeError("request failed")


def fetch_json(url: str, *, params: dict[str, str] | None = None) -> dict[str, Any]:
    if params:
        url = url + "?" + urllib.parse.urlencode(params)
    return json.loads(_http_request(url).decode("utf-8"))


def sparql(query: str) -> list[dict[str, str]]:
    body = urllib.parse.urlencode({"query": query, "format": "json"}).encode("utf-8")
    for attempt in range(6):
        try:
            raw = _http_request(
                WIKIDATA_ENDPOINT,
                data=body,
                headers={
                    "Accept": "application/sparql-results+json",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                timeout=120,
                attempts=1,
            )
            return json.loads(raw.decode("utf-8"))["results"]["bindings"]
        except urllib.error.HTTPError as error:
            if error.code == 429 and attempt < 5:
                time.sleep(REQUEST_DELAY_SECONDS * (attempt + 1) * 5)
                continue
            raise
        except urllib.error.URLError:
            if attempt < 5:
                time.sleep(REQUEST_DELAY_SECONDS * (attempt + 1) * 5)
                continue
            raise
    raise RuntimeError("sparql request failed")


def fetch_register() -> dict[str, dict[str, str]]:
    """Fetch the Cricsheet people register keyed by Cricsheet identifier."""
    raw = _http_request(REGISTER_URL).decode("utf-8")
    return {
        row["identifier"]: row
        for row in csv.DictReader(io.StringIO(raw))
        if row.get("identifier")
    }


def sparql_cricinfo_to_article(cricinfo_ids: Iterable[str]) -> dict[str, str]:
    """Map ESPNcricinfo ID -> English Wikipedia article title via Wikidata.

    An ESPNcricinfo ID that maps to more than one English article is dropped
    (treated as ambiguous) rather than resolving to an arbitrary page.
    """
    ids = sorted({value for value in cricinfo_ids if value})
    mapping: dict[str, str] = {}
    conflicted: set[str] = set()
    for start in range(0, len(ids), 50):
        chunk = ids[start : start + 50]
        values = " ".join(f'"{value}"' for value in chunk)
        query = f"""
SELECT ?cricinfo ?article WHERE {{
  VALUES ?cricinfo {{ {values} }}
  ?person wdt:P2697 ?cricinfo .
  ?article schema:about ?person ;
           schema:isPartOf <https://en.wikipedia.org/> .
}}"""
        for row in sparql(query):
            cricinfo = row["cricinfo"]["value"]
            if cricinfo in conflicted:
                continue
            article_url = row["article"]["value"]
            title = urllib.parse.unquote(article_url.rsplit("/", 1)[-1]).replace(
                "_", " "
            )
            existing = mapping.get(cricinfo)
            if existing is not None and existing != title:
                conflicted.add(cricinfo)
                mapping.pop(cricinfo, None)
                continue
            mapping[cricinfo] = title
        if start + 50 < len(ids):
            time.sleep(REQUEST_DELAY_SECONDS * 2)
    return mapping


def sparql_cricinfo_to_image(
    cricinfo_ids: Iterable[str],
    expected_articles: dict[str, str] | None = None,
) -> tuple[dict[str, dict[str, str]], set[str]]:
    """Map ESPNcricinfo ID -> Wikidata P18 image statement via ``wdt:P2697``.

    The query returns the Wikidata entity and the English Wikipedia sitelink
    for each ESPNcricinfo ID so the identity can be cross-checked against the
    already-enriched article (``expected_articles``).

    An ESPNcricinfo ID that maps to more than one Wikidata entity or article is
    dropped as ambiguous. Entities without an image or without an English
    Wikipedia sitelink are omitted, as are entities whose sitelink disagrees
    with the already-verified article.

    Returns ``(mapping, ambiguous_ids)`` where ``mapping`` is
    ``{cricinfo_id: {"file_name": str, "wikidata_id": str}}`` and
    ``ambiguous_ids`` are ESPNcricinfo IDs that were dropped as ambiguous.
    """
    ids = sorted({value for value in cricinfo_ids if value})
    images: dict[str, dict[str, str]] = {}
    persons: dict[str, set[str]] = {}
    conflicted: set[str] = set()
    for start in range(0, len(ids), 50):
        chunk = ids[start : start + 50]
        values = " ".join(f'"{value}"' for value in chunk)
        query = f"""
SELECT ?cricinfo ?person ?article ?image WHERE {{
  VALUES ?cricinfo {{ {values} }}
  ?person wdt:P2697 ?cricinfo .
  OPTIONAL {{
    ?article schema:about ?person ;
             schema:isPartOf <https://en.wikipedia.org/> .
  }}
  OPTIONAL {{ ?person wdt:P18 ?image . }}
}}"""
        rows = sparql(query)
        for row in rows:
            cricinfo = row["cricinfo"]["value"]
            person_url = row.get("person", {}).get("value", "")
            entity_id = person_url.rsplit("/", 1)[-1]
            persons.setdefault(cricinfo, set()).add(entity_id)
            article_url = row.get("article", {}).get("value")
            if article_url:
                title = urllib.parse.unquote(article_url.rsplit("/", 1)[-1]).replace(
                    "_", " "
                )
                expected = (expected_articles or {}).get(cricinfo)
                if expected is not None and title != expected:
                    conflicted.add(cricinfo)
                    images.pop(cricinfo, None)
                    continue
            image_url = row.get("image", {}).get("value")
            if not image_url:
                continue
            file_name = commons_filename_from_url(image_url)
            if not file_name:
                continue
            existing = images.get(cricinfo)
            if existing is not None and existing["file_name"] != file_name:
                # Several images on one entity is ambiguous: skip rather than pick.
                conflicted.add(cricinfo)
                images.pop(cricinfo, None)
                continue
            images[cricinfo] = {"file_name": file_name, "wikidata_id": entity_id}
        if start + 50 < len(ids):
            time.sleep(REQUEST_DELAY_SECONDS * 2)
    ambiguous = {cricinfo for cricinfo, entities in persons.items() if len(entities) > 1}
    conflicted |= ambiguous & set(images)
    return (
        {
            cricinfo: value
            for cricinfo, value in images.items()
            if cricinfo not in conflicted
        },
        conflicted,
    )


def fetch_commons_imageinfo(file_names: Iterable[str]) -> dict[str, dict[str, Any]]:
    """Fetch imageinfo/extmetadata from Commons for each file name.

    Results are keyed by the exact file name that was requested (before API
    normalisation) so the cache stays tied to the Wikidata P18 value. Files the
    API reports as missing are stored as-is so build can report them.
    """
    unique = list(dict.fromkeys(name for name in file_names if name))
    result: dict[str, dict[str, Any]] = {}
    for start in range(0, len(unique), COMMONS_BATCH_SIZE):
        chunk = unique[start : start + COMMONS_BATCH_SIZE]
        data = fetch_json(
            COMMONS_API_ENDPOINT,
            params={
                "action": "query",
                "titles": "|".join(f"File:{name}" for name in chunk),
                "prop": "imageinfo",
                "iiprop": "url|size|mime|extmetadata",
                "iiurlwidth": str(PHOTO_THUMB_WIDTH),
                "format": "json",
                "formatversion": "2",
            },
        )
        query = data.get("query", {})
        normalized = {
            item.get("from"): item.get("to") for item in query.get("normalized", [])
        }
        by_title = {
            page.get("title"): page
            for page in query.get("pages", [])
            if isinstance(page, dict)
        }
        for name in chunk:
            wanted = f"File:{name}"
            resolved = normalized.get(wanted, wanted)
            page = by_title.get(resolved)
            if page is None:
                # Title normalisation may have changed the namespace prefix.
                for candidate_title, candidate in by_title.items():
                    if (
                        isinstance(candidate_title, str)
                        and candidate_title.replace("_", " ").casefold()
                        == resolved.replace("_", " ").casefold()
                    ):
                        page = candidate
                        break
            if page is None:
                result[name] = {"query": {"pages": []}}
            else:
                result[name] = {"query": {"pages": [page]}}
        if start + COMMONS_BATCH_SIZE < len(unique):
            time.sleep(REQUEST_DELAY_SECONDS)
    return result


def fetch_page_wikitexts(titles: Sequence[str]) -> dict[str, str]:
    """Fetch the lead-section wikitext for each title in small batches."""
    result: dict[str, str] = {}
    titles = list(dict.fromkeys(titles))
    for start in range(0, len(titles), 20):
        chunk = titles[start : start + 20]
        data = fetch_json(
            "https://en.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "titles": "|".join(chunk),
                "redirects": "1",
                "prop": "revisions",
                "rvprop": "content",
                "rvslots": "main",
                "rvsection": "0",
                "format": "json",
                "formatversion": "2",
            },
        )
        query = data.get("query", {})
        normalized = {
            item["from"]: item["to"] for item in query.get("normalized", [])
        }
        redirects = {item["from"]: item["to"] for item in query.get("redirects", [])}
        pages_by_title: dict[str, dict[str, Any]] = {
            page["title"]: page
            for page in query.get("pages", [])
            if "missing" not in page
        }
        for title in chunk:
            resolved = normalized.get(title, title)
            resolved = redirects.get(resolved, resolved)
            page = pages_by_title.get(resolved)
            if page is None:
                continue
            revisions = page.get("revisions") or []
            if not revisions:
                continue
            content = revisions[0].get("slots", {}).get("main", {}).get("content", "")
            if content:
                result[title] = content
        time.sleep(REQUEST_DELAY_SECONDS)
    return result


# --------------------------------------------------------------------------
# Building the curated metadata file
# --------------------------------------------------------------------------


def _photo_from_sources(
    wikitext: str | None,
    image_statement: dict[str, Any] | None,
    commons_info: dict[str, dict[str, Any]] | None,
    *,
    verified_at: str,
) -> tuple[dict[str, str | None] | None, str | None]:
    """Resolve a verified photo record from cached P18 + Commons payloads."""
    if not image_statement:
        return None, "no Wikidata P18 image statement"
    file_name = image_statement.get("file_name")
    if not isinstance(file_name, str) or not file_name:
        return None, "no Commons file name in Wikidata P18"
    payload = (commons_info or {}).get(file_name)
    photo, reason = verify_photo_candidate(
        wikitext, payload, file_name, verified_at=verified_at
    )
    if photo is None:
        return None, reason or "photo verification failed"
    record = photo.as_dict()
    record["photo_identity_resolution"] = (
        "cricsheet->cricinfo->wikidata:P2697->wikidata:P18"
    )
    wikidata_id = image_statement.get("wikidata_id")
    if wikidata_id:
        record["photo_identity_resolution"] += f":{wikidata_id}"
    if photo.infobox_image_match is not None:
        record["infobox_image_match"] = photo.infobox_image_match
    return record, None


def build_metadata(
    players: Sequence[dict[str, Any]],
    cricinfo_ids_by_player: dict[str, str],
    cricinfo_to_article: dict[str, str],
    title_to_wikitext: dict[str, str],
    *,
    verified_at: str | None = None,
    cricinfo_to_image: dict[str, dict[str, str]] | None = None,
    commons_imageinfo: dict[str, dict[str, Any]] | None = None,
    ambiguous_image_ids: set[str] | None = None,
) -> dict[str, Any]:
    """Build the metadata document using the ID chain only.

    ``cricinfo_ids_by_player`` maps canonical Cricsheet player_id -> ESPNcricinfo
    id (from the Cricsheet register). Identity is only ever resolved by ID;
    names are never used for matching.

    When ``cricinfo_to_image`` (Wikidata P18) and ``commons_imageinfo`` (cached
    Commons imageinfo payloads keyed by file name) are supplied, each enriched
    record also receives verified photo fields. Players without a usable image
    are listed in ``photos_missing``; players whose photo failed verification
    are listed in ``photo_skipped``. Photo failure never removes a record.
    """
    records: dict[str, dict[str, Any]] = {}
    unmatched: list[dict[str, Any]] = []
    ambiguous: list[dict[str, Any]] = []
    skipped_non_cricket: list[dict[str, Any]] = []
    photo_skipped: list[dict[str, Any]] = []
    photos_missing: list[dict[str, Any]] = []
    verified_at = verified_at or datetime.now(timezone.utc).replace(
        microsecond=0
    ).isoformat()

    for player in players:
        player_id = player["player_id"]
        source_names = list(player.get("source_names") or [])
        cricinfo_id = (cricinfo_ids_by_player.get(player_id) or "").strip()
        if not cricinfo_id:
            unmatched.append(
                {
                    "player_id": player_id,
                    "source_names": source_names,
                    "reason": "no ESPNcricinfo mapping in Cricsheet register",
                }
            )
            continue
        title = cricinfo_to_article.get(cricinfo_id)
        if not title:
            unmatched.append(
                {
                    "player_id": player_id,
                    "source_names": source_names,
                    "reason": "no unambiguous English Wikipedia article for ESPNcricinfo id",
                    "cricinfo_id": cricinfo_id,
                }
            )
            continue
        wikitext = title_to_wikitext.get(title)
        if wikitext is None:
            unmatched.append(
                {
                    "player_id": player_id,
                    "source_names": source_names,
                    "reason": f"Wikipedia article not fetched: {title}",
                }
            )
            continue
        profile, warnings = profile_from_infobox(wikitext)
        if "not a cricket infobox" in warnings:
            skipped_non_cricket.append(
                {
                    "player_id": player_id,
                    "source_names": source_names,
                    "article": title,
                }
            )
            continue
        if profile.as_dict() == {
            "country": None,
            "date_of_birth": None,
            "playing_role": None,
            "batting_style": None,
            "bowling_style": None,
        }:
            ambiguous.append(
                {
                    "player_id": player_id,
                    "source_names": source_names,
                    "article": title,
                    "warnings": warnings,
                    "reason": "no usable infobox fields",
                }
            )
            continue
        record: dict[str, Any] = {
            "fields": profile.as_dict(),
            "profile_source": PROFILE_SOURCE,
            "profile_source_id": title,
            "profile_source_url": "https://en.wikipedia.org/wiki/"
            + urllib.parse.quote(title.replace(" ", "_")),
            "profile_verified_at": verified_at,
            "identity_resolution": (
                f"cricsheet->cricinfo:{cricinfo_id}->wikidata:P2697"
            ),
            "warnings": warnings,
        }
        if cricinfo_to_image is not None:
            image_statement = cricinfo_to_image.get(cricinfo_id)
            if cricinfo_id in (ambiguous_image_ids or set()):
                photo_skipped.append(
                    {
                        "player_id": player_id,
                        "source_names": source_names,
                        "cricinfo_id": cricinfo_id,
                        "article": title,
                        "reason": "ambiguous Wikidata entity or image",
                    }
                )
            elif image_statement is None:
                photos_missing.append(
                    {
                        "player_id": player_id,
                        "source_names": source_names,
                        "cricinfo_id": cricinfo_id,
                        "article": title,
                        "reason": "no Wikidata P18 image statement",
                    }
                )
            else:
                photo_fields, reason = _photo_from_sources(
                    wikitext,
                    image_statement,
                    commons_imageinfo,
                    verified_at=verified_at,
                )
                if photo_fields is not None:
                    record.update(photo_fields)
                else:
                    photo_skipped.append(
                        {
                            "player_id": player_id,
                            "source_names": source_names,
                            "cricinfo_id": cricinfo_id,
                            "article": title,
                            "commons_file": image_statement.get("file_name"),
                            "reason": reason,
                        }
                    )
        records[player_id] = record

    return {
        "profile_source": PROFILE_SOURCE,
        "generated_at": verified_at,
        "methods": {
            "identity": "Cricsheet register key_cricinfo -> Wikidata P2697 -> English Wikipedia sitelink",
            "profile": "English Wikipedia {{Infobox cricketer}} via MediaWiki API",
            "photo": (
                "Cricsheet register key_cricinfo -> Wikidata P2697 -> Wikidata P18 -> "
                "Wikimedia Commons imageinfo / extmetadata"
            ),
        },
        "records": records,
        "unmatched": unmatched,
        "ambiguous": ambiguous,
        "skipped_non_cricket": skipped_non_cricket,
        "photos_missing": photos_missing,
        "photo_skipped": photo_skipped,
    }


def cricinfo_ids_by_player(
    players: Sequence[dict[str, Any]],
    register: dict[str, dict[str, str]],
) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for player in players:
        row = register.get(player["player_id"]) or {}
        cricinfo_id = (row.get("key_cricinfo") or "").strip()
        if cricinfo_id:
            mapping[player["player_id"]] = cricinfo_id
    return mapping


def summarize_metadata(metadata: dict[str, Any]) -> dict[str, Any]:
    records = metadata.get("records", {})
    verified_photos = sum(
        1
        for record in records.values()
        if all(record.get(field) for field in PHOTO_REQUIRED_FIELDS)
    )
    incomplete_licensing = sum(
        1
        for record in records.values()
        if record.get("photo_url")
        and not (
            record.get("photo_license")
            and record.get("photo_source_url")
            and record.get("photo_attribution")
            and record.get("photo_license_url")
        )
    )
    missing_attribution = sum(
        1
        for record in records.values()
        if record.get("photo_url") and not record.get("photo_attribution")
    )
    missing_license_url = sum(
        1
        for record in records.values()
        if record.get("photo_url") and not record.get("photo_license_url")
    )
    photo_skip_reasons: dict[str, int] = {}
    for item in metadata.get("photo_skipped", []):
        reason = str(item.get("reason") or "unknown")
        photo_skip_reasons[reason] = photo_skip_reasons.get(reason, 0) + 1
    return {
        "records": len(records),
        "unmatched": len(metadata.get("unmatched", [])),
        "ambiguous": len(metadata.get("ambiguous", [])),
        "skipped_non_cricket": len(metadata.get("skipped_non_cricket", [])),
        "field_coverage": {
            field: sum(
                1 for record in records.values() if record["fields"].get(field)
            )
            for field in PROFILE_FIELDS
        },
        "photo": {
            "eligible_players": len(records),
            "verified_photos": verified_photos,
            "without_photo": len(records) - verified_photos,
            "skipped_identity_or_image": len(metadata.get("photo_skipped", [])),
            "skip_reasons": photo_skip_reasons,
            "incomplete_licensing": incomplete_licensing,
            "missing_attribution": missing_attribution,
            "missing_license_url": missing_license_url,
        },
    }


async def _list_players(
    database: AsyncDatabase[dict[str, Any]],
    *,
    scope: str,
) -> list[dict[str, Any]]:
    if scope == "top":
        top_ids: list[str] = []
        for field in ("batting_runs", "bowling_wickets"):
            cursor = (
                database["player_statistics"]
                .find(
                    {
                        "source_table": "player_career_statistics",
                        "format": "all",
                        "super_over": False,
                        field: {"$ne": None},
                    },
                    {"_id": False, "player_id": True},
                )
                .sort(field, -1)
                .limit(TOP_CANDIDATE_LIMIT)
            )
            top_ids.extend([document["player_id"] async for document in cursor])
        unique_ids = list(dict.fromkeys(top_ids))
        cursor = database["players"].find(
            {"player_id": {"$in": unique_ids}},
            {"_id": False, "player_id": True, "source_names": True},
        ).sort("player_id", ASCENDING)
        return [document async for document in cursor]
    cursor = database["players"].find(
        {},
        {"_id": False, "player_id": True, "source_names": True},
    ).sort("player_id", ASCENDING)
    return [document async for document in cursor]


# --------------------------------------------------------------------------
# Idempotent MongoDB apply
# --------------------------------------------------------------------------


def merge_profile(
    existing: dict[str, Any],
    candidate: dict[str, Any],
) -> tuple[dict[str, Any], bool]:
    """Merge a curated record into an existing player profile document.

    - Verified values fill only currently missing fields.
    - Existing verified values from a different source are never overwritten.
    - A candidate null never clears an existing value.
    - Same-source re-runs update changed verified values and provenance.
    - Returns the ``$set`` payload and whether anything changed.
    """
    updates: dict[str, Any] = {}
    existing_source = existing.get("profile_source")
    existing_source_id = existing.get("profile_source_id")
    candidate_source = candidate.get("profile_source")
    candidate_source_id = candidate.get("profile_source_id")
    same_source = (
        existing_source in (None, candidate_source)
        and existing_source_id in (None, candidate_source_id)
    )

    if not same_source:
        for field in PROFILE_FIELDS:
            candidate_value = candidate.get(field)
            if existing.get(field) is None and candidate_value is not None:
                updates[field] = candidate_value
        return updates, bool(updates)

    for field in PROFILE_FIELDS:
        existing_value = existing.get(field)
        candidate_value = candidate.get(field)
        if candidate_value is None:
            continue
        if existing_value != candidate_value:
            updates[field] = candidate_value

    if existing_source is None and candidate_source is not None and not updates:
        # No profile values are being added; keep provenance off entirely.
        return {}, False
    for field in PROVENANCE_FIELDS:
        candidate_value = candidate.get(field)
        if candidate_value is not None and existing.get(field) != candidate_value:
            updates[field] = candidate_value
    return updates, bool(updates)


def merge_profile_photo(
    existing: dict[str, Any],
    candidate: dict[str, Any],
) -> tuple[dict[str, Any], bool]:
    """Merge verified photo fields into an existing player document.

    - A verified candidate never replaces a photo already verified from a
      different source (``photo_source`` mismatch) unless that field is absent.
    - A missing or invalid candidate (no ``photo_url`` or no licence) never
      clears an existing verified photo.
    - Same-source re-runs update changed verified values and provenance.
    - Only complete photo records (URL, source, file page URL and licence) are
      accepted; incomplete candidates are ignored.
    """
    if not all(candidate.get(field) for field in PHOTO_REQUIRED_FIELDS):
        return {}, False
    candidate_source = candidate.get("photo_source")
    existing_source = existing.get("photo_source")
    if existing_source not in (None, candidate_source):
        # A verified photo from another source is preserved.
        return {}, False
    updates: dict[str, Any] = {}
    for field in PHOTO_FIELDS:
        candidate_value = candidate.get(field)
        if candidate_value is None:
            continue
        if existing.get(field) != candidate_value:
            updates[field] = candidate_value
    return updates, bool(updates)


async def apply_metadata(
    database: AsyncDatabase[dict[str, Any]],
    metadata: dict[str, Any],
    *,
    dry_run: bool,
) -> dict[str, Any]:
    records: dict[str, dict[str, Any]] = metadata.get("records", {})
    report: dict[str, Any] = {
        "mode": "dry-run" if dry_run else "apply",
        "records": len(records),
        "updated_players": 0,
        "unchanged_players": 0,
        "missing_players": [],
        "field_updates": {field: 0 for field in PROFILE_FIELDS},
        "photo_field_updates": {field: 0 for field in PHOTO_FIELDS},
        "players_with_photo_updates": 0,
    }
    collection = database["players"]
    projection = {
        "_id": False,
        **{field: True for field in PROFILE_FIELDS},
        **{field: True for field in PROVENANCE_FIELDS},
        **{field: True for field in PHOTO_FIELDS},
    }
    for player_id, record in sorted(records.items()):
        existing = await collection.find_one({"player_id": player_id}, projection)
        if existing is None:
            report["missing_players"].append(player_id)
            continue
        candidate = dict(record["fields"])
        candidate.update({field: record.get(field) for field in PROVENANCE_FIELDS})
        updates, changed = merge_profile(existing, candidate)
        photo_candidate = {field: record.get(field) for field in PHOTO_FIELDS}
        photo_updates, photo_changed = merge_profile_photo(
            existing, photo_candidate
        )
        if not photo_changed and not changed:
            report["unchanged_players"] += 1
            continue
        for field in PROFILE_FIELDS:
            if field in updates:
                report["field_updates"][field] += 1
        for field in PHOTO_FIELDS:
            if field in photo_updates:
                report["photo_field_updates"][field] += 1
        combined = {**updates, **photo_updates}
        if photo_updates:
            report["players_with_photo_updates"] += 1
        if not dry_run and combined:
            await collection.update_one(
                {"player_id": player_id}, {"$set": combined}
            )
        report["updated_players"] += 1
    return report


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def _arguments(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Enrich Beyond XI player profiles from Wikipedia / Wikidata."
    )
    parser.add_argument("command", choices=("collect", "build", "apply"))
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    parser.add_argument("--scope", choices=("top", "all"), default="top")
    parser.add_argument("--max-players", type=int, default=None)
    parser.add_argument("--dry-run", action="store_true")
    photo_group = parser.add_mutually_exclusive_group()
    photo_group.add_argument(
        "--photos",
        action="store_true",
        help=(
            "Also collect Wikidata P18 -> Wikimedia Commons photos for players "
            "that already have enriched profile metadata."
        ),
    )
    photo_group.add_argument(
        "--photos-only",
        action="store_true",
        help=(
            "Only refresh photo metadata for already-enriched players, using "
            "the cached identity index and existing metadata records."
        ),
    )
    return parser.parse_args(argv)


def _fastapi_app() -> Any:
    from fastapi import FastAPI

    return FastAPI()


async def _enriched_player_ids(
    database: AsyncDatabase[dict[str, Any]],
    players: Sequence[dict[str, Any]],
) -> set[str]:
    """Return IDs of players that already carry verified profile metadata."""
    candidates = [player["player_id"] for player in players]
    if not candidates:
        return set()
    cursor = database["players"].find(
        {
            "player_id": {"$in": candidates},
            "profile_source": {"$ne": None},
        },
        {"_id": False, "player_id": True},
    )
    return {document["player_id"] async for document in cursor}


def collect_photos(
    cricinfo_ids_by_player: dict[str, str],
    cricinfo_to_article: dict[str, str],
    eligible_player_ids: set[str],
) -> tuple[dict[str, dict[str, str]], dict[str, dict[str, Any]], list[str]]:
    """Resolve Wikidata P18 image statements and Commons imageinfo.

    Only players in ``eligible_player_ids`` (already-enriched players) are
    considered. Identity is resolved through the existing ESPNcricinfo mapping
    and cross-checked against the verified Wikipedia article title.

    Returns ``(cricinfo_to_image, commons_imageinfo, ambiguous_cricinfo_ids)``.
    """
    eligible_ids: dict[str, str] = {
        player_id: cricinfo_id
        for player_id, cricinfo_id in cricinfo_ids_by_player.items()
        if player_id in eligible_player_ids and cricinfo_id
    }
    expected_articles = {
        cricinfo_id: cricinfo_to_article[cricinfo_id]
        for cricinfo_id in eligible_ids.values()
        if cricinfo_id in cricinfo_to_article
    }
    cricinfo_to_image, ambiguous_ids = sparql_cricinfo_to_image(
        eligible_ids.values(), expected_articles=expected_articles
    )
    file_names = sorted(
        {statement["file_name"] for statement in cricinfo_to_image.values()}
    )
    commons_imageinfo = fetch_commons_imageinfo(file_names) if file_names else {}
    return cricinfo_to_image, commons_imageinfo, sorted(ambiguous_ids)


async def _collect(args: argparse.Namespace) -> dict[str, Any]:
    cache_dir: Path = args.cache_dir
    cache_dir.mkdir(parents=True, exist_ok=True)
    settings = Settings()
    app = _fastapi_app()
    try:
        await initialize_mongodb(app, settings)
        database = app.state.mongodb_database
        players = await _list_players(database, scope=args.scope)
        if args.max_players is not None:
            players = players[: args.max_players]
        enriched_ids = await _enriched_player_ids(database, players)
    finally:
        await close_mongodb(app)
    register = fetch_register()
    ids_by_player = cricinfo_ids_by_player(players, register)
    cricinfo_to_article = sparql_cricinfo_to_article(ids_by_player.values())
    titles = sorted(set(cricinfo_to_article.values()))
    wikitexts = fetch_page_wikitexts(titles)
    verified_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    cricinfo_to_image: dict[str, dict[str, str]] | None = None
    commons_imageinfo: dict[str, dict[str, Any]] | None = None
    ambiguous_image_ids: list[str] | None = None
    if args.photos or args.photos_only:
        cricinfo_to_image, commons_imageinfo, ambiguous_image_ids = collect_photos(
            ids_by_player,
            cricinfo_to_article,
            enriched_ids,
        )
    metadata = build_metadata(
        players,
        ids_by_player,
        cricinfo_to_article,
        wikitexts,
        verified_at=verified_at,
        cricinfo_to_image=cricinfo_to_image,
        commons_imageinfo=commons_imageinfo,
        ambiguous_image_ids=set(ambiguous_image_ids or []),
    )
    if args.photos_only:
        _preserve_existing_records(cache_dir, metadata)
    (cache_dir / "players_snapshot.json").write_text(
        json.dumps(players, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    (cache_dir / "wikipedia_infobox_index.json").write_text(
        json.dumps(
            {
                "generated_at": verified_at,
                "cricinfo_ids_by_player": ids_by_player,
                "cricinfo_to_article": cricinfo_to_article,
                "article_wikitext": wikitexts,
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    if cricinfo_to_image is not None:
        (cache_dir / "wikimedia_images_index.json").write_text(
            json.dumps(
                {
                    "generated_at": verified_at,
                    "cricinfo_to_image": cricinfo_to_image,
                    "commons_imageinfo": commons_imageinfo or {},
                    "ambiguous_cricinfo_ids": ambiguous_image_ids or [],
                },
                ensure_ascii=False,
                indent=1,
            ),
            encoding="utf-8",
        )
    (cache_dir / "player_metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    return {"status": "collected", "players": len(players), **summarize_metadata(metadata)}


def _preserve_existing_records(
    cache_dir: Path, metadata: dict[str, Any]
) -> None:
    """Carry over existing profile records unchanged in ``--photos-only`` mode.

    The photo-only refresh must not drop a record whose profile was verified
    earlier even if the freshly rebuilt record differs; existing non-photo
    fields and provenance are preserved and only photo fields are updated.
    """
    metadata_path = cache_dir / "player_metadata.json"
    if not metadata_path.exists():
        return
    existing = json.loads(metadata_path.read_text(encoding="utf-8"))
    existing_records = existing.get("records", {})
    fresh_records = metadata.get("records", {})
    for player_id, existing_record in existing_records.items():
        fresh_record = fresh_records.get(player_id)
        if fresh_record is None:
            continue
        merged = dict(existing_record)
        for field in PHOTO_FIELDS:
            if field in fresh_record:
                merged[field] = fresh_record[field]
            elif existing_record.get(field) is not None:
                # Keep a previously verified photo when this run has no update.
                merged[field] = existing_record[field]
        fresh_records[player_id] = merged


def _load_photo_cache(
    cache_dir: Path,
) -> tuple[dict[str, dict[str, str]], dict[str, dict[str, Any]], set[str]]:
    path = cache_dir / "wikimedia_images_index.json"
    if not path.exists():
        return {}, {}, set()
    data = json.loads(path.read_text(encoding="utf-8"))
    return (
        data.get("cricinfo_to_image", {}),
        data.get("commons_imageinfo", {}),
        set(data.get("ambiguous_cricinfo_ids", [])),
    )


def _build(args: argparse.Namespace) -> dict[str, Any]:
    cache_dir: Path = args.cache_dir
    players = json.loads(
        (cache_dir / "players_snapshot.json").read_text(encoding="utf-8")
    )
    index = json.loads(
        (cache_dir / "wikipedia_infobox_index.json").read_text(encoding="utf-8")
    )
    cricinfo_to_image, commons_imageinfo, ambiguous_image_ids = _load_photo_cache(
        cache_dir
    )
    metadata = build_metadata(
        players,
        index.get("cricinfo_ids_by_player", {}),
        index.get("cricinfo_to_article", {}),
        index.get("article_wikitext", {}),
        verified_at=index.get("generated_at"),
        cricinfo_to_image=cricinfo_to_image,
        commons_imageinfo=commons_imageinfo,
        ambiguous_image_ids=ambiguous_image_ids,
    )
    (cache_dir / "player_metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    return {"status": "built", **summarize_metadata(metadata)}


async def _apply(args: argparse.Namespace) -> dict[str, Any]:
    metadata = json.loads(
        (args.cache_dir / "player_metadata.json").read_text(encoding="utf-8")
    )
    settings = Settings()
    if settings.mongodb_database != DATABASE_NAME:
        raise ValueError(f"MONGODB_DATABASE must be set to {DATABASE_NAME!r}.")
    app = _fastapi_app()
    try:
        await initialize_mongodb(app, settings)
        database = app.state.mongodb_database
        return await apply_metadata(database, metadata, dry_run=args.dry_run)
    finally:
        await close_mongodb(app)


async def _run(args: argparse.Namespace) -> dict[str, Any]:
    if args.command == "collect":
        return await _collect(args)
    if args.command == "build":
        return _build(args)
    return await _apply(args)


def main(argv: Sequence[str] | None = None) -> int:
    args = _arguments(argv)
    result = asyncio.run(_run(args))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
