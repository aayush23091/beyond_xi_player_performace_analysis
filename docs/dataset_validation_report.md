# Cricsheet Men's International JSON Dataset Validation

**Inspection date:** 2026-12-04
**Inspection scope:** Read-only, sequential inspection of every JSON file in the three supplied format folders. No raw files were changed, moved, renamed, or deleted. No dataset was downloaded.

## Executive summary

The datasets are in `src/data/raw/` (rather than a root-level `data/raw/`). All three expected format folders exist. The inspection found **7,193 JSON match files**: 906 Tests, 2,627 ODIs, and 3,660 T20Is.

All 7,193 files parsed as JSON. Each file had the expected match type and `gender: "male"`, and the tested core match, roster, and ball-by-ball structures were present. There were no missing dates, teams, venues, player names or player identifiers; no empty innings, overs, or delivery arrays; and no duplicate filename IDs or byte-identical JSON records.

The data is usable as the historical source for Beyond XI's derived cricket statistics and a carefully defined next-innings-runs prediction experiment. It is **not** a uniform, complete feed: some records explicitly declare missing information, optional fields vary, and there are two specific schema/metadata caveats detailed below.

## 1. Folder and file inventory

| Format folder | Exists | JSON files | Other files | Nested folders |
|---|---:|---:|---|---:|
| `src/data/raw/test/` | Yes | 906 | `README.txt`, `LICENSE.txt` | 0 |
| `src/data/raw/odi/` | Yes | 2,627 | `README.txt`, `LICENSE.txt` | 0 |
| `src/data/raw/t20i/` | Yes | 3,660 | `README.txt`, `LICENSE.txt` | 0 |
| **Total** |  | **7,193** |  | **0** |

All JSON filenames matched the numeric Cricsheet match-ID pattern (`<id>.json`). The two non-JSON files in each directory are the bundled archive documentation and license, not unexpected data files. The requested root-level `data/raw/` path is absent; the extracted files are under `src/data/raw/`.

## 2. Format and coverage

Dates below use the first value in each match's `info.dates` array as its start date. Annual counts use that same start date, so multi-day Tests count once.

| Format | Match type value | Matches | Date range | Unique teams | Unique player names | Unique player identifiers |
|---|---|---:|---|---:|---:|---:|
| Test | `Test` | 906 | 2001-12-19 – 2026-12-01 | 12 | 1,079 | 1,078 |
| ODI | `ODI` | 2,627 | 2002-06-27 – 2026-12-01 | 27 | 2,026 | 2,026 |
| T20I | `T20` | 3,660 | 2005-02-17 – 2026-12-02 | 110 | 4,799 | 4,839 |
| **Total** |  | **7,193** |  |  |  |  |

Player name and identifier counts are distinct values within each format, not a count of player appearances. Every listed roster name had a non-empty ID in `info.registry.people`. Different names/aliases can map across records, so these counts are not interchangeable with a canonical-person count.

### Matches per year

| Start year | Test | ODI | T20I |
|---:|---:|---:|---:|
| 2001 | 1 | — | — |
| 2002 | 2 | 3 | — |
| 2003 | 20 | 119 | — |
| 2004 | 17 | 79 | — |
| 2005 | 24 | 67 | 3 |
| 2006 | 39 | 119 | 8 |
| 2007 | 30 | 151 | 36 |
| 2008 | 43 | 99 | 15 |
| 2009 | 41 | 116 | 48 |
| 2010 | 43 | 105 | 56 |
| 2011 | 39 | 137 | 21 |
| 2012 | 42 | 84 | 72 |
| 2013 | 44 | 124 | 42 |
| 2014 | 41 | 104 | 58 |
| 2015 | 43 | 127 | 45 |
| 2016 | 47 | 85 | 82 |
| 2017 | 47 | 107 | 53 |
| 2018 | 47 | 105 | 74 |
| 2019 | 36 | 127 | 206 |
| 2020 | 22 | 44 | 72 |
| 2021 | 42 | 65 | 289 |
| 2022 | 43 | 148 | 444 |
| 2023 | 33 | 195 | 345 |
| 2024 | 50 | 89 | 611 |
| 2025 | 40 | 108 | 531 |
| 2026 | 30 | 120 | 549 |
| **Total** | **906** | **2,627** | **3,660** |

### Unique team names

