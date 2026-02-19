import pandas as pd
import numpy as np
import joblib
import os
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestRegressor
from sklearn.preprocessing import LabelEncoder
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

def train_model(data_path='data/crop_prices.csv'):
    # Step 1: Load the dataset
    df = pd.read_csv(data_path)

    # Step 2: Data Preprocessing
    df['date'] = pd.to_datetime(df['date'])
    df['month'] = df['date'].dt.month
    df['year'] = df['date'].dt.year
    df = df.drop(columns=['date'])

    # Categorical features
    cat_features = ['state', 'district', 'crop', 'market']
    encoders = {}

    for col in cat_features:
        le = LabelEncoder()
        df[col] = le.fit_transform(df[col])
        encoders[col] = le

    # Step 3: Split into training and testing sets
    X = df.drop(columns=['price'])
    y = df['price']

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

    # Step 4: Train the Random Forest Regressor model
    rf_model = RandomForestRegressor(n_estimators=100, random_state=42)
    rf_model.fit(X_train, y_train)

    # Step 5: Evaluate model performance
    y_pred = rf_model.predict(X_test)
    mae = mean_absolute_error(y_test, y_pred)
    rmse = np.sqrt(mean_squared_error(y_test, y_pred))
    r2 = r2_score(y_test, y_pred)

    print(f"Model Training Complete!")
    print(f"MAE: {mae:.2f}")
    print(f"RMSE: {rmse:.2f}")
    print(f"R² Score: {r2:.2f}")

    # Step 6: Save the trained model and encoders
    os.makedirs('model', exist_ok=True)
    joblib.dump(rf_model, 'model/crop_price_model.pkl')
    joblib.dump(encoders, 'model/encoders.pkl')
    
    # Store feature names to ensure order in prediction
    joblib.dump(X.columns.tolist(), 'model/feature_names.pkl')

    print("Model and encoders saved to model/ folder.")
    return rf_model, encoders, mae, rmse, r2

if __name__ == "__main__":
    train_model()
