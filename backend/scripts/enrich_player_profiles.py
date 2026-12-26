"""Enrich the players collection with verified biographical metadata.

Repeatable, non-destructive steps:

1. ``collect`` -- resolve players via an ID-only chain (Cricsheet id -> Cricsheet
   register ESPNcricinfo id -> Wikidata ``wdt:P2697`` -> English Wikipedia
   sitelink), cache the infobox wikitext, and build the curated metadata file.
   Unmatched or ambiguous players are reported separately and never merged by
   name. Existing player documents and statistics are never modified here.
2. ``build`` -- rebuild the metadata file from the cached snapshot and index
   without any network access. Idempotent.
3. ``apply`` -- merge metadata into MongoDB ``players`` documents idempotently.
   Verified values only fill missing fields; a verified value is never
   overwritten by a missing or conflicting value. Supports ``--dry-run``.

Sources: English Wikipedia (CC BY-SA 4.0) via the MediaWiki API, Wikidata (CC0)
for sitelinks, Cricsheet register (ODbL) for identity mapping. Cricsheet match
statistics remain untouched.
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
from app.services.player_profile import PROFILE_SOURCE, profile_from_infobox
from scripts.init_mongodb import DATABASE_NAME

USER_AGENT = "BeyondXiEnrichment/1.0 (local development)"
DEFAULT_CACHE_DIR = PROJECT_ROOT / "data" / "external" / "player_profiles"
REGISTER_URL = "https://cricsheet.org/register/people.csv"
WIKIDATA_ENDPOINT = "https://query.wikidata.org/sparql"
REQUEST_DELAY_SECONDS = 1.0
TOP_CANDIDATE_LIMIT = 200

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


def build_metadata(
    players: Sequence[dict[str, Any]],
    cricinfo_ids_by_player: dict[str, str],
    cricinfo_to_article: dict[str, str],
    title_to_wikitext: dict[str, str],
    *,
    verified_at: str | None = None,
) -> dict[str, Any]:
    """Build the metadata document using the ID chain only.

    ``cricinfo_ids_by_player`` maps canonical Cricsheet player_id -> ESPNcricinfo
    id (from the Cricsheet register). Identity is only ever resolved by ID;
    names are never used for matching.
    """
    records: dict[str, dict[str, Any]] = {}
    unmatched: list[dict[str, Any]] = []
    ambiguous: list[dict[str, Any]] = []
    skipped_non_cricket: list[dict[str, Any]] = []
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
        records[player_id] = {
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

    return {
        "profile_source": PROFILE_SOURCE,
        "generated_at": verified_at,
        "methods": {
            "identity": "Cricsheet register key_cricinfo -> Wikidata P2697 -> English Wikipedia sitelink",
            "profile": "English Wikipedia {{Infobox cricketer}} via MediaWiki API",
        },
        "records": records,
        "unmatched": unmatched,
        "ambiguous": ambiguous,
        "skipped_non_cricket": skipped_non_cricket,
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
    }
    collection = database["players"]
    projection = {
        "_id": False,
        **{field: True for field in PROFILE_FIELDS},
        **{field: True for field in PROVENANCE_FIELDS},
    }
    for player_id, record in sorted(records.items()):
        existing = await collection.find_one({"player_id": player_id}, projection)
        if existing is None:
            report["missing_players"].append(player_id)
            continue
        candidate = dict(record["fields"])
        candidate.update({field: record.get(field) for field in PROVENANCE_FIELDS})
        updates, changed = merge_profile(existing, candidate)
        if not changed:
            report["unchanged_players"] += 1
            continue
        for field in PROFILE_FIELDS:
            if field in updates:
                report["field_updates"][field] += 1
        if not dry_run:
            await collection.update_one({"player_id": player_id}, {"$set": updates})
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
    return parser.parse_args(argv)


def _fastapi_app() -> Any:
    from fastapi import FastAPI

    return FastAPI()


async def _collect(args: argparse.Namespace) -> dict[str, Any]:
    cache_dir: Path = args.cache_dir
    cache_dir.mkdir(parents=True, exist_ok=True)
    settings = Settings()
    app = _fastapi_app()
    try:
        await initialize_mongodb(app, settings)
        database = app.state.mongodb_database
        players = await _list_players(database, scope=args.scope)
    finally:
        await close_mongodb(app)
    if args.max_players is not None:
        players = players[: args.max_players]
    register = fetch_register()
    ids_by_player = cricinfo_ids_by_player(players, register)
    cricinfo_to_article = sparql_cricinfo_to_article(ids_by_player.values())
    titles = sorted(set(cricinfo_to_article.values()))
    wikitexts = fetch_page_wikitexts(titles)
    verified_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    metadata = build_metadata(
        players,
        ids_by_player,
        cricinfo_to_article,
        wikitexts,
        verified_at=verified_at,
    )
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
    (cache_dir / "player_metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    return {"status": "collected", "players": len(players), **summarize_metadata(metadata)}


def _build(args: argparse.Namespace) -> dict[str, Any]:
    cache_dir: Path = args.cache_dir
    players = json.loads(
        (cache_dir / "players_snapshot.json").read_text(encoding="utf-8")
    )
    index = json.loads(
        (cache_dir / "wikipedia_infobox_index.json").read_text(encoding="utf-8")
    )
    metadata = build_metadata(
        players,
        index.get("cricinfo_ids_by_player", {}),
        index.get("cricinfo_to_article", {}),
        index.get("article_wikitext", {}),
        verified_at=index.get("generated_at"),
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
