import numpy as np
import pandas as pd
import joblib
from prediction_features.engine import PREDICTOR_COLUMNS

# Load test preprocessor
preproc = joblib.load('data/processed/model_experiments/ml_models/test/artifacts/preprocessor.joblib')

# Create a sample feature array (24 features)
raw_features = np.array([[1, 'Australia', 'venue_1', "Lord's", 50, 2000, 40, 3000, 45, 35.0, 32.0, 10.0, 100.0, 12.0, 144.0, 40.0, 38.0, 45.0, 55.0, 10, 30.0, 5, 40.0, 30]], dtype=object)
print('Raw features shape:', raw_features.shape)

# Convert to DataFrame
raw_features_df = pd.DataFrame(raw_features, columns=PREDICTOR_COLUMNS)
print('DataFrame columns:', list(raw_features_df.columns))
print('DataFrame dtypes:', raw_features_df.dtypes.tolist())

# Transform
transformed = preproc.transform(raw_features_df)
print('Transformed shape:', transformed.shape)
print('Transformed type:', type(transformed))
print('Feature names out:', preproc.get_feature_names_out()[:10])
