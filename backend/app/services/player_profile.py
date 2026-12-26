"""Player profile metadata helpers shared by the enrichment script and tests.

The profile fields stored on each ``players`` document are optional and are
only populated from an approved, provenance-tracked source. Missing values are
always ``None`` -- never inferred or fabricated.
"""

from __future__ import annotations

import html
import re
import urllib.parse
from dataclasses import dataclass
from datetime import date

PROFILE_SOURCE = "en.wikipedia.org"
PHOTO_SOURCE = "commons.wikimedia.org"
PHOTO_SOURCE_NAME = "Wikimedia Commons"

COMMONS_ALLOWED_HOSTS = frozenset(
    {"upload.wikimedia.org", "commons.wikimedia.org"}
)
# Commons thumbnails are currently served from ``thumb.wikimedia.org``; the
# classic ``/wikipedia/commons/thumb/`` path is still valid on upload.
COMMONS_THUMB_HOSTS = frozenset(
    {"upload.wikimedia.org", "thumb.wikimedia.org", "commons.wikimedia.org"}
)


@dataclass(frozen=True)
class PlayerProfileMetadata:
    country: str | None = None
    date_of_birth: str | None = None
    playing_role: str | None = None
    batting_style: str | None = None
    bowling_style: str | None = None

    def as_dict(self) -> dict[str, str | None]:
        return {
            "country": self.country,
            "date_of_birth": self.date_of_birth,
            "playing_role": self.playing_role,
            "batting_style": self.batting_style,
            "bowling_style": self.bowling_style,
        }


# Infobox values from Wikipedia's {{Infobox cricketer}} template are free text.
# The normalizers below keep the source's wording while collapsing common
# variations into readable, consistent labels. Unknown values are kept as-is
# (stripped of wiki markup) rather than forced into a category that may be wrong.
_ROLE_CANONICAL = {
    "batter": "Batter",
    "batsman": "Batter",
    "bowler": "Bowler",
    "all-rounder": "All-rounder",
    "all rounder": "All-rounder",
    "wicketkeeper": "Wicketkeeper",
    "wicket-keeper": "Wicketkeeper",
    "wicket keeper": "Wicketkeeper",
    "wicketkeeper-batter": "Wicketkeeper-batter",
    "wicketkeeper-batsman": "Wicketkeeper-batter",
    "wicket-keeper-batter": "Wicketkeeper-batter",
    "wicket-keeper-batsman": "Wicketkeeper-batter",
    "wicket-keeper batter": "Wicketkeeper-batter",
    "wicket-keeper batsman": "Wicketkeeper-batter",
    "wicket keeper batter": "Wicketkeeper-batter",
    "wicket keeper batsman": "Wicketkeeper-batter",
    "batter / wicketkeeper": "Batter / Wicketkeeper",
    "batter / wicket-keeper": "Batter / Wicketkeeper",
    "batsman / wicket-keeper": "Batter / Wicketkeeper",
    "batter wicketkeeper": "Batter / Wicketkeeper",
    "batting-all rounder": "Batting all-rounder",
    "batting all-rounder": "Batting all-rounder",
    "batting-all-rounder": "Batting all-rounder",
    "bowling all-rounder": "Bowling all-rounder",
    "bowling all rounder": "Bowling all-rounder",
    "bowling-all rounder": "Bowling all-rounder",
    "wicketkeeper batter": "Wicketkeeper-batter",
    "wicketkeeper batsman": "Wicketkeeper-batter",
}

_ROLE_QUALIFIERS = (
    "top-order ",
    "top order ",
    "middle-order ",
    "middle order ",
    "opening ",
    "lower-order ",
    "lower order ",
)

_BATTING_ALIASES = {
    "right-handed": "Right-hand bat",
    "right hand": "Right-hand bat",
    "right-hand bat": "Right-hand bat",
    "right handed": "Right-hand bat",
    "right-hand": "Right-hand bat",
    "left-handed": "Left-hand bat",
    "left hand": "Left-hand bat",
    "left-hand bat": "Left-hand bat",
    "left handed": "Left-hand bat",
    "left-hand": "Left-hand bat",
}