- **Test (12):** Australia, Bangladesh, England, ICC World XI, India, Ireland, New Zealand, Pakistan, South Africa, Sri Lanka, West Indies, Zimbabwe.
- **ODI (27):** Africa XI, Asia XI, Australia, Bangladesh, Bermuda, Canada, England, Hong Kong, ICC World XI, India, Ireland, Jersey, Kenya, Namibia, Nepal, Netherlands, New Zealand, Oman, Pakistan, Papua New Guinea, Scotland, South Africa, Sri Lanka, United Arab Emirates, United States of America, West Indies, Zimbabwe.
- **T20I (110):** Argentina, Australia, Austria, Bahamas, Bahrain, Bangladesh, Belgium, Belize, Bermuda, Bhutan, Botswana, Brazil, Bulgaria, Cambodia, Cameroon, Canada, Cayman Islands, Chile, China, Cook Islands, Costa Rica, Croatia, Cyprus, Czech Republic, Denmark, England, Estonia, Eswatini, Falkland Islands, Fiji, Finland, France, Gambia, Germany, Ghana, Gibraltar, Greece, Guernsey, Hong Kong, Hungary, ICC World XI, India, Indonesia, Iran, Ireland, Isle of Man, Israel, Italy, Ivory Coast, Japan, Jersey, Kenya, Kuwait, Lesotho, Luxembourg, Malawi, Malaysia, Maldives, Mali, Malta, Mexico, Mongolia, Mozambique, Myanmar, Namibia, Nepal, Netherlands, New Zealand, Nigeria, Norway, Oman, Pakistan, Panama, Papua New Guinea, Peru, Philippines, Portugal, Qatar, Romania, Rwanda, Samoa, Saudi Arabia, Scotland, Serbia, Seychelles, Sierra Leone, Singapore, Slovenia, South Africa, South Korea, Spain, Sri Lanka, St Helena, Suriname, Swaziland, Sweden, Switzerland, Tanzania, Thailand, Timor-Leste, Turkey, Turks and Caicos Island, Uganda, United Arab Emirates, United States of America, Uzbekistan, Vanuatu, West Indies, Zambia, Zimbabwe.

## 3. JSON structure and representative records

The inspected files use Cricsheet JSON format version **1.3.0**. Each file has the same top-level keys: `meta`, `info`, and `innings`. `meta` consistently contains `data_version`, `created`, and `revision`. `info` contains match metadata, while innings contain an ordered list of overs and deliveries.

The following nine examples were selected by earliest, midpoint, and latest start date within each format. Each sample was inspected for metadata, match details, roster/registry, innings, over and delivery counts, extras, and wicket kinds. In the compact innings summaries, extras list the types present (not their run totals); wickets list dismissal kinds.

