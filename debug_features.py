#!/usr/bin/env python
"""Debug feature names from preprocessor."""

import joblib
from pathlib import Path

# Load preprocessor
preproc_path = Path('data/processed/model_experiments/ml_models/test/artifacts/preprocessor.joblib')
preprocessor = joblib.load(preproc_path)

feature_names = list(preprocessor.get_feature_names_out())
print(f"Total features: {len(feature_names)}")
print(f"First 30: {feature_names[:30]}")
print(f"Last 30: {feature_names[-30:]}")

# Check transformers
print("\nTransformers:")
for name, trans, cols in preprocessor.transformers_:
    print(f"  {name}: cols={cols}")
    if hasattr(trans, 'get_feature_names_out'):
        try:
            trans_fn = trans.get_feature_names_out()
            print(f"    Feature names: {trans_fn[:10]}... (total: {len(trans_fn)})")
        except Exception as e:
            print(f"    Error getting feature names: {e}")
    if hasattr(trans, 'named_steps'):
        for step_name, step in trans.named_steps.items():
            print(f"    Step: {step_name} -> {type(step).__name__}")
            if hasattr(step, 'get_feature_names_out'):
                try:
                    step_fn = step.get_feature_names_out()
                    print(f"      Step feature names: {step_fn[:10]}... (total: {len(step_fn)})")
                except Exception as e:
                    print(f"      Error: {e}")
