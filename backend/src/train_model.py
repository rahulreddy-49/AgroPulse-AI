import pandas as pd
import numpy as np
import joblib
import os
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestRegressor
from sklearn.preprocessing import LabelEncoder
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

# Path management
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def preprocess_data(df):
    """
    Robust preprocessing for any crop dataset.
    """
    # 1. Standardize column names
    df.columns = [col.lower().strip() for col in df.columns]

    # 2. Comprehensive Column Mapping
    mapping = {
        'commodity': 'crop', 'crop_name': 'crop', 'item': 'crop', 'product': 'crop',
        'province': 'state', 'state_name': 'state', 'region': 'state',
        'city': 'district', 'district_name': 'district', 'location': 'district',
        'mandi': 'market', 'market_name': 'market',
        'modal_price': 'price', 'rate': 'price', 'value': 'price', 'cost': 'price',
        'arrival_date': 'date', 'reported_date': 'date', 'date_of_arrival': 'date'
    }
    df = df.rename(columns=mapping)

    # 3. Handle Mandatory Numeric Columns
    # price, previous_price, rainfall, demand
    numeric_cols = ['price', 'previous_price', 'rainfall', 'demand']
    for col in numeric_cols:
        if col in df.columns:
            # Force to numeric, replace invalid (like 'Sandy loam') with NaN
            df[col] = pd.to_numeric(df[col], errors='coerce')
        else:
            df[col] = 0.0
        # Fill NaN with median
        df[col] = df[col].fillna(df[col].median() if not pd.isna(df[col].median()) else 0.0)

    # 4. Handle Missing Values for non-numeric
    for col in df.columns:
        if col not in numeric_cols:
            if df[col].dtype == 'object':
                df[col] = df[col].fillna(df[col].mode()[0] if not df[col].mode().empty else 'Unknown')
    
    # 5. Remove Duplicates
    df = df.drop_duplicates()

    # 6. Date Conversion and Feature Engineering
    if 'date' in df.columns:
        df['date'] = pd.to_datetime(df['date'], errors='coerce')
        df['date'] = df['date'].fillna(pd.Timestamp.now())
        df['month'] = df['date'].dt.month
        df['year'] = df['date'].dt.year
        
        def get_season(month):
            if month in [3, 4, 5, 6]: return 'Summer'
            if month in [7, 8, 9, 10]: return 'Monsoon'
            return 'Winter'
        
        df['season'] = df['month'].apply(get_season)
        df = df.drop(columns=['date'])
    else:
        df['month'] = 1
        df['year'] = 2024
        df['season'] = 'Winter'

    # 7. Ensure Mandatory Categorical Columns Exist
    core_cats = ['state', 'district', 'crop', 'market']
    for col in core_cats:
        if col not in df.columns:
            df[col] = 'Unknown'

    return df

def train_model(data_path='data/crop_prices.csv'):
    # Step 1: Load the dataset
    df = pd.read_csv(data_path)

    # Step 2: Clean and Preprocess
    df = preprocess_data(df)

    # Step 3: Categorical Encoding
    cat_features = ['state', 'district', 'crop', 'market', 'season']
    encoders = {}

    for col in cat_features:
        le = LabelEncoder()
        # Handle unseen values by adding 'Unknown' to classes
        df[col] = df[col].astype(str)
        le.fit(df[col].unique().tolist() + ['Unknown'])
        df[col] = le.transform(df[col])
        encoders[col] = le

    # Step 4: Split into training and testing sets
    X = df.drop(columns=['price'])
    # Drop non-numeric columns that might have slipped through
    X = X.select_dtypes(include=[np.number])
    y = df['price']

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

    # Step 5: Train the Random Forest Regressor model
    rf_model = RandomForestRegressor(n_estimators=100, random_state=42)
    rf_model.fit(X_train, y_train)

    # Step 6: Evaluate model performance
    y_pred = rf_model.predict(X_test)
    mae = mean_absolute_error(y_test, y_pred)
    rmse = np.sqrt(mean_squared_error(y_test, y_pred))
    r2 = r2_score(y_test, y_pred)

    print(f"Model Training Complete!")
    print(f"MAE: {mae:.2f}")
    print(f"RMSE: {rmse:.2f}")
    print(f"R² Score: {r2:.2f}")

    # Step 7: Save assets
    model_dir = os.path.join(BASE_DIR, 'model')
    os.makedirs(model_dir, exist_ok=True)
    joblib.dump(rf_model, os.path.join(model_dir, 'crop_price_model.pkl'))
    joblib.dump(encoders, os.path.join(model_dir, 'encoders.pkl'))
    joblib.dump(X.columns.tolist(), os.path.join(model_dir, 'feature_names.pkl'))

    return rf_model, encoders, mae, rmse, r2

if __name__ == "__main__":
    train_model()