| Format / file | `meta` (`version`, created, revision) | Match details (`match_type`, gender, dates; teams; venue) | Players in roster / registry | Innings: team — overs / deliveries; extras; wicket kinds |
|---|---|---|---|---|
| Test `63963.json` | `1.3.0`, 2024-08-07, 2 | `Test`, male, 2001-12-19–23; England / India; M Chinnaswamy Stadium, Bangalore | 11 + 11 / 26 people, 1 venue ID | England — 124 / 744; byes, legbyes, noballs; caught, run out, handled the ball, lbw. India — 95 / 570; byes, legbyes, noballs; caught, bowled, stumped, run out. England — 8 / 43; byes; no wickets. |
| Test `915773.json` | `1.3.0`, 2015-10-18, 3 | `Test`, male, 2015-10-14–17; Sri Lanka / West Indies; Galle International Stadium | 11 + 11 / 28 people, 1 venue ID | Sri Lanka — 153 / 922; byes, legbyes, noballs, wides; caught, caught and bowled, lbw, bowled. West Indies — 82 / 500; byes, legbyes, noballs, wides; lbw, bowled, caught, stumped. West Indies — 69 / 416; byes, legbyes, noballs, wides; bowled, lbw, caught, run out, stumped. |
| Test `1539443.json` | `1.3.0`, 2026-12-02, 1 | `Test`, male, 2026-11-27–12-01; New Zealand / India; Hagley Oval, Christchurch | 11 + 12 / 28 people, 1 venue ID | New Zealand — 117 / 712; byes, legbyes, noballs; lbw, caught, caught and bowled. India — 87 / 526; byes, legbyes, noballs, wides; bowled, caught. New Zealand — 75 / 455; legbyes, noballs, wides; bowled, caught and bowled, caught. India — 66 / 397; legbyes, noballs, wides; caught. |
| ODI `66283.json` | `1.3.0`, 2025-10-27, 2 | `ODI`, male, 2002-06-27; England / Sri Lanka; Trent Bridge | 11 + 11 / 26 people, 1 venue ID | England — 50 / 307; byes, legbyes, noballs, wides; lbw, caught, bowled. Sri Lanka — 50 / 310; byes, legbyes, noballs, wides; caught, bowled, run out. |
| ODI `722341.json` | `1.3.0`, 2015-01-18, 2 | `ODI`, male, 2015-01-18; South Africa / West Indies; Wanderers Stadium, Johannesburg | 11 + 11 / 28 people, 1 venue ID | South Africa — 50 / 305; legbyes, noballs, wides; caught. West Indies — 50 / 312; byes, legbyes, noballs, wides; caught, lbw. |
| ODI `1525664.json` | `1.3.0`, 2026-12-02, 1 | `ODI`, male, 2026-12-01; Bangladesh / South Africa; Buffalo Park, KuGumpo City | 11 + 11 / 27 people, 1 venue ID | Bangladesh — 50 / 302; legbyes, wides; lbw, bowled, caught, run out. South Africa — 37 / 227; legbyes, noballs, wides; caught, bowled. |
| T20I `211048.json` | `1.3.0`, 2013-02-22, 2 | `T20`, male, 2005-02-17; New Zealand / Australia; Eden Park, Auckland | 11 + 11 / 26 people, 1 venue ID | Australia — 20 / 123; legbyes, wides; caught, bowled. New Zealand — 20 / 122; wides; bowled, caught, run out. |
| T20I `1398295.json` | `1.3.0`, 2023-09-19, 4 | `T20`, male, 2023-09-19; Malaysia / Hong Kong; Bayuemas Oval, Kuala Lumpur | 11 + 11 / 26 people, 1 venue ID | Malaysia — 20 / 133; byes, legbyes, noballs, wides; caught, bowled, lbw. Hong Kong — 19 / 115; legbyes, wides; caught, bowled, lbw, stumped. |
| T20I `1528710.json` | `1.3.0`, 2026-12-02, 1 | `T20`, male, 2026-12-02; Australia / England; Manuka Oval, Canberra | 11 + 11 / 27 people, 1 venue ID | Australia — 20 / 122; legbyes, wides; caught, caught and bowled, run out. England — 20 / 120; byes, legbyes, wides; caught, caught and bowled, stumped, bowled, run out. |

The compact summaries above are not an exhaustive listing of each delivery. At delivery level the common shape is `batter`, `bowler`, `non_striker`, and `runs` (`batter`, `extras`, and `total`). `extras` and `wickets` are conditional delivery keys; when present they contain extra-type/run mappings and wicket entries, respectively. All inspected delivery records also contain `actual_delivery`.

## 4. Validation results

| Check | Test | ODI | T20I | Result |
|---|---:|---:|---:|---|
| JSON files checked | 906 | 2,627 | 3,660 | All parsed successfully |
| Corrupt / invalid JSON | 0 | 0 | 0 | Pass |
| Missing root `meta`, `info`, or `innings` | 0 | 0 | 0 | Pass |
| Missing metadata `data_version`, `created`, or `revision` | 0 | 0 | 0 | Pass |
| Missing required match type / gender / dates / teams / venue / roster / player IDs | 0 | 0 | 0 | Pass |
| Unexpected match type | 0 | 0 | 0 | Pass (`Test`, `ODI`, and `T20` as expected) |
| Gender other than `male` | 0 | 0 | 0 | Pass |
| Empty or missing innings / overs / deliveries | 0 | 0 | 0 | Pass |
| Duplicate numeric filename IDs / exact duplicate JSON contents | 0 | 0 | 0 | Pass |
| Matches with `info.missing` marker(s) | 1 | 164 | 398 | See detail below |
| `info.supersubs` absent | 906 | 2,573 | 3,659 | Format-documentation mismatch; see below |

