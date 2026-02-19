import joblib
import pandas as pd
import numpy as np
from datetime import datetime

# Load the saved model and encoders
def load_assets():
    model = joblib.load('model/crop_price_model.pkl')
    encoders = joblib.load('model/encoders.pkl')
    feature_names = joblib.load('model/feature_names.pkl')
    return model, encoders, feature_names

def predict_single_price(state, district, crop, market, demand, rainfall, prev_price, date_obj):
    """
    Function to predict crop price based on inputs.
    """
    model, encoders, feature_names = load_assets()
    
    # Process categorical features
    try:
        data = {
            'state': [encoders['state'].transform([state])[0]],
            'district': [encoders['district'].transform([district])[0]],
            'crop': [encoders['crop'].transform([crop])[0]],
            'market': [encoders['market'].transform([market])[0]],
            'demand': [demand],
            'rainfall': [rainfall],
            'previous_price': [prev_price],
            'month': [date_obj.month],
            'year': [date_obj.year]
        }
        
    except ValueError as e:
        return f"Error: {e}. One of the input values is unknown to the model."

    # Create feature dataframe with correct order
    X = pd.DataFrame(data)[feature_names]
    
    # Predict
    prediction = model.predict(X)[0]
    return round(float(prediction), 2)
