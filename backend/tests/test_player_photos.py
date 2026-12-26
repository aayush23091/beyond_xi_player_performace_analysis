from __future__ import annotations

import asyncio
from typing import Any

from app.services.player_profile import (
    PHOTO_SOURCE,
    commons_filename_from_url,
    commons_license_fields,
    extract_infobox_image,
    infobox_image_filename,
    infobox_matches_commons_image,
    license_is_recognised,
    photo_display_url,
    verify_photo_candidate,
)
from scripts.enrich_player_profiles import (
    PHOTO_FIELDS,
    apply_metadata,
    build_metadata,
    merge_profile_photo,
    summarize_metadata,
)

VERIFIED_AT = "2026-12-26T00:00:00+00:00"
FILE_NAME = "Sample cricketer 2023.jpg"
THUMB_URL = (
    "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/"
    "Sample_cricketer_2023.jpg/320px-Sample_cricketer_2023.jpg"
)
ORIGINAL_URL = (
    "https://upload.wikimedia.org/wikipedia/commons/a/ab/Sample_cricketer_2023.jpg"
)
DESCRIPTION_URL = "https://commons.wikimedia.org/wiki/File:Sample_cricketer_2023.jpg"


def _commons_payload(
    *,
    filename: str = FILE_NAME,
    title: str | None = None,
    mime: str | None = "image/jpeg",
    thumburl: str | None = THUMB_URL,
    url: str | None = ORIGINAL_URL,
    descriptionurl: str | None = DESCRIPTION_URL,
    license_name: str | None = "CC BY-SA 4.0",
    license_url: str | None = "https://creativecommons.org/licenses/by-sa/4.0",
    artist: str | None = "<a href=\"//commons.wikimedia.org/wiki/User:Example\">Example User</a>",
    description: str | None = "Sample cricketer in 2023",
    object_name: str | None = None,
    missing: bool = False,
) -> dict[str, Any]:
    extmetadata: dict[str, dict[str, str]] = {}
    if license_name is not None:
        extmetadata["LicenseShortName"] = {"value": license_name}
    if license_url is not None:
        extmetadata["LicenseUrl"] = {"value": license_url}
    if artist is not None:
        extmetadata["Artist"] = {"value": artist}
    if description is not None:
        extmetadata["ImageDescription"] = {"value": description}
    if object_name is not None:
        extmetadata["ObjectName"] = {"value": object_name}
    page: dict[str, Any] = {"title": title or f"File:{filename}"}
    if missing:
        page["missing"] = True
        page["imagerepository"] = ""
    else:
        page["imageinfo"] = [
            {
                "thumburl": thumburl,
                "thumbwidth": 320,
                "thumbheight": 400,
                "url": url,
                "width": 640,
                "height": 800,
                "mime": mime,
                "descriptionurl": descriptionurl,
                "extmetadata": extmetadata,
            }
        ]
    return {"query": {"pages": [page]}}


def _wikitext(image: str | None = None) -> str:
    lines = ["{{Infobox cricketer", "| name = Sample"]
    if image is not None:
        lines.append(f"| image = {image}")
    lines.extend(["| batting = Right-handed", "| country = India", "}}"])
    return "\n".join(lines)


def _player(player_id: str = "p-1") -> dict[str, Any]:
    return {"player_id": player_id, "source_names": ["Sample Player"]}


def _metadata(
    *,
    image: dict[str, str] | None,
    commons: dict[str, Any] | None,
    wikitext: str | None = None,
) -> dict[str, Any]:
    return build_metadata(
        [_player()],
        {"p-1": "12345"},
        {"12345": "Sample Cricketer"},
        {"Sample Cricketer": wikitext if wikitext is not None else _wikitext()},
        verified_at=VERIFIED_AT,
        cricinfo_to_image={"12345": image} if image is not None else {},
        commons_imageinfo={image["file_name"]: commons} if image and commons else {},
    )


# ---------------------------------------------------------------------------
# Identity-to-image mapping
# ---------------------------------------------------------------------------


def test_commons_filename_from_wikidata_p18_url() -> None:
    url = "http://commons.wikimedia.org/wiki/Special:FilePath/Sample%20cricketer%202023.jpg"
    assert commons_filename_from_url(url) == "Sample cricketer 2023.jpg"
    assert (
        commons_filename_from_url(ORIGINAL_URL) == "Sample_cricketer_2023.jpg"
    )
    assert (
        commons_filename_from_url(
            "https://commons.wikimedia.org/wiki/File:Sample_cricketer.jpg"
        )
        == "Sample_cricketer.jpg"
    )
    assert commons_filename_from_url("https://example.org/not-commons.jpg") is None
    assert commons_filename_from_url(None) is None
    assert commons_filename_from_url("not a url") is None