The required-field row reflects actual core match data and player identity mappings. The official JSON reference also labels `info.supersubs` required; its actual presence does not match that reference, as quantified separately below. The archive data remains parseable, and ingestion should tolerate the absent field rather than infer a value.

Additional checks found:

- All files use `meta.data_version: "1.3.0"`. `meta.created` values parse as dates and `meta.revision` values are positive integers.
- `info.balls_per_over` is 6 in all 7,193 matches; `info.team_type` is `international` throughout.
- All dates are valid ISO dates; each match has dates and exactly two non-empty team names. All have a non-empty venue.
- Every roster entry has a non-empty player name and a corresponding non-empty `info.registry.people` identifier. There were no missing player identifiers; all matches also had a `registry.venues` mapping.
- Every innings contains overs, every over contains deliveries, and every delivery has the required batter/bowler/non-striker/runs structure. Run components are explicitly represented, including legitimate zero run values.
- Filename IDs are numeric and unique across all three folders. No two JSON files have identical SHA-256 content. `info.match_type_number`, however, repeats in 3 ODI groups and 14 T20I groups, so it should not be used as a unique match key.

### Explicitly marked missing information

Cricsheet's optional `info.missing` field appears in **563 matches** (1 Test, 164 ODI, 398 T20I). It is a valid list of missing-data annotations, not invalid JSON. It flags missing `player_of_match` information in 1 Test, 43 ODI, and 167 T20I records; missing `reviews` in 1 ODI and 13 T20I records; missing `powerplays` in 129 ODI and 1 T20I records; and missing `umpires` in 260 T20I records. A match can carry more than one annotation. In a single T20I record, the same missing-field label occurs more than once.

These are explicit source limitations. Preserve them during ingestion so downstream use can distinguish an absent source value from an observed value of zero or an empty result.

### Optional-field presence

Counts are match files with the field present (not necessarily non-empty):

| `info` field | Test (906) | ODI (2,627) | T20I (3,660) |
|---|---:|---:|---:|
| `city` | 808 | 2,346 | 3,537 |
| `event` | 898 | 2,613 | 3,598 |
| `officials` | 906 | 2,627 | 3,400 |
| `overs` | 0 | 2,627 | 3,660 |
| `player_of_match` | 896 | 2,480 | 3,335 |
| `venue` | 906 | 2,627 | 3,660 |
| `missing` | 1 | 164 | 398 |
| `supersubs` | 0 | 54 | 1 |
| `bowl_out` | 0 | 0 | 2 |

`info.overs` is absent for all Tests as expected for a non-limited-overs format. Conversely, 11 T20I records have `match_type: "T20"` but `info.overs: 50` even though their innings are 16–20 overs long: `894293`, `1213874`, `1213875`, `1448360`, `1448362`, `1473145`, `1473146`, `1473147`, `1552895`, `1552896`, and `1552897`. These should be reviewed or handled as a metadata inconsistency; do not infer the match format from `info.overs` alone.

## 5. Ball-by-ball coverage and data-quality considerations

| Format | Innings | Overs | Delivery records |
|---|---:|---:|---:|
| Test | 3,366 | 289,307 | 1,743,527 |
| ODI | 5,197 | 227,345 | 1,393,517 |
| T20I | 7,331 | 132,547 | 823,290 |
| **Total** | **15,894** | **649,199** | **3,960,334** |

These are counts of recorded JSON objects, not legal balls. A delivery object can describe a wide or no-ball and should not automatically increment legal-ball/over calculations. In these files, `extras` is absent on most ordinary deliveries and appears only when there are extras; no empty `extras` objects or zero-valued extra components were found. `wickets` is similarly absent when no dismissal is recorded. An absent optional key is therefore not equivalent to a missing required value.

Format differences and conditional structures found:

- **Tests:** `info.overs` is absent; matches span multiple dates and contain one to four innings. Innings may be declared, and innings length is not bounded by the limited-overs quota. The scan found 535 innings with `declared: true`.
- **ODIs:** all have `info.overs: 50`; innings can include `target`, `powerplays`, `super_over`, declarations/penalty or miscounted-over metadata, and may be shortened.
- **T20Is:** almost all have `info.overs: 20`; 11 have the 50-over metadata anomaly above. Innings can include `target`, `powerplays`, and super-over innings. There are 70 innings marked `super_over`.
- **Across formats:** the top-level structure and core delivery/runs fields are consistent. `city`, `event`, `officials`, `player_of_match`, and other match/innings annotations are optional. `info.missing` may explicitly identify omissions. Registry IDs are available for the listed people and venues in these files, but should be retained as source identifiers rather than assumed to be a complete external player profile.
- Extras include `wides`, `byes`, `legbyes`, `noballs`, and `penalty`. Wicket kinds include standard bowler-credit dismissals and non-bowler-credit events such as run outs, retired hurt, and retired not out. A wicket entry's `fielders` is itself optional.

