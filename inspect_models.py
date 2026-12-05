import joblib
from pathlib import Path

# Load the model artifacts for all three formats
for fmt in ['test', 'odi', 't20i']:
    if fmt == 'test':
        model_path = Path('data/processed/model_experiments/ml_models/test/artifacts/xgboost.joblib')
        preproc_path = Path('data/processed/model_experiments/ml_models/test/artifacts/preprocessor.joblib')
    elif fmt == 'odi':
        model_path = Path('data/processed/model_experiments/ml_models/odi/artifacts/random_forest.joblib')
        preproc_path = Path('data/processed/model_experiments/ml_models/odi/artifacts/preprocessor.joblib')
    else:
        model_path = Path('data/processed/model_experiments/ml_models/t20i/artifacts/xgboost.joblib')
        preproc_path = Path('data/processed/model_experiments/ml_models/t20i/artifacts/preprocessor.joblib')
    
    model = joblib.load(model_path)
    preprocessor = joblib.load(preproc_path)
    print(f'{fmt}: model={type(model).__module__}.{type(model).__name__}, preprocessor={type(preprocessor).__module__}.{type(preprocessor).__name__}')
    print(f'  feature_names_in_: {getattr(preprocessor, "feature_names_in_", "N/A")}')
    fnames = preprocessor.get_feature_names_out()
    print(f'  get_feature_names_out: {fnames[:10]}... (total: {len(fnames)})')
    print()