_BOWLING_ALIASES = {
    "right-arm fast": "Right-arm fast",
    "right arm fast": "Right-arm fast",
    "right-arm fast-medium": "Right-arm fast-medium",
    "right arm fast-medium": "Right-arm fast-medium",
    "right-arm fast medium": "Right-arm fast-medium",
    "right arm fast medium": "Right-arm fast-medium",
    "right-arm medium-fast": "Right-arm medium-fast",
    "right arm medium-fast": "Right-arm medium-fast",
    "right-arm medium fast": "Right-arm medium-fast",
    "right arm medium fast": "Right-arm medium-fast",
    "right-arm medium": "Right-arm medium",
    "right arm medium": "Right-arm medium",
    "right-arm off break": "Right-arm off break",
    "right arm off break": "Right-arm off break",
    "right-arm off-break": "Right-arm off break",
    "right arm off-break": "Right-arm off break",
    "right-arm offbreak": "Right-arm off break",
    "right arm offbreak": "Right-arm off break",
    "right-arm off spin": "Right-arm off break",
    "right arm off spin": "Right-arm off break",
    "right-arm off-spin": "Right-arm off break",
    "right arm off-spin": "Right-arm off break",
    "right-arm leg break": "Right-arm leg break",
    "right-arm leg-break": "Right-arm leg break",
    "right arm leg break": "Right-arm leg break",
    "right arm leg-break": "Right-arm leg break",
    "right-arm legbreak": "Right-arm leg break",
    "right arm legbreak": "Right-arm leg break",
    "right-arm leg spin": "Right-arm leg break",
    "right arm leg spin": "Right-arm leg break",
    "right-arm leg-spin": "Right-arm leg break",
    "leg break": "Leg break",
    "legbreak": "Leg break",
    "left-arm fast": "Left-arm fast",
    "left arm fast": "Left-arm fast",
    "left-arm fast-medium": "Left-arm fast-medium",
    "left arm fast-medium": "Left-arm fast-medium",
    "left-arm fast medium": "Left-arm fast-medium",
    "left-arm medium-fast": "Left-arm medium-fast",
    "left arm medium-fast": "Left-arm medium-fast",
    "left-arm medium fast": "Left-arm medium-fast",
    "left-arm medium": "Left-arm medium",
    "left arm medium": "Left-arm medium",
    "left-arm orthodox": "Left-arm orthodox",
    "left arm orthodox": "Left-arm orthodox",
    "slow left-arm orthodox": "Left-arm orthodox",
    "slow left arm orthodox": "Left-arm orthodox",
    "left-arm spin": "Left-arm orthodox",
    "left-arm wrist spin": "Left-arm wrist spin",
    "left arm wrist spin": "Left-arm wrist spin",
    "left-arm unorthodox": "Left-arm wrist spin",
    "left-arm unorthodox spin": "Left-arm wrist spin",
    "left arm unorthodox spin": "Left-arm wrist spin",
    "slow left-arm wrist spin": "Left-arm wrist spin",
    "slow left-arm unorthodox spin": "Left-arm wrist spin",
    "off-spin": "Off-spin",
    "off spin": "Off-spin",
    "leg-spin": "Leg-spin",
    "leg spin": "Leg-spin",
}

_MARKUP_RE = re.compile(r"<[^>]+>")
_REF_RE = re.compile(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>", re.DOTALL | re.IGNORECASE)
_TEMPLATE_RE = re.compile(r"\{\{[^{}]*\}\}")
_LINK_RE = re.compile(r"\[\[(?:[^\]|]*\|)?([^\]]+)\]\]")
_MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11,
    "december": 12,
}


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    text = _REF_RE.sub("", value)
    text = _TEMPLATE_RE.sub("", text)
    # Unclosed template fragments such as ``none}}`` (from a malformed infobox).
    text = re.sub(r"\}\}+", "", text)
    text = _LINK_RE.sub(r"\1", text)
    text = _MARKUP_RE.sub("", text)
    text = text.replace("&nbsp;", " ").replace("&amp;", "&")
    text = " ".join(text.strip().strip("|").split())
    if not text or text.lower() == "none":
        return None
    return text


