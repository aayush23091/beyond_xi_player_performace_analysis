"""Player profile metadata helpers shared by the enrichment script and tests.

The profile fields stored on each ``players`` document are optional and are
only populated from an approved, provenance-tracked source. Missing values are
always ``None`` -- never inferred or fabricated.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

PROFILE_SOURCE = "en.wikipedia.org"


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
