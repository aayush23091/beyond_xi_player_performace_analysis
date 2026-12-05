from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from pydantic import ValidationError
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import Settings
from app.db.mongodb import close_mongodb, initialize_mongodb
from scripts.init_mongodb import DATABASE_NAME

SOURCE_SNAPSHOT = "7cb8762"
EXPECTED_COUNTS = {
    "players": 6_349,
    "matches": 7_193,
    "player_statistics": {
        "player_career_statistics": 5_754,
        "player_format_statistics": 8_164,
        "player_yearly_statistics": 26_463,
        "player_opposition_statistics": 50_734,
        "player_venue_statistics": 66_653,
    },
}
COLLECTION_NAMES = ("players", "matches", "player_statistics")


async def _group_counts(
    database: AsyncDatabase[dict[str, Any]],
    collection_name: str,
    field_name: str,
    collection_exists: bool,
) -> dict[str, dict[str, int]]:
    if not collection_exists:
        return {}

    cursor = database[collection_name].aggregate(
        [
            {
                "$group": {
                    "_id": f"${field_name}",
                    "total_count": {"$sum": 1},
                    "snapshot_count": {
                        "$sum": {
                            "$cond": [
                                {"$eq": ["$source_snapshot", SOURCE_SNAPSHOT]},
                                1,
                                0,
                            ]
                        }
                    },
                }
            },
            {"$sort": {"_id": 1}},
        ]
    )
    grouped_counts: dict[str, dict[str, int]] = {}
    async for group in cursor:
        group_name = group["_id"]
        grouped_counts[str(group_name) if group_name is not None else "(missing)"] = {
            "total_count": group["total_count"],
            "snapshot_count": group["snapshot_count"],
        }
    return grouped_counts


async def _collection_report(
    database: AsyncDatabase[dict[str, Any]],
    collection_name: str,
    existing_collections: set[str],
) -> dict[str, Any]:
    exists = collection_name in existing_collections
    collection = database[collection_name]
    total_count = await collection.count_documents({}) if exists else 0
    snapshot_count = (
        await collection.count_documents({"source_snapshot": SOURCE_SNAPSHOT})
        if exists
        else 0
    )
    index_information = await collection.index_information() if exists else {}
    indexes = [
        {
            "name": name,
            "key": [list(key) for key in specification["key"]],
        }
        for name, specification in sorted(index_information.items())
    ]
    return {
        "total_count": total_count,
        "snapshot_count": snapshot_count,
        "indexes": indexes,
    }


async def verify_historical_import(settings: Settings) -> dict[str, Any]:
    if settings.mongodb_database != DATABASE_NAME:
        raise ValueError(f"MONGODB_DATABASE must be set to {DATABASE_NAME!r}.")

    app = FastAPI()
    try:
        await initialize_mongodb(app, settings)
        database: AsyncDatabase[dict[str, Any]] = app.state.mongodb_database
        existing_collections = set(await database.list_collection_names())

        collections: dict[str, Any] = {}
        for collection_name in COLLECTION_NAMES:
            collection_report = await _collection_report(
                database,
                collection_name,
                existing_collections,
            )
            if collection_name == "player_statistics":
                expected_count = sum(EXPECTED_COUNTS[collection_name].values())
            else:
                expected_count = EXPECTED_COUNTS[collection_name]
            collection_report["expected_snapshot_count"] = expected_count
            collection_report["snapshot_count_matches_expected"] = (
                collection_report["snapshot_count"] == expected_count
            )
            collections[collection_name] = collection_report

        collections["matches"]["counts_by_format"] = await _group_counts(
            database,
            "matches",
            "format",
            "matches" in existing_collections,
        )
        collections["player_statistics"]["counts_by_source_table"] = (
            await _group_counts(
                database,
                "player_statistics",
                "source_table",
                "player_statistics" in existing_collections,
            )
        )
        statistic_counts = collections["player_statistics"][
            "counts_by_source_table"
        ]
        statistic_checks = {
            source_table: {
                "expected_snapshot_count": expected_count,
                "observed_snapshot_count": statistic_counts.get(source_table, {}).get(
                    "snapshot_count", 0
                ),
                "matches_expected": statistic_counts.get(source_table, {}).get(
                    "snapshot_count", 0
                )
                == expected_count,
            }
            for source_table, expected_count in EXPECTED_COUNTS[
                "player_statistics"
            ].items()
        }
        all_checks_match = all(
            collection["snapshot_count_matches_expected"]
            for collection in collections.values()
        ) and all(check["matches_expected"] for check in statistic_checks.values())

        return {
            "status": "verified" if all_checks_match else "count_mismatch",
            "database": DATABASE_NAME,
            "source_snapshot": SOURCE_SNAPSHOT,
            "expected_counts_match": all_checks_match,
            "collections": collections,
            "player_statistics_source_table_checks": statistic_checks,
        }
    finally:
        await close_mongodb(app)


def _safe_database_error(error: PyMongoError) -> dict[str, Any]:
    code = getattr(error, "code", None)
    safe_error: dict[str, Any] = {"type": type(error).__name__}
    if isinstance(code, int):
        safe_error["code"] = code
    return safe_error


async def _run_cli() -> int:
    try:
        report = await verify_historical_import(Settings())
    except ValidationError:
        report = {
            "status": "configuration_error",
            "error": {"type": "SettingsValidationError"},
        }
        exit_code = 1
    except ValueError:
        report = {
            "status": "configuration_error",
            "error": {"type": "InvalidDatabaseConfiguration"},
        }
        exit_code = 1
    except PyMongoError as error:
        report = {
            "status": "database_error",
            "error": _safe_database_error(error),
        }
        exit_code = 1
    else:
        exit_code = 0 if report["expected_counts_match"] else 1

    print(json.dumps(report, indent=2, ensure_ascii=False))
    return exit_code


def main() -> None:
    raise SystemExit(asyncio.run(_run_cli()))


if __name__ == "__main__":
    main()
