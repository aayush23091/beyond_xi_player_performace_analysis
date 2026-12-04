from __future__ import annotations

import json
import logging
import tempfile
import unittest
from pathlib import Path

import pyarrow.dataset as ds

from ingestion.cricsheet import DataValidationError, normalize_match, run_ingestion


def make_match(
    deliveries: list[dict[str, object]] | None = None,
    *,
    innings: list[dict[str, object]] | None = None,
    overs_limit: int | None = 20,
    include_players: bool = True,
) -> dict[str, object]:
    delivery_rows = deliveries or [
        {
            "actual_delivery": "0.1",
            "batter": "Batter A",
            "bowler": "Bowler A",
            "non_striker": "Batter B",
            "runs": {"batter": 4, "extras": 1, "total": 5},
        }
    ]
    match_info: dict[str, object] = {
        "balls_per_over": 6,
        "dates": ["2024-01-01"],
        "gender": "male",
        "match_type": "T20",
        "match_type_number": 9,
        "overs": overs_limit,
        "registry": {
            "people": {
                "Batter A": "player-a",
                "Batter B": "player-b",
                "Bowler A": "player-c",
                "Fielder A": "player-d",
            },
            "venues": {"Ground": "venue-id"},
        },
        "teams": ["Team A", "Team B"],
        "venue": "Ground",
    }
    if include_players:
        match_info["players"] = {
            "Team A": ["Batter A", "Batter B"],
            "Team B": ["Bowler A", "Fielder A"],
        }
    source_innings = innings or [
        {"team": "Team A", "overs": [{"over": 0, "deliveries": delivery_rows}]}
    ]
    return {
        "meta": {"data_version": "1.3.0", "created": "2024-01-02", "revision": 2},
        "info": match_info,
        "innings": source_innings,
    }


class CricsheetNormalizationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.logger = logging.getLogger("test_cricsheet_ingestion")
        self.logger.addHandler(logging.NullHandler())
        self.source = Path("match-123.json")

    def normalize(self, payload: dict[str, object], format_name: str = "t20i"):
        return normalize_match(payload, format_name, self.source, self.logger)

    def test_normalizes_match_and_registry_lineups(self) -> None:
        result = self.normalize(make_match())
        match = result.rows["matches"][0]
        self.assertEqual(match["match_id"], "match-123")
        self.assertEqual(match["data_version"], "1.3.0")
        self.assertEqual(result.rows["match_players"][0]["player_id"], "player-a")
        self.assertEqual(result.rows["deliveries"][0]["batter_id"], "player-a")
        self.assertEqual(result.rows["matches"][0]["venue_id"], "venue-id")

    def test_batter_runs_extras_and_total_remain_distinct(self) -> None:
        delivery = {
            "batter": "Batter A",
            "bowler": "Bowler A",
            "non_striker": "Batter B",
            "runs": {"batter": 4, "extras": 1, "total": 5},
            "extras": {"wides": 1},
        }
        result = self.normalize(make_match([delivery]))
        row = result.rows["deliveries"][0]
        self.assertEqual((row["batter_runs"], row["extras_runs"], row["total_runs"]), (4, 1, 5))

    def test_wides_and_no_balls_are_not_legal_deliveries(self) -> None:
        deliveries = [
            {
                "batter": "Batter A",
                "bowler": "Bowler A",
                "non_striker": "Batter B",
                "runs": {"batter": 0, "extras": 1, "total": 1},
                "extras": {"wides": 1},
            },
            {
                "batter": "Batter A",
                "bowler": "Bowler A",
                "non_striker": "Batter B",
                "runs": {"batter": 0, "extras": 1, "total": 1},
                "extras": {"noballs": 1},
            },
            {
                "batter": "Batter A",
                "bowler": "Bowler A",
                "non_striker": "Batter B",
                "runs": {"batter": 0, "extras": 0, "total": 0},
            },
        ]
        result = self.normalize(make_match(deliveries))
        rows = result.rows["deliveries"]
        self.assertEqual([row["legal_delivery"] for row in rows], [False, False, True])
        self.assertEqual(rows[0]["legal_ball_number_in_over"], None)
        self.assertEqual(rows[2]["legal_ball_number_in_over"], 1)
        self.assertEqual(result.rows["overs"][0]["legal_delivery_count"], 1)

    def test_over_completion_uses_source_balls_per_over(self) -> None:
        match = make_match(overs_limit=None)
        match["info"]["balls_per_over"] = 3  # type: ignore[index]
        match["innings"][0]["overs"][0]["deliveries"] = [  # type: ignore[index]
            {
                "batter": "Batter A",
                "bowler": "Bowler A",
                "non_striker": "Batter B",
                "runs": {"batter": 0, "extras": 0, "total": 0},
            }
        ] * 3
        result = self.normalize(match)
        self.assertTrue(result.rows["overs"][0]["over_complete"])

    def test_bowler_credit_rules_and_unknown_dismissal(self) -> None:
        deliveries = []
        for kind in ("bowled", "caught", "hit wicket", "run out", "retired hurt", "future kind"):
            deliveries.append(
                {
                    "batter": "Batter A",
                    "bowler": "Bowler A",
                    "non_striker": "Batter B",
                    "runs": {"batter": 0, "extras": 0, "total": 0},
                    "wickets": [{"kind": kind, "player_out": "Batter A"}],
                }
            )
        result = self.normalize(make_match(deliveries))
        credits = [row["bowler_credited"] for row in result.rows["wickets"]]
        self.assertEqual(credits, [True, True, True, False, False, None])

    def test_extras_and_innings_penalties_are_preserved(self) -> None:
        match = make_match(
            [{"batter": "Batter A", "bowler": "Bowler A", "non_striker": "Batter B",
              "runs": {"batter": 0, "extras": 2, "total": 2}, "extras": {"byes": 2}}],
            innings=[
                {
                    "team": "Team A",
                    "penalty_runs": {"pre": 5, "post": 3},
                    "overs": [
                        {
                            "over": 0,
                            "deliveries": [
                                {
                                    "batter": "Batter A",
                                    "bowler": "Bowler A",
                                    "non_striker": "Batter B",
                                    "runs": {"batter": 0, "extras": 2, "total": 2},
                                    "extras": {"byes": 2},
                                }
                            ],
                        }
                    ],
                }
            ],
        )
        result = self.normalize(match)
        self.assertEqual(result.rows["delivery_extras"][0]["extra_type"], "byes")
        self.assertEqual(result.rows["delivery_extras"][0]["runs"], 2)
        self.assertEqual(result.rows["innings"][0]["penalty_runs_pre"], 5)
        self.assertEqual(result.rows["innings"][0]["penalty_runs_post"], 3)

    def test_multiple_innings_declarations_and_super_over(self) -> None:
        match = make_match(
            innings=[
                {
                    "team": "Team A",
                    "declared": True,
                    "overs": [{"over": 0, "deliveries": []}],
                },
                {
                    "team": "Team B",
                    "target": {"runs": 42, "overs": 6},
                    "super_over": True,
                    "overs": [{"over": 0, "deliveries": []}],
                },
            ]
        )
        result = self.normalize(match)
        self.assertEqual([row["innings_order"] for row in result.rows["innings"]], [0, 1])
        self.assertTrue(result.rows["innings"][0]["declared"])
        self.assertTrue(result.rows["innings"][1]["super_over"])
        self.assertEqual(result.rows["innings"][1]["target_runs"], 42)

    def test_fractional_target_overs_are_preserved_as_source_values(self) -> None:
        match = make_match(
            innings=[
                {
                    "team": "Team B",
                    "target": {"runs": 200, "overs": 40.2},
                    "overs": [{"over": 0, "deliveries": []}],
                }
            ]
        )
        result = self.normalize(match)
        self.assertEqual(result.rows["innings"][0]["target_overs"], 40.2)

    def test_missing_optional_values_remain_null_and_annotations_are_kept(self) -> None:
        match = make_match(
            [
                {
                    "batter": "Batter A",
                    "bowler": "Bowler A",
                    "non_striker": "Batter B",
                    "runs": {"batter": 0, "extras": 0, "total": 0},
                }
            ],
            overs_limit=None,
            include_players=False,
        )
        match["info"]["missing"] = ["umpires"]  # type: ignore[index]
        row = self.normalize(match).rows["deliveries"][0]
        self.assertEqual(row["batter_runs"], 0)
        self.assertIsNone(self.normalize(match).rows["matches"][0]["overs"])
        self.assertEqual(
            json.loads(self.normalize(match).rows["matches"][0]["missing_annotations_json"]),
            ["umpires"],
        )
        self.assertIsNone(row["extras_json"])

    def test_actual_t20i_overs_anomaly_source_values_are_not_rewritten(self) -> None:
        raw_root = Path(__file__).resolve().parents[1] / "src" / "data" / "raw" / "t20i"
        if not raw_root.is_dir():
            self.skipTest("Bundled Cricsheet T20I source files are unavailable")
        anomaly_ids = {
            "894293", "1213874", "1213875", "1448360", "1448362",
            "1473145", "1473146", "1473147", "1552895", "1552896", "1552897",
        }
        observed = set()
        for match_id in anomaly_ids:
            source = raw_root / f"{match_id}.json"
            payload = json.loads(source.read_text(encoding="utf-8"))
            normalized = normalize_match(payload, "t20i", source, self.logger)
            self.assertEqual(normalized.rows["matches"][0]["overs"], 50)
            self.assertTrue(normalized.has_t20i_overs_anomaly)
            observed.add(normalized.rows["matches"][0]["match_id"])
        self.assertEqual(observed, anomaly_ids)