def normalize_country(value: str | None) -> str | None:
    """Return a cleaned team/country label from an infobox value."""
    return _clean_text(value)


def normalize_batting_style(value: str | None) -> str | None:
    text = _clean_text(value)
    if text is None:
        return None
    key = text.lower().rstrip(".")
    return _BATTING_ALIASES.get(key, text)


_DASH_RE = re.compile(r"[\u2010-\u2015\u2212\ufffd]")


def normalize_bowling_style(value: str | None) -> str | None:
    text = _clean_text(value)
    if text is None:
        return None
    text = _DASH_RE.sub("-", text)
    # Joined values such as ``Right-arm mediumRight-arm off break`` expose a
    # new capitalised style mid-string; keep the source wording but separate
    # them so the value stays readable.
    text = re.sub(r"(?<=[a-z])(?=(?:Right|Left)(?:[- ]arm| armed))", ", ", text)
    text = re.sub(r"\s*,\s*", ", ", text).strip(", ")
    parts: list[str] = []
    for part in text.split(","):
        key = re.sub(r"\s+", " ", part).strip().rstrip(".").lower()
        key = re.sub(r"^(right|left)\s*armed\b", r"\1-arm", key)
        key = re.sub(r"^(right|left)arm\b", r"\1-arm", key)
        cleaned = re.sub(r"\s*-\s*", "-", part.strip())
        cleaned = re.sub(r"\s+", " ", cleaned)
        alias = _BOWLING_ALIASES.get(key) or _BOWLING_ALIASES.get(cleaned.lower().rstrip("."))
        parts.append(alias or cleaned)
    result = ", ".join(dict.fromkeys(part for part in parts if part))
    return result or None


def normalize_playing_role(value: str | None) -> str | None:
    text = _clean_text(value)
    if text is None:
        return None
    key = re.sub(r"\s+", " ", text).strip().rstrip(".").lower()
    key = key.replace("batting-", "batting ").replace("bowling-", "bowling ")
    key = key.replace("batting all rounder", "batting all-rounder").replace(
        "bowling all rounder", "bowling all-rounder"
    )
    key = key.replace("wicketkeeper-batter", "wicketkeeper batter").replace(
        "wicket-keeper-batter", "wicketkeeper batter"
    ).replace("wicket-keeper batsman", "wicketkeeper batsman").replace(
        "wicketkeeper-batsman", "wicketkeeper batsman"
    )
    key = key.replace("wicket-keeper/batsman", "wicketkeeper batsman").replace(
        "wicket-keeper/batter", "wicketkeeper batter"
    ).replace("batsman/wicket-keeper", "batsman wicketkeeper").replace(
        "batter/wicket-keeper", "batter wicketkeeper"
    ).replace("wicket keeper/batsman", "wicketkeeper batsman").replace(
        "wicket keeper/batter", "wicketkeeper batter"
    )
    for qualifier in _ROLE_QUALIFIERS:
        if key.startswith(qualifier):
            key = key[len(qualifier) :]
            break
    alias = _ROLE_CANONICAL.get(key)
    if alias:
        return alias
    # Handle qualified values such as "opening batsman, occasional wicket-keeper"
    # or "batter / wicketkeeper" by mapping parts that are unambiguous.
    normalized = key.replace(" / ", ",").replace(" and ", ",")
    parts = [part.strip() for part in normalized.split(",") if part.strip()]
    if len(parts) > 1:
        mapped: list[str] = []
        for part in parts:
            part_key = part
            for qualifier in _ROLE_QUALIFIERS:
                if part_key.startswith(qualifier):
                    part_key = part_key[len(qualifier) :]
                    break
            part_key = part_key.replace("occasional ", "").replace("occasionally ", "")
            value_map = _ROLE_CANONICAL.get(part_key)
            if value_map is None and "wicketkeeper" in part_key and (
                "batter" in part_key or "batsman" in part_key
            ):
                value_map = "Wicketkeeper-batter"
            if value_map is None:
                mapped = []
                break
            mapped.append(value_map)
        if mapped:
            return " / ".join(dict.fromkeys(mapped))
    return text