Potential statistical pitfalls include:

1. Use `runs.batter`, `runs.extras`, and `runs.total` for their distinct meanings; do not derive batter runs from total runs.
2. Derive legal balls using extras rules, not delivery-array length. Respect `balls_per_over` rather than hard-coding it, even though it is uniformly six here.
3. Apply dismissal-kind rules before crediting bowler wickets; not every wicket is credited to the bowler.
4. Account for innings-level `penalty_runs`, declarations, targets, reduced innings, and super overs. Keep regulation innings separate from tie-break innings.
5. Preserve source omissions and source revisions. Do not silently coerce absent data to zero or assume a missing optional field means a recorded negative.

## 6. Suitability for Beyond XI

The historical ball-by-ball records support reproducible derivation of batting, bowling, innings, and match summaries, subject to the rules above. For a **next-innings runs** experiment, the data has match context, team lineups, ordered innings, targets where applicable, and delivery sequences from which historical innings totals and prior-innings features can be constructed.

Before modeling, define the prediction point and target precisely (for example, regulation innings total, with super overs excluded; or a target from a specified live state). Use only features known before that point to avoid leakage. Tests need separate handling because they can have three or four innings, declarations, and no fixed overs. For ODI/T20I, handle interrupted/shortened innings, targets, no-result or tied matches, and super overs explicitly. The source does not provide live feeds, player fitness, pitch/weather measurements, or other external features; this is a historical-data baseline, not a guarantee of prediction accuracy or production-ready live coverage.

## 7. Recommended next processing stage

1. Keep the supplied raw files immutable and retain filename match ID, format, `meta.data_version`, `meta.revision`, and source/license provenance in the ingestion record.
2. Build a tolerant importer for the documented nested structure. Treat optional fields and the observed `supersubs` discrepancy as nullable/absent; preserve `info.missing` rather than dropping its annotations.
3. Use filename match IDs as the stable match key. Do not key records by `match_type_number`.
4. Normalize matches, teams, people/registry IDs, innings, overs, deliveries, extras, and wickets while preserving raw values and source order.
5. Add explicit QA for the 11 T20I `info.overs: 50` records and track the outcome of that review; do not automatically rewrite source values.
6. Add cricket-rule-aware derived-stat tests for legal balls, batter runs, extras, dismissal credit, declarations, targets, and super overs before publishing aggregate analytics.
7. For prediction work, version a precise target/feature contract, label incomplete or source-marked matches, and split evaluation by time and whole match rather than randomly splitting deliveries from the same match.

## 8. Source and license attribution

The per-format `LICENSE.txt` files identify the database license as the **Open Data Commons Attribution License (ODC-By)**. Cricsheet states that non-XML match data is made available under this license; the XML data uses a different license. Preserve the supplied license and attribution notices. Public use or redistribution should provide the attribution and license notice required by ODC-By; consult the full license for the applicable terms.

- Source: [Cricsheet downloads](https://cricsheet.org/downloads/)
- Format specification: [Cricsheet JSON format](https://cricsheet.org/format/json/)
- Licensing details: [Cricsheet licensing](https://cricsheet.org/licensing/)
- Full license: [Open Data Commons Attribution License (ODC-By)](https://opendatacommons.org/licenses/by/1.0/)
- Bundled copy: [`src/data/raw/test/LICENSE.txt`](../src/data/raw/test/LICENSE.txt)

Suggested attribution: **“Cricsheet match data, https://cricsheet.org/ (ODC-By).”** If data is transformed or redistributed, state that changes were made and retain the required notices.

## Inspection limitations

The inspection parsed each JSON file sequentially and checked the structures and values described above. It did not independently verify every ball against an external scorecard, adjudicate historical cricket-rule interpretations, or assess legal rights beyond recording the bundled license and Cricsheet's licensing page. No statistics were invented or imputed.