def test_build_metadata_attaches_photo_only_through_id_chain() -> None:
    metadata = _metadata(
        image={"file_name": FILE_NAME, "wikidata_id": "Q123"},
        commons=_commons_payload(),
    )
    record = metadata["records"]["p-1"]
    assert record["photo_url"] == THUMB_URL
    assert record["photo_source"] == PHOTO_SOURCE == "commons.wikimedia.org"
    assert record["photo_source_url"] == DESCRIPTION_URL
    assert record["photo_license"] == "CC BY-SA 4.0"
    assert record["photo_license_url"] == "https://creativecommons.org/licenses/by-sa/4.0"
    assert record["photo_attribution"] == "Example User"
    assert record["photo_description"] == "Sample cricketer in 2023"
    assert record["photo_verified_at"] == VERIFIED_AT
    assert "wikidata:P18" in record["photo_identity_resolution"]
    assert "Q123" in record["photo_identity_resolution"]
    # Existing biography metadata and provenance are preserved.
    assert record["fields"]["country"] == "India"
    assert record["profile_source"] == "en.wikipedia.org"
    assert record["profile_source_id"] == "Sample Cricketer"
    summary = summarize_metadata(metadata)
    assert summary["photo"]["eligible_players"] == 1
    assert summary["photo"]["verified_photos"] == 1
    assert summary["photo"]["without_photo"] == 0
    assert summary["photo"]["incomplete_licensing"] == 0


def test_build_metadata_missing_wikidata_image_property_is_reported() -> None:
    metadata = _metadata(image=None, commons=None)
    record = metadata["records"]["p-1"]
    for field in PHOTO_FIELDS:
        assert record.get(field) is None
    assert [item["player_id"] for item in metadata["photos_missing"]] == ["p-1"]
    assert metadata["photo_skipped"] == []
    summary = summarize_metadata(metadata)
    assert summary["photo"]["without_photo"] == 1
    assert summary["photo"]["verified_photos"] == 0
    assert summary["photo"]["skipped_identity_or_image"] == 0
    # The biography record still exists untouched.
    assert record["fields"]["country"] == "India"


def test_build_metadata_missing_commons_image_info_is_skipped() -> None:
    metadata = _metadata(
        image={"file_name": FILE_NAME, "wikidata_id": "Q123"},
        commons=_commons_payload(missing=True),
    )
    record = metadata["records"]["p-1"]
    assert record.get("photo_url") is None
    assert [item["player_id"] for item in metadata["photo_skipped"]] == ["p-1"]
    assert metadata["photo_skipped"][0]["reason"] == "Commons file missing"
    summary = summarize_metadata(metadata)
    assert summary["photo"]["skipped_identity_or_image"] == 1
    assert summary["photo"]["verified_photos"] == 0


def test_photo_without_licence_is_not_shown_and_is_counted() -> None:
    metadata = _metadata(
        image={"file_name": FILE_NAME, "wikidata_id": "Q123"},
        commons=_commons_payload(license_name=None, license_url=None),
    )
    record = metadata["records"]["p-1"]
    assert record.get("photo_url") is None
    assert "no licence information on Commons" in metadata["photo_skipped"][0]["reason"]


def test_unreviewed_licence_is_rejected() -> None:
    assert license_is_recognised("CC BY-SA 4.0")
    assert license_is_recognised("CC BY 2.0")
    assert license_is_recognised("CC0")
    assert license_is_recognised("Public domain")
    assert license_is_recognised("GFDL")
    assert not license_is_recognised("CC BY-NC 4.0")
    assert not license_is_recognised("CC BY-ND 4.0")
    assert not license_is_recognised("Fair use")
    assert not license_is_recognised(None)
    photo, reason = verify_photo_candidate(
        _wikitext(),
        _commons_payload(license_name="CC BY-NC-SA 4.0"),
        FILE_NAME,
        verified_at=VERIFIED_AT,
    )
    assert photo is None
    assert reason is not None and "allow-list" in reason


# ---------------------------------------------------------------------------
# Commons metadata extraction
# ---------------------------------------------------------------------------


