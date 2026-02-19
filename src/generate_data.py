import pandas as pd
import numpy as np
import os
from datetime import datetime, timedelta

def generate_crop_data(num_samples=2000):
    np.random.seed(42)
    
    # State-District mapping
    states_data = {
        'Telangana': ['Hyderabad', 'Warangal', 'Nizamabad', 'Karimnagar'],
        'Andhra Pradesh': ['Visakhapatnam', 'Vijayawada', 'Guntur', 'Nellore'],
        'Maharashtra': ['Mumbai', 'Pune', 'Nagpur', 'Nashik'],
        'Uttar Pradesh': ['Lucknow', 'Kanpur', 'Agra', 'Varanasi'],
        'Punjab': ['Ludhiana', 'Amritsar', 'Jalandhar', 'Patiala']
    }
    
    crops = ['Rice', 'Wheat', 'Maize', 'Sugarcane', 'Cotton', 'Jowar', 'Bajra', 'Tomato', 'Onion', 'Potato']
    # Markets
    markets = ['Central Market', 'Local Mandi', 'Farmers Plaza', 'Govt Yard']
    
    data = []
    start_date = datetime(2023, 1, 1)
    
    for i in range(num_samples):
        state = np.random.choice(list(states_data.keys()))
        district = np.random.choice(states_data[state])
        crop = np.random.choice(crops)
        market = np.random.choice(markets)
        date = start_date + timedelta(days=np.random.randint(0, 365+365)) # 2 years of data
        
        # Demand (arbitrary scale 1-100)
        demand = np.random.randint(10, 100)
        # Rainfall (mm)
        rainfall = np.random.uniform(50, 2000)
        
        # Base prices
        base_prices = {
            'Rice': 2000, 'Wheat': 1800, 'Maize': 1500, 'Sugarcane': 300, 
            'Cotton': 5000, 'Jowar': 1600, 'Bajra': 1400, 'Tomato': 1000, 
            'Onion': 1200, 'Potato': 800
        }
        
        base_price = base_prices[crop]
        prev_price = base_price * np.random.uniform(0.9, 1.1)
        
        # Current price logic
        price = prev_price * (1 + (demand - 50) / 1000) * (1 - (rainfall - 1000) / 20000)
        
        data.append({
            'state': state,
            'district': district,
            'crop': crop,
            'market': market,
            'date': date.strftime('%Y-%m-%d'),
            'demand': demand,
            'rainfall': rainfall,
            'previous_price': prev_price,
            'price': round(price, 2)
        })
    
    df = pd.DataFrame(data)
    os.makedirs('data', exist_ok=True)
    file_path = 'data/crop_prices.csv'
    df.to_csv(file_path, index=False)
    print(f"Dataset generated at {file_path}")

if __name__ == "__main__":
    generate_crop_data()
