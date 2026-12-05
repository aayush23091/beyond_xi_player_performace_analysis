#!/usr/bin/env python
"""Test the actual SHAPExplanationService with real models."""

import numpy as np
import pandas as pd
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[0]))

from app.data.model_loader import LoadedArtifacts, ModelMetadata, initialize_model_registry
from app.services.explanation import SHAPExplanationService, reset_explanation_service
from app.core.config import Settings

# Initialize model registry
settings = Settings()
registry = initialize_model_registry(settings)

# Get artifacts for all formats
artifacts = {}
for fmt in ['test', 'odi', 't20i']:
    artifacts[fmt] = registry.get_artifacts(fmt)
    print(f"{fmt}: model={type(artifacts[fmt].model).__name__}, preprocessor={type(artifacts[fmt].preprocessor).__name__}")

# Sample feature data
PREDICTOR_COLUMNS = [
    "innings_number", "opposition_team_id", "venue_id", "venue_name",
    "prior_format_innings", "prior_format_runs", "prior_format_outs",
    "prior_format_balls_faced", "prior_runs_last_innings",
    "runs_mean_last_5", "runs_mean_last_10", "runs_stddev_last_5",
    "runs_variance_last_5", "runs_stddev_last_10", "runs_variance_last_10",
    "strike_rate_last_5", "strike_rate_last_10", "career_average_before",
    "career_strike_rate_before", "opposition_innings_before",
    "opposition_runs_mean_before", "venue_innings_before",
    "venue_runs_mean_before", "days_since_previous_same_format_innings",
]

sample_df = pd.DataFrame([{
    "innings_number": 1,
    "opposition_team_id": "Australia",
    "venue_id": "v-1",
    "venue_name": "Melbourne Cricket Ground",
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

# Test the explanation service
reset_explanation_service()
service = SHAPExplanationService()

print("=" * 80)
print("TESTING SHAPExplanationService WITH REAL MODELS")
print("=" * 80)

for fmt in ['test', 'odi', 't20i']:
    print(f"\n{'='*80}")
    print(f"FORMAT: {fmt.upper()}")
    print(f"{'='*80}")
    
    art = artifacts[fmt]
    
    # Get model prediction first
    transformed = art.preprocessor.transform(sample_df)
    pred = art.model.predict(transformed)
    prediction = float(pred[0])
    print(f"Model prediction: {prediction}")
    
    # Get explanation
    try:
        result = service.explain(
            fmt=fmt,
            raw_features=sample_df.to_numpy(dtype=object),
            artifacts=art,
            prediction=prediction,
        )
        print(f"Explanation successful!")
        print(f"  Method: {result.method}")
        print(f"  Output scale: {result.output_scale}")
        print(f"  Expected value: {result.expected_value}")
        print(f"  Additivity residual: {result.additivity_residual}")
        print(f"  Number of contributions: {len(result.contributions)}")
        
        # Verify additivity
        contrib_sum = sum(c.shap_value for c in result.contributions)
        reconstructed = result.expected_value + contrib_sum
        print(f"  Contribution sum: {contrib_sum}")
        print(f"  Reconstructed: {reconstructed}")
        print(f"  Match: {abs(reconstructed - prediction) < 1e-4}")
        
        # Top 5 contributions
        sorted_contribs = sorted(result.contributions, key=lambda c: abs(c.shap_value), reverse=True)
        print(f"  Top 5 contributions:")
        for c in sorted_contribs[:5]:
            print(f"    {c.feature}: value={c.feature_value:.4f}, shap={c.shap_value:.6f}")
            
    except Exception as e:
        print(f"Explanation failed: {type(e).__name__}: {e}")

print("\n" + "=" * 80)
print("TEST COMPLETE")
print("=" * 80)