def test_license_and_attribution_extraction_strips_html() -> None:
    payload = _commons_payload(
        license_name="CC BY-SA 4.0",
        license_url="http://creativecommons.org/licenses/by-sa/4.0/",
        artist="<span style='color:red'><a href='https://example.org'>Jane Doe</a></span>",
        description="<p>Sample <b>cricketer</b> &amp; team</p>",
    )
    fields = commons_license_fields(payload, FILE_NAME)
    assert fields["photo_license"] == "CC BY-SA 4.0"
    assert fields["photo_license_url"] == "https://creativecommons.org/licenses/by-sa/4.0/"
    assert fields["photo_attribution"] == "Jane Doe"
    assert fields["photo_description"] == "Sample cricketer & team"
    assert fields["photo_source_url"] == DESCRIPTION_URL
    assert fields["is_image_file"] is True


def test_photo_display_url_prefers_thumbnail_and_rejects_foreign_hosts() -> None:
    assert photo_display_url(_commons_payload(), FILE_NAME) == THUMB_URL
    no_thumb = _commons_payload(thumburl=None)
    assert photo_display_url(no_thumb, FILE_NAME) == ORIGINAL_URL
    # Query strings appended by the API are dropped for a stable URL.
    with_query = _commons_payload(thumburl=f"{THUMB_URL}?utm_source=test&x=1")
    assert photo_display_url(with_query, FILE_NAME) == THUMB_URL
    foreign = _commons_payload(
        thumburl="https://evil.example.com/photo.jpg", url="http://evil.example.com/x.jpg"
    )
    assert photo_display_url(foreign, FILE_NAME) is None


def test_non_image_media_is_rejected() -> None:
    payload = _commons_payload(mime="audio/ogg")
    photo, reason = verify_photo_candidate(
        _wikitext(), payload, FILE_NAME, verified_at=VERIFIED_AT
    )
    assert photo is None
    assert reason == "Commons file is not an image"


def test_infobox_image_is_a_verification_signal() -> None:
    assert extract_infobox_image(_wikitext("[[File:Sample cricketer 2023.jpg|thumb]]")) is not None
    assert infobox_image_filename("[[File:Sample_cricketer_2023.jpg|alt=Alt text]]") == "Sample_cricketer_2023.jpg"
    assert infobox_image_filename("File:Sample cricketer 2023.jpg") == "Sample cricketer 2023.jpg"
    assert infobox_image_filename(None) is None
    matching = _commons_payload(object_name=FILE_NAME)
    assert infobox_matches_commons_image(
        _wikitext("[[File:Sample_cricketer_2023.jpg]]"), matching, FILE_NAME
    ) is True
    # ObjectName without the file extension (as Commons returns it) still matches.
    stem_only = _commons_payload(object_name="Sample cricketer 2023")
    assert infobox_matches_commons_image(
        _wikitext("[[File:Sample_cricketer_2023.jpg]]"), stem_only, FILE_NAME
    ) is True
    # A different infobox image is recorded as an informational mismatch, not
    # a rejection: identity is established by the ID chain.
    different_infobox = _wikitext("[[File:Older photo of same player.jpg]]")
    photo, reason = verify_photo_candidate(
        different_infobox,
        _commons_payload(object_name="Another cricketer 2019.jpg"),
        FILE_NAME,
        verified_at=VERIFIED_AT,
    )
    assert photo is not None
    assert reason is None
    assert photo.infobox_image_match is False


# ---------------------------------------------------------------------------
# Apply semantics
# ---------------------------------------------------------------------------


class _FakePlayersCollection:
    def __init__(self, documents: list[dict[str, Any]]) -> None:
        self.documents = documents
        self.updates: list[tuple[dict[str, Any], dict[str, Any]]] = []

    async def find_one(
        self,
        query: dict[str, Any],
        projection: dict[str, Any],
    ) -> dict[str, Any] | None:
        for document in self.documents:
            if all(document.get(key) == value for key, value in query.items()):
                return {
                    key: document.get(key)
                    for key, value in projection.items()
                    if value and key != "_id"
                }
        return None

    async def update_one(
        self, query: dict[str, Any], update: dict[str, Any]
    ) -> None:
        self.updates.append((query, update))
        for document in self.documents:
            if all(document.get(key) == value for key, value in query.items()):
                document.update(update["$set"])


class _FakeDatabase:
    def __init__(self, players: list[dict[str, Any]]) -> None:
        self.players = _FakePlayersCollection(players)

    def __getitem__(self, name: str) -> _FakePlayersCollection:
        assert name == "players"
        return self.players


