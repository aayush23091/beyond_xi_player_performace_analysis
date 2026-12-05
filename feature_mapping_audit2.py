#!/usr/bin/env python
"""Analyze transformed feature mapping to original predictors - improved version."""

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
print("TRANSFORMED FEATURE MAPPING ANALYSIS (IMPROVED)")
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
        if hasattr(trans, 'named_steps'):
            for step_name, step in trans.named_steps.items():
                print(f"    Step: {step_name} -> {type(step).__name__}")
    
    # Group feature names by original predictor using the ColumnTransformer's logic
    from collections import defaultdict
    groups = defaultdict(list)
    
    # Use the preprocessor's internal logic to map back
    # The ColumnTransformer stores the mapping in transformers_
    for name, trans, cols in preprocessor.transformers_:
        if name == 'remainder':
            continue
        if hasattr(trans, 'get_feature_names_out'):
            # This transformer can provide its own feature names
            trans_features = trans.get_feature_names_out()
            # Each feature corresponds to one of the input columns
            # We need to map each output feature back to its input column
            if hasattr(trans, 'named_steps'):
                # It's a pipeline - the last step might be the one generating names
                # For OneHotEncoder, it generates multiple features per input column
                pass
            # For now, use a heuristic based on the feature name prefix
            for i, fname in enumerate(trans_features):
                # The feature names from ColumnTransformer are prefixed with transformer name
                # e.g., "numeric__innings_number" or "categorical__opposition_team_id_England"
                if fname.startswith(f"{name}__"):
                    suffix = fname[len(f"{name}__"):]
                    # For numeric, it's 1:1 mapping
                    # For categorical (one-hot), it's original_col_value
                    if name == 'numeric':
                        groups[suffix].append(fname)
                    elif name == 'categorical':
                        # Find which original column this belongs to
                        for col in cols:
                            if suffix.startswith(f"{col}_"):
                                groups[col].append(fname)
                                break
                        else:
                            groups['unknown_categorical'].append(fname)
                else:
                    groups['unknown_prefix'].append(fname)
    
    print(f"\nTotal transformed features: {len(feature_names)}")
    print(f"Unique original predictors represented: {len(groups)}")
    
    # Show grouping
    print(f"\nGrouping analysis:")
    for orig in sorted(groups.keys()):
        count = len(groups[orig])
        if count > 5:
            print(f"  {orig}: {count} features -> {groups[orig][:5]}...")
        else:
            print(f"  {orig}: {count} features -> {groups[orig]}")
    
    # Check coverage of original 24 predictors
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
        if orig.startswith('unknown'):
            continue
        indices = [feature_names.index(f) for f in transformed_list]
        group_sum = feature_values[indices].sum()
        group_sums[orig] = group_sum
    
    total_group_sum = sum(group_sums.values())
    print(f"Sum of group sums: {total_group_sum:.4f}")
    print(f"Match: {abs(feature_values.sum() - total_group_sum) < 1e-10}")
    
    # Show per-predictor sums
    print(f"\nPer-predictor transformed value sums:")
    for orig in PREDICTOR_COLUMNS:
        if orig in group_sums:
            print(f"  {orig}: {group_sums[orig]:.4f}")

print("\n" + "=" * 80)
print("ANALYSIS COMPLETE")
print("=" * 80)
