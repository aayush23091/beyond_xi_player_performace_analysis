#!/usr/bin/env python
"""Analyze transformed feature mapping to original predictors."""

import joblib
from pathlib import Path
import pandas as pd

# Load preprocessors
preprocessors = {}
for fmt in ['test', 'odi', 't20i']:
    if fmt == 'test':
        preproc_path = Path('data/processed/model_experiments/ml_models/test/artifacts/preprocessor.joblib')
    elif fmt == 'odi':
        preproc_path = Path('data/processed/model_experiments/ml_models/odi/artifacts/preprocessor.joblib')
    else:
        preproc_path = Path('data/processed/model_experiments/ml_models/t20i/artifacts/preprocessor.joblib')
    
    preprocessors[fmt] = joblib.load(preproc_path)

# Sample data
PREDICTOR_COLUMNS = [
    "innings_number",
    "opposition_team_id",
    "venue_id",
    "venue_name",
    "prior_format_innings",
    "prior_format_runs",
    "prior_format_outs",
    "prior_format_balls_faced",
    "prior_runs_last_innings",
    "runs_mean_last_5",
    "runs_mean_last_10",
    "runs_stddev_last_5",
    "runs_variance_last_5",
    "runs_stddev_last_10",
    "runs_variance_last_10",
    "strike_rate_last_5",
    "strike_rate_last_10",
    "career_average_before",
    "career_strike_rate_before",
    "opposition_innings_before",
    "opposition_runs_mean_before",
    "venue_innings_before",
    "venue_runs_mean_before",
    "days_since_previous_same_format_innings",
]

sample_df = pd.DataFrame([{
    "innings_number": 1,
    "opposition_team_id": "Team B",
    "venue_id": "v-1",
    "venue_name": "Ground One",
    "prior_format_innings": 50,
    "prior_format_runs": 2500,
    "prior_format_outs": 45,
    "prior_format_balls_faced": 3000,
    "prior_runs_last_innings": 42,
    "runs_mean_last_5": 45.0,
    "runs_mean_last_10": 50.0,
    "runs_stddev_last_5": 15.0,
    "runs_variance_last_5": 225.0,
    "runs_stddev_last_10": 18.0,
    "runs_variance_last_10": 324.0,
    "strike_rate_last_5": 85.0,
    "strike_rate_last_10": 80.0,
    "career_average_before": 55.5,
    "career_strike_rate_before": 83.3,
    "opposition_innings_before": 10,
    "opposition_runs_mean_before": 48.0,
    "venue_innings_before": 15,
    "venue_runs_mean_before": 40.0,
    "days_since_previous_same_format_innings": 30,
}], columns=PREDICTOR_COLUMNS)

print("=" * 80)
print("TRANSFORMED FEATURE MAPPING ANALYSIS")
print("=" * 80)

for fmt in ['test', 'odi', 't20i']:
    print(f"\n{'='*80}")
    print(f"FORMAT: {fmt.upper()}")
    print(f"{'='*80}")
    
    preprocessor = preprocessors[fmt]
    feature_names = list(preprocessor.get_feature_names_out())
    
    # Analyze transformers
    print(f"\nPreprocessor transformers:")
    for name, trans, cols in preprocessor.transformers_:
        print(f"  {name}: {type(trans).__name__}, cols={cols}")
    
    # Group feature names by prefix (original predictor)
    from collections import defaultdict
    groups = defaultdict(list)
    for fname in feature_names:
        # Extract original predictor name from transformed name
        # Format: "numeric__original_name" or "categorical__original_name_value"
        if fname.startswith("numeric__"):
            orig = fname[len("numeric__"):]
        elif fname.startswith("categorical__"):
            # For one-hot, format is "categorical__col_value"
            parts = fname[len("categorical__"):].split("__")
            if len(parts) >= 2:
                orig = parts[0]
            else:
                orig = "unknown"
        elif fname.startswith("missing__"):
            orig = fname[len("missing__"):]
        else:
            orig = "unknown"
        groups[orig].append(fname)
    
    print(f"\nTotal transformed features: {len(feature_names)}")
    print(f"Unique original predictors represented: {len(groups)}")
    
    # Show grouping for key predictors
    print(f"\nGrouping analysis (showing predictors with >1 transformed feature):")
    for orig, transformed_list in sorted(groups.items()):
        if len(transformed_list) > 1:
            print(f"  {orig}: {len(transformed_list)} features -> {transformed_list[:5]}{'...' if len(transformed_list) > 5 else ''}")
    
    # Check if all 24 original predictors have at least one transformed feature
    print(f"\nCoverage of original 24 predictors:")
    for orig in PREDICTOR_COLUMNS:
        if orig in groups:
            count = len(groups[orig])
            print(f"  {orig}: {count} transformed features")
        else:
            print(f"  {orig}: MISSING!")
    
    # Test transformation and verify we can sum by group
    transformed = preprocessor.transform(sample_df)
    feature_values = transformed.toarray().ravel() if hasattr(transformed, 'toarray') else transformed.ravel()
    
    print(f"\nSum of all transformed feature values: {feature_values.sum():.4f}")
    
    # Sum by original predictor group
    group_sums = {}
    for orig, transformed_list in groups.items():
        indices = [feature_names.index(f) for f in transformed_list]
        group_sum = feature_values[indices].sum()
        group_sums[orig] = group_sum
    
    print(f"Sum of group sums: {sum(group_sums.values()):.4f}")
    print(f"Match: {abs(feature_values.sum() - sum(group_sums.values())) < 1e-10}")

print("\n" + "=" * 80)
print("ANALYSIS COMPLETE")
print("=" * 80)