def parse_birth_date(value: str | None) -> str | None:
    """Parse Wikipedia birth_date markup into an ISO ``YYYY-MM-DD`` string.

    Supported forms:
    - ``{{Birth date and age|1988|11|5|df=y}}`` / ``{{Birth_date|df=yes|...}}``
    - ``5 November 1988`` / ``November 5, 1988``
    - ``1988-11-05``

    Returns ``None`` for unparseable or clearly invalid dates.
    """
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    template = re.search(r"(?:birth[_ ]date(?:[_ ]and[_ ]age)?|bda)\s*\|(.+?)\}\}", text, re.IGNORECASE | re.DOTALL)
    if template:
        numbers = [
            part.strip()
            for part in template.group(1).split("|")
            if part.strip().isdigit()
        ]
        # Named parameters such as ``df=yes`` are skipped by the isdigit check.
        if len(numbers) >= 3:
            year, month, day = (int(part) for part in numbers[:3])
            return _safe_iso(year, month, day)
    iso = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", text)
    if iso:
        year, month, day = (int(part) for part in iso.groups())
        return _safe_iso(year, month, day)
    day_month_year = re.search(r"\b(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})\b", text)
    if day_month_year:
        day, month_name, year = day_month_year.groups()
        month = _MONTHS.get(month_name.lower())
        if month:
            return _safe_iso(int(year), month, int(day))
    month_day_year = re.search(r"\b([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})\b", text)
    if month_day_year:
        month_name, day, year = month_day_year.groups()
        month = _MONTHS.get(month_name.lower())
        if month:
            return _safe_iso(int(year), month, int(day))
    return None


def _safe_iso(year: int, month: int, day: int) -> str | None:
    try:
        parsed = date(year, month, day)
    except ValueError:
        return None
    if parsed > date.today():
        return None
    return parsed.isoformat()


def calculate_age(date_of_birth: str | None, today: date | None = None) -> int | None:
    """Return completed years of age on ``today``; ``None`` if unavailable."""
    if not date_of_birth:
        return None
    try:
        born = date.fromisoformat(date_of_birth)
    except ValueError:
        return None
    reference = today or date.today()
    if born > reference:
        return None
    age = reference.year - born.year
    if (reference.month, reference.day) < (born.month, born.day):
        age -= 1
    return max(age, 0)


def extract_infobox_fields(wikitext: str | None) -> dict[str, str | None]:
    """Extract the cricket infobox fields we care about from a page's wikitext.

    Each value stops at the end of its own line; an empty value is ``None`` and
    never swallows the following ``| next_parameter = value`` line.
    """
    if not wikitext:
        return {}
    fields: dict[str, str | None] = {}
    for name in (
        "batting",
        "bowling",
        "role",
        "birth_date",
        "country",
        "testcountry",
        "odicountry",
        "t20icountry",
    ):
        value: str | None = None
        for match in re.finditer(
            rf"^[^\S\r\n]*\|[^\S\r\n]*{name}[^\S\r\n]*=[^\S\r\n]*([^\r\n]*)$",
            wikitext,
            re.MULTILINE,
        ):
            candidate = match.group(1).strip()
            if not candidate or candidate.lstrip().startswith("|"):
                continue
            if candidate.count("{{") > candidate.count("}}"):
                # A multi-line template such as ``birth_date = {{Birth date and
                # age|1994\n|10|17|df=yes}}``: join its continuation lines only.
                start = match.start(1)
                remainder = wikitext[start:]
                end = remainder.find("}}")
                newline = remainder.find("\n", end)
                candidate = remainder[
                    : newline if newline != -1 else len(remainder)
                ].strip()
            if candidate:
                value = candidate
                break
        fields[name] = value or None
    return fields


def is_cricket_infobox(wikitext: str | None) -> bool:
    return bool(wikitext and re.search(r"Infobox\s+cricketer?", wikitext, re.IGNORECASE))


