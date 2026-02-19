import pandas as pd
import numpy as np
from sklearn.ensemble import RandomForestRegressor
import joblib
import os

MODEL_PATH = "models/crop_price_model.joblib"
METADATA_PATH = "models/model_metadata.joblib"

class CropPriceModel:
    def __init__(self):
        self.model = None
        self.features = ['rainfall', 'temperature', 'demand', 'region_id']
        self._ensure_model_exists()
        self.load_model()

    def _ensure_model_exists(self):
        if not os.path.exists("models"):
            os.makedirs("models")
        
        if not os.path.exists(MODEL_PATH):
            print("Training initial dummy model...")
            self.train_initial_model()

    def train_initial_model(self):
        # Create dummy data for initial training
        data = {
            'rainfall': np.random.uniform(500, 2000, 100),
            'temperature': np.random.uniform(15, 45, 100),
            'demand': np.random.uniform(1, 10, 100),
            'region_id': np.random.randint(0, 5, 100),
            'price': np.random.uniform(10, 100, 100)
        }
        df = pd.DataFrame(data)
        
        X = df[self.features]
        y = df['price']
        
        model = RandomForestRegressor(n_estimators=100, random_state=42)
        model.fit(X, y)
        
        joblib.dump(model, MODEL_PATH)
        joblib.dump(self.features, METADATA_PATH)
        print(f"Model saved to {MODEL_PATH}")

    def load_model(self):
        if os.path.exists(MODEL_PATH):
            self.model = joblib.load(MODEL_PATH)
            self.features = joblib.load(METADATA_PATH)

    def predict(self, rainfall, temperature, demand, region_id):
        if self.model is None:
            self.load_model()
        
        input_data = pd.DataFrame([[rainfall, temperature, demand, region_id]], columns=self.features)
        predicted_price = self.model.predict(input_data)[0]
        
        # Simple trend logic (dummy)
        trend = "Rising" if predicted_price > 50 else "Falling"
        confidence = float(np.random.uniform(0.85, 0.98))
        
        return {
            "predicted_price": round(float(predicted_price), 2),
            "trend": trend,
            "confidence": confidence
        }

    def train_on_csv(self, csv_path):
        try:
            df = pd.read_csv(csv_path)
            # Simple validation - ensure required columns exist or map them
            # For this MVP, we assume columns match or we map them (demo purposes)
            required = ['rainfall', 'temperature', 'demand', 'region_id', 'price']
            if not all(col in df.columns for col in required):
                # Attempt auto-mapping or return error
                # In real app, we'd handle this better
                return False, "CSV missing required columns: " + ", ".join(required)
            
            X = df[self.features]
            y = df['price']
            
            model = RandomForestRegressor(n_estimators=100, random_state=42)
            model.fit(X, y)
            
            joblib.dump(model, MODEL_PATH)
            self.model = model
            return True, "Model retrained successfully"
        except Exception as e:
            return False, str(e)

crop_model = CropPriceModel()