class CricsheetPipelineTests(unittest.TestCase):
    def test_repeat_runs_replace_output_without_duplicate_records(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            input_root = root / "raw"
            for format_name in ("test", "odi", "t20i"):
                (input_root / format_name).mkdir(parents=True)
            source = input_root / "t20i" / "100.json"
            source_bytes = json.dumps(make_match()).encode("utf-8")
            source.write_bytes(source_bytes)
            output = root / "processed" / "cricsheet"

            first = run_ingestion(input_root, output, batch_size=2)
            second = run_ingestion(input_root, output, batch_size=2)

            self.assertEqual(first["source_files"], 1)
            self.assertEqual(second["tables"]["matches"]["rows"], 1)
            self.assertEqual(second["tables"]["deliveries"]["rows"], 1)
            dataset = ds.dataset(output / "deliveries" / "format=t20i", format="parquet")
            self.assertEqual(dataset.count_rows(), 1)
            self.assertEqual(source.read_bytes(), source_bytes)

    def test_invalid_source_does_not_replace_previous_output(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            input_root = root / "raw"
            for format_name in ("test", "odi", "t20i"):
                (input_root / format_name).mkdir(parents=True)
            source = input_root / "t20i" / "100.json"
            source.write_text(json.dumps(make_match()), encoding="utf-8")
            output = root / "processed" / "cricsheet"
            run_ingestion(input_root, output, batch_size=2)

            source.write_text("{invalid json", encoding="utf-8")
            with self.assertRaises(DataValidationError):
                run_ingestion(input_root, output, batch_size=2)

            matches = ds.dataset(output / "matches" / "format=t20i", format="parquet")
            self.assertEqual(matches.count_rows(), 1)
            self.assertEqual(matches.to_table(columns=["match_id"]).column(0)[0].as_py(), "100")


if __name__ == "__main__":
    unittest.main()