def profile_from_infobox(
    wikitext: str | None,
) -> tuple[PlayerProfileMetadata, list[str]]:
    """Build profile metadata from an infobox.

    Returns the metadata plus a list of warning strings (for example a detected
    conflict between a page's country field and its debut country). Conflicting
    fields are left as ``None`` rather than guessed.
    """
    warnings: list[str] = []
    if not is_cricket_infobox(wikitext):
        return PlayerProfileMetadata(), ["not a cricket infobox"]
    fields = extract_infobox_fields(wikitext)
    country_values: list[str] = []
    for name in ("country", "testcountry", "odicountry", "t20icountry"):
        cleaned = _clean_text(fields.get(name))
        if cleaned:
            country_values.append(cleaned)
    country = country_values[0] if country_values else None
    if country is not None and any(value != country for value in country_values):
        warnings.append("conflicting team/country fields")
        country = None
    date_of_birth = parse_birth_date(fields.get("birth_date"))
    if fields.get("birth_date") and date_of_birth is None:
        warnings.append("unparseable birth date")
    profile = PlayerProfileMetadata(
        country=normalize_country(country),
        date_of_birth=date_of_birth,
        playing_role=normalize_playing_role(fields.get("role")),
        batting_style=normalize_batting_style(fields.get("batting")),
        bowling_style=normalize_bowling_style(fields.get("bowling")),
    )
    return profile, warnings


# ---------------------------------------------------------------------------
# Player photographs (verified Wikimedia Commons images via Wikidata P18)
# ---------------------------------------------------------------------------
#
# Photographs are never matched by name. The enrichment chain is:
#   Cricsheet player_id -> ESPNcricinfo id (Cricsheet register)
#   -> Wikidata entity with wdt:P2697 (ESPNcricinfo id) -> wdt:P18 (image)
#   -> Wikimedia Commons file page -> imageinfo / extmetadata.
#
# Every helper below is pure so the build step can run offline from the cached
# Wikimedia payloads. Missing, ambiguous or invalid data returns ``None``.


def extract_infobox_image(wikitext: str | None) -> str | None:
    """Return the raw ``image`` parameter value from a cricket infobox.

    Only used as a *verification signal*: Wikimedia Commons exposes the file's
    display name in ``extmetadata.ObjectName``.
    """
    if not wikitext:
        return None
    match = re.search(
        r"^[^\S\r\n]*\|[^\S\r\n]*image[^\S\r\n]*=[^\S\r\n]*([^\r\n]*)$",
        wikitext,
        re.MULTILINE | re.IGNORECASE,
    )
    if not match:
        return None
    value = match.group(1).strip()
    if not value or value.startswith("|"):
        return None
    return value


def infobox_image_filename(value: str | None) -> str | None:
    """Extract the bare Commons file name from an infobox ``image`` value.

    Handles ``Name.jpg``, ``File:Name.jpg``, ``Image:Name.jpg`` and wiki links
    such as ``[[File:Name.jpg|thumb|alt text]]``.
    """
    if not value or not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    link = re.search(r"\[\[(?:File|Image)\s*:\s*([^\]|#]+)", text, re.IGNORECASE)
    if link:
        text = link.group(1).strip()
    else:
        text = re.sub(r"^(?:File|Image)\s*:\s*", "", text, flags=re.IGNORECASE)
        text = text.split("|", 1)[0].strip()
    text = html.unescape(text).strip()
    if not text or "/" in text or "\\" in text:
        return None
    return text


def _normalize_filename(value: str) -> str:
    return value.replace("_", " ").strip().casefold()


