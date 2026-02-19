import joblib
import pandas as pd
import numpy as np
import os
from datetime import datetime

# Path management
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Load the saved model and encoders
def load_assets():
    model_path = os.path.join(BASE_DIR, 'model', 'crop_price_model.pkl')
    encoders_path = os.path.join(BASE_DIR, 'model', 'encoders.pkl')
    feature_names_path = os.path.join(BASE_DIR, 'model', 'feature_names.pkl')
    
    model = joblib.load(model_path)
    encoders = joblib.load(encoders_path)
    feature_names = joblib.load(feature_names_path)
    return model, encoders, feature_names

def predict_single_price(state, district, crop, market, demand, rainfall, prev_price, date_obj):
    """
    Function to predict crop price based on inputs.
    """
    try:
        model, encoders, feature_names = load_assets()
    except FileNotFoundError:
        return 0.0 # Return empty if no model exists

    # Season Feature
    month_val = date_obj.month
    def get_season(month):
        month = int(month)
        if 3 <= month <= 6: return 'Summer'
        if 7 <= month <= 10: return 'Monsoon'
        return 'Winter'
    season_val = get_season(month_val)

    # Helper function to safely transform categorical values
    def safe_encode(encoder, value):
        val_str = str(value)
        if val_str in encoder.classes_:
            return encoder.transform([val_str])[0]
        else:
            return encoder.transform(['Unknown'])[0]

    # Process features
    data = {
        'state': [safe_encode(encoders['state'], state)],
        'district': [safe_encode(encoders['district'], district)],
        'crop': [safe_encode(encoders['crop'], crop)],
        'market': [safe_encode(encoders['market'], market)],
        'season': [safe_encode(encoders['season'], season_val)],
        'demand': [float(demand)],
        'rainfall': [float(rainfall)],
        'previous_price': [float(prev_price)],
        'month': [month_val],
        'year': [date_obj.year]
    }

    # Create feature dataframe with correct order
    X = pd.DataFrame(data)[feature_names]
    
    # Prediction
    prediction = model.predict(X)[0]
    return float(prediction)
    prediction = model.predict(X)[0]
    return round(float(prediction), 2)