def _existing_player(**overrides: Any) -> dict[str, Any]:
    document: dict[str, Any] = {
        "player_id": "p-1",
        "source_names": ["Sample Player"],
        "country": None,
        "date_of_birth": None,
        "playing_role": None,
        "batting_style": None,
        "bowling_style": None,
        "profile_source": "en.wikipedia.org",
        "profile_source_id": "Sample Cricketer",
        "profile_source_url": "https://en.wikipedia.org/wiki/Sample_Cricketer",
        "profile_verified_at": VERIFIED_AT,
    }
    document.update(overrides)
    return document


def test_apply_metadata_adds_photo_idempotently_and_preserves_metadata() -> None:
    metadata = _metadata(
        image={"file_name": FILE_NAME, "wikidata_id": "Q123"},
        commons=_commons_payload(),
    )
    players = [_existing_player(country="India", playing_role="Batter")]
    database = _FakeDatabase(players)

    first = asyncio.run(apply_metadata(database, metadata, dry_run=False))
    second = asyncio.run(apply_metadata(database, metadata, dry_run=False))

    assert first["players_with_photo_updates"] == 1
    assert second["updated_players"] == 0
    assert second["unchanged_players"] == 1
    stored = players[0]
    assert stored["photo_url"] == THUMB_URL
    assert stored["photo_license"] == "CC BY-SA 4.0"
    assert stored["photo_attribution"] == "Example User"
    assert stored["photo_verified_at"] == VERIFIED_AT
    # Biography metadata and provenance were preserved / filled, not overwritten wrongly.
    assert stored["country"] == "India"
    assert stored["playing_role"] == "Batter"
    assert stored["profile_source_id"] == "Sample Cricketer"
    assert stored["source_names"] == ["Sample Player"]


def test_apply_metadata_never_clears_existing_photo_with_missing_result() -> None:
    players = [
        _existing_player(
            country="India",
            batting_style="Right-hand bat",
            photo_url=THUMB_URL,
            photo_source=PHOTO_SOURCE,
            photo_source_url=DESCRIPTION_URL,
            photo_license="CC BY-SA 4.0",
            photo_license_url="https://creativecommons.org/licenses/by-sa/4.0",
            photo_attribution="Existing Author",
            photo_description="Existing description",
            photo_verified_at=VERIFIED_AT,
        )
    ]
    metadata = _metadata(image=None, commons=None)
    database = _FakeDatabase(players)

    report = asyncio.run(apply_metadata(database, metadata, dry_run=False))

    assert report["players_with_photo_updates"] == 0
    assert players[0]["photo_url"] == THUMB_URL
    assert players[0]["photo_attribution"] == "Existing Author"
    assert database.players.updates == []


def test_merge_profile_photo_keeps_photo_from_other_source() -> None:
    existing = {
        "photo_url": THUMB_URL,
        "photo_source": "other-verified-source",
        "photo_source_url": DESCRIPTION_URL,
        "photo_license": "CC BY 4.0",
    }
    candidate = {
        "photo_url": ORIGINAL_URL,
        "photo_source": PHOTO_SOURCE,
        "photo_source_url": DESCRIPTION_URL,
        "photo_license": "CC BY-SA 4.0",
        "photo_verified_at": VERIFIED_AT,
    }
    updates, changed = merge_profile_photo(existing, candidate)
    assert changed is False
    assert updates == {}


def test_merge_profile_photo_ignores_incomplete_candidates() -> None:
    existing = {"photo_url": None}
    updates, changed = merge_profile_photo(
        existing,
        {
            "photo_url": THUMB_URL,
            "photo_source": PHOTO_SOURCE,
            # missing source URL and licence
        },
    )
    assert changed is False
    assert updates == {}


def test_apply_metadata_dry_run_does_not_write_photos() -> None:
    metadata = _metadata(
        image={"file_name": FILE_NAME, "wikidata_id": "Q123"},
        commons=_commons_payload(),
    )
    players = [
        _existing_player(
            country="India",
            playing_role="Batter",
            batting_style="Right-hand bat",
        )
    ]
    database = _FakeDatabase(players)

    report = asyncio.run(apply_metadata(database, metadata, dry_run=True))

    assert report["mode"] == "dry-run"
    assert report["players_with_photo_updates"] == 1
    assert database.players.updates == []
    assert players[0].get("photo_url") is None