def commons_filename_from_url(url: str | None) -> str | None:
    """Return the Commons file name referenced by a Wikidata P18 URL.

    Wikidata P18 values are normally “Special:FilePath” URLs; plain upload
    URLs are accepted as a fallback. Returns ``None`` when no file name can be
    extracted.
    """
    if not url or not isinstance(url, str):
        return None
    parsed = urllib.parse.urlsplit(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return None
    host = parsed.hostname.lower()
    path = urllib.parse.unquote(parsed.path or "")
    if host in COMMONS_ALLOWED_HOSTS and "/Special:FilePath/" in path:
        name = path.split("/Special:FilePath/", 1)[1].strip("/")
        return name or None
    if host == "upload.wikimedia.org" and "/wikipedia/commons/" in path:
        tail = path.split("/wikipedia/commons/", 1)[1]
        parts = [part for part in tail.split("/") if part]
        if parts and parts[0] == "thumb":
            # .../thumb/a/ab/Name.jpg/320px-Name.jpg -> the file is two from the end
            if len(parts) >= 5:
                return parts[-2] or None
            return None
        if len(parts) >= 3:
            return parts[-1] or None
    if any(segment in path for segment in ("/wiki/File:", "/wiki/Image:")):
        name = path.split("/wiki/", 1)[1]
        return name.split(":", 1)[1].strip() if ":" in name else None
    return None


def _host_allowed(url: str, hosts: frozenset[str]) -> bool:
    parsed = urllib.parse.urlsplit(url)
    return parsed.scheme == "https" and (parsed.hostname or "").lower() in hosts


def _strip_query(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit(
        (parsed.scheme, parsed.netloc, parsed.path, "", "")
    )


def clean_html_text(value: str | None) -> str | None:
    """Collapse HTML markup from a Commons ``extmetadata`` value to plain text."""
    if not value or not isinstance(value, str):
        return None
    text = re.sub(r"<[^>]+>", " ", value)
    text = html.unescape(text)
    text = " ".join(text.split())
    if not text:
        return None
    return text


def _mediawiki_page(
    payload: dict | None,
    filename: str,
) -> dict | None:
    """Find the Commons page for ``filename`` in an imageinfo API payload."""
    if not isinstance(payload, dict):
        return None
    query = payload.get("query")
    if not isinstance(query, dict):
        return None
    pages = query.get("pages")
    if isinstance(pages, dict):
        candidates = list(pages.values())
    elif isinstance(pages, list):
        candidates = [page for page in pages if isinstance(page, dict)]
    else:
        return None

    # The API can normalise file names (underscores, capitalisation, namespace
    # aliases such as ``Image:``); use its normalised title when present.
    wanted = _normalize_filename(filename)
    resolved_title = None
    for normalisation in query.get("normalized") or []:
        if (
            isinstance(normalisation, dict)
            and _normalize_filename(str(normalisation.get("from", "")))
            == wanted
        ):
            resolved_title = normalisation.get("to")
    for page in candidates:
        if not isinstance(page, dict):
            continue
        title = str(page.get("title") or "")
        if resolved_title and title == resolved_title:
            return page
        bare = title.split(":", 1)[1] if ":" in title else title
        if _normalize_filename(bare) == wanted:
            return page
    return None


@dataclass(frozen=True)
class VerifiedPhoto:
    """A photograph whose identity and Commons metadata have been verified."""

    photo_url: str
    photo_source: str
    photo_source_url: str
    photo_license: str
    photo_license_url: str | None
    photo_attribution: str | None
    photo_description: str | None
    photo_verified_at: str
    commons_filename: str
    # Informational: whether the Wikipedia infobox uses the same file name.
    # Not stored on the player document.
    infobox_image_match: bool | None = None

    def as_dict(self) -> dict[str, str | None]:
        return {
            "photo_url": self.photo_url,
            "photo_source": self.photo_source,
            "photo_source_url": self.photo_source_url,
            "photo_license": self.photo_license,
            "photo_license_url": self.photo_license_url,
            "photo_attribution": self.photo_attribution,
            "photo_description": self.photo_description,
            "photo_verified_at": self.photo_verified_at,
        }


def photo_display_url(commons_payload: dict, filename: str) -> str | None:
    """Pick a stable, Commons-served display URL for a verified file.

    Prefers the scaled thumbnail (keeps page weight small), then the original
    file URL. Only Wikimedia hosts are accepted; tracking query parameters that
    the API appends are removed so the stored URL is deterministic.
    """
    page = _mediawiki_page(commons_payload, filename)
    if page is None:
        return None
    imageinfo = page.get("imageinfo")
    if not isinstance(imageinfo, list) or not imageinfo:
        return None
    info = imageinfo[0]
    if not isinstance(info, dict):
        return None
    mime = str(info.get("mime") or "").lower()
    if not mime.startswith("image/"):
        return None
    for key, hosts in (
        ("thumburl", COMMONS_THUMB_HOSTS),
        ("url", COMMONS_ALLOWED_HOSTS),
    ):
        candidate = info.get(key)
        if isinstance(candidate, str) and _host_allowed(candidate, hosts):
            cleaned = _strip_query(candidate)
            if cleaned:
                return cleaned
    return None


def commons_license_fields(commons_payload: dict, filename: str) -> dict[str, str | None]:
    """Extract licence, attribution and description from Commons extmetadata."""
    result: dict[str, str | None] = {
        "photo_source_url": None,
        "photo_license": None,
        "photo_license_url": None,
        "photo_attribution": None,
        "photo_description": None,
        "is_image_file": None,
    }
    page = _mediawiki_page(commons_payload, filename)
    if page is None:
        return result
    imageinfo = page.get("imageinfo")
    if not isinstance(imageinfo, list) or not imageinfo or not isinstance(imageinfo[0], dict):
        return result
    info = imageinfo[0]
    description_url = info.get("descriptionurl")
    if isinstance(description_url, str) and _host_allowed(
        description_url, frozenset({"commons.wikimedia.org"})
    ):
        result["photo_source_url"] = description_url
    result["is_image_file"] = str(info.get("mime") or "").lower().startswith("image/")
    meta = info.get("extmetadata")
    if not isinstance(meta, dict):
        return result

    def value(key: str) -> str | None:
        entry = meta.get(key)
        if isinstance(entry, dict):
            return clean_html_text(entry.get("value") if isinstance(entry.get("value"), str) else None)
        if isinstance(entry, str):
            return clean_html_text(entry)
        return None

    result["photo_license"] = value("LicenseShortName") or value("UsageTerms")
    license_url = value("LicenseUrl")
    if license_url and license_url.startswith(("http://", "https://")):
        # Normalise the Creative Commons licence page to HTTPS.
        if license_url.startswith("http://creativecommons.org/"):
            license_url = "https://" + license_url[len("http://"):]
        result["photo_license_url"] = license_url
    attribution = value("Artist") or value("Credit")
    if attribution and len(attribution) > 300:
        attribution = attribution[:299].rstrip() + "…"
    result["photo_attribution"] = attribution
    description = value("ImageDescription")
    if description and len(description) > 500:
        description = description[:499].rstrip() + "…"
    result["photo_description"] = description
    return result


def _image_stem(value: str | None) -> str | None:
    """File name without its extension (Commons ObjectName has no extension)."""
    name = infobox_image_filename(value)
    if not name:
        return None
    stem = re.sub(r"\.(?:jpe?g|png|gif|webp|tiff?|svg|djvu)$", "", name, flags=re.IGNORECASE)
    return _normalize_filename(stem)


def infobox_matches_commons_image(
    wikitext: str | None,
    commons_payload: dict,
    filename: str,
) -> bool | None:
    """Compare the infobox image with the Commons file's display name.

    Returns ``True`` when both file names agree, ``False`` when they clearly
    disagree, and ``None`` when either side has no usable name (nothing to
    verify). Matching ignores case, underscores/spaces, the ``File:`` prefix
    and the extension (Commons' ``ObjectName`` omits it).
    """
    page = _mediawiki_page(commons_payload, filename)
    if page is None or not isinstance(page.get("imageinfo"), list) or not page["imageinfo"]:
        return None
    meta = page["imageinfo"][0].get("extmetadata") or {}
    object_name = meta.get("ObjectName")
    if not isinstance(object_name, dict):
        object_name = {}
    commons_name = infobox_image_filename(str(object_name.get("value") or ""))
    infobox_name = infobox_image_filename(extract_infobox_image(wikitext))
    if not commons_name or not infobox_name:
        return None
    if _normalize_filename(commons_name) == _normalize_filename(infobox_name):
        return True
    # The P18 file name is the authoritative Commons name; compare its stem
    # with the infobox stem (covers cases where ObjectName differs slightly).
    return _image_stem(filename) == _image_stem(infobox_name)


# Licences that Commons marks as attribution-only, share-alike or public
# domain. Anything else is not shown in the UI until reviewed.
_REVIEWED_LICENSES = (
    "cc by",
    "cc0",
    "public domain",
    "pdm",
    "gfdl",
    "godl",
)


def license_is_recognised(license_name: str | None) -> bool:
    """Whether a licence label is in the reviewed allow-list.

    The allow-list covers Creative Commons attribution / share-alike / CC0,
    public domain declarations, GFDL and India's GODL. Labels carrying
    non-commercial or no-derivative terms are explicitly rejected.
    """
    if not license_name or not isinstance(license_name, str):
        return False
    label = license_name.strip().lower()
    if not label:
        return False
    if "noncommercial" in label or "non-commercial" in label:
        return False
    if "no derivative" in label or "noderivative" in label or "no-derivative" in label:
        return False
    tokens = re.split(r"[^a-z0-9]+", label)
    if "nc" in tokens or "nd" in tokens:
        return False
    return any(label.startswith(prefix) for prefix in _REVIEWED_LICENSES)


def verify_photo_candidate(
    wikitext: str | None,
    commons_payload: dict | None,
    commons_filename: str | None,
    *,
    verified_at: str,
) -> tuple[VerifiedPhoto | None, str | None]:
    """Turn a Commons imageinfo payload into a :class:`VerifiedPhoto`.

    Returns ``(photo, None)`` when the image is valid, or ``(None, reason)``
    when it must be skipped. A photo is only accepted when:

    - Commons returned an image file for the requested name (missing files are
      skipped);
    - a stable Wikimedia-hosted display URL could be derived;
    - a licence label and the Commons file page URL are both present, and the
      licence is on the reviewed allow-list (images with unclear rights are not
      displayed).

    Identity is established solely by the ID chain (Cricsheet register →
    ESPNcricinfo ID → Wikidata P2697 → Wikidata P18); the Wikipedia infobox
    image is only recorded as an informational match flag, because the infobox
    often uses a different crop/photo of the same verified person.
    """
    if not commons_filename:
        return None, "no Commons file name in Wikidata P18"
    if not isinstance(commons_payload, dict) or not commons_payload:
        return None, "no Wikimedia Commons image info"
    page = _mediawiki_page(commons_payload, commons_filename)
    if page is None:
        return None, "Commons file page not found"
    if "missing" in page:
        return None, "Commons file missing"
    imageinfo = page.get("imageinfo")
    if not isinstance(imageinfo, list) or not imageinfo:
        return None, "Commons image info unavailable"
    mime = str(imageinfo[0].get("mime") or "").lower() if isinstance(imageinfo[0], dict) else ""
    if not mime.startswith("image/"):
        return None, "Commons file is not an image"

    fields = commons_license_fields(commons_payload, commons_filename)
    photo_url = photo_display_url(commons_payload, commons_filename)
    if not photo_url:
        return None, "no stable Wikimedia image URL"
    if not fields["photo_source_url"]:
        return None, "no Commons file page URL"
    if not fields["photo_license"]:
        return None, "no licence information on Commons"
    if not license_is_recognised(fields["photo_license"]):
        return None, f"licence not on reviewed allow-list: {fields['photo_license']}"
    # Attribution licences (CC BY / CC BY-SA) require a credit. A photo with
    # such a licence but no author/credit on Commons is not displayed.
    license_label = (fields["photo_license"] or "").strip().lower()
    if (
        license_label.startswith("cc by")
        and not license_label.startswith("cc0")
        and not fields["photo_attribution"]
    ):
        return None, "attribution licence with no author credit on Commons"

    infobox_match = infobox_matches_commons_image(
        wikitext, commons_payload, commons_filename
    )
    return (
        VerifiedPhoto(
            photo_url=photo_url,
            photo_source=PHOTO_SOURCE,
            photo_source_url=fields["photo_source_url"] or "",
            photo_license=fields["photo_license"] or "",
            photo_license_url=fields["photo_license_url"],
            photo_attribution=fields["photo_attribution"],
            photo_description=fields["photo_description"],
            photo_verified_at=verified_at,
            commons_filename=commons_filename,
            infobox_image_match=infobox_match,
        ),
        None,
    )
