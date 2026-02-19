from fastapi import FastAPI, HTTPException, UploadFile, File, Query
from fastapi.middleware.cors import CORSMiddleware
import os
import shutil

from services.ml_service import crop_model
from services.weather_service import fetch_weather_data, get_farming_advice
from schemas.prediction import PredictionInput, PredictionOutput

app = FastAPI(title="AgroPulse-AI API", version="1.0.0")

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def read_root():
    return {"message": "Welcome to AgroPulse-AI API"}

@app.post("/predict", response_model=PredictionOutput)
async def predict_price(input_data: PredictionInput):
    prediction = crop_model.predict(
        input_data.rainfall,
        input_data.temperature,
        input_data.demand,
        input_data.region_id
    )
    return PredictionOutput(**prediction)

@app.get("/weather")
async def get_weather(location: str = Query(..., description="Location for weather")):
    data = await fetch_weather_data(location)
    return data

@app.get("/market-data")
async def get_market_data(location: str = "global"):
    # Mock price logic (as previously implemented)
    import random
    base_price = 45.0 + random.uniform(-10, 10)
    data = {
        "avg_price": round(base_price, 2),
        "high_price": round(base_price * 1.2, 2),
        "low_price": round(base_price * 0.8, 2),
        "volatility": round(random.uniform(0.1, 0.4), 2),
        "demand_index": round(random.uniform(5, 9.5), 2),
        "historical_prices": [
            {"month": "Jan", "price": round(base_price * (1 + random.uniform(-0.1, 0.1)), 2)},
            {"month": "Feb", "price": round(base_price * (1 + random.uniform(-0.1, 0.1)), 2)},
            {"month": "Mar", "price": round(base_price * (1 + random.uniform(-0.1, 0.1)), 2)},
            {"month": "Apr", "price": round(base_price * (1 + random.uniform(-0.1, 0.1)), 2)},
            {"month": "May", "price": round(base_price * (1 + random.uniform(-0.1, 0.1)), 2)},
            {"month": "Jun", "price": round(base_price * (1 + random.uniform(-0.1, 0.1)), 2)},
        ]
    }
    return data

@app.post("/upload")
async def upload_dataset(file: UploadFile = File(...)):
    if not file.filename.endswith('.csv'):
        raise HTTPException(status_code=400, detail="Only CSV files allowed")
    
    file_location = f"temp_{file.filename}"
    with open(file_location, "wb+") as file_object:
        shutil.copyfileobj(file.file, file_object)
    
    success, message = crop_model.train_on_csv(file_location)
    os.remove(file_location)
    
    if not success:
        raise HTTPException(status_code=400, detail=message)
    
    return {"message": message, "status": "success"}

@app.get("/advice")
async def get_advice(condition: str = "optimal", temperature: float = 25.0):
    advice = get_farming_advice(condition, temperature)
    return {"advice": advice}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
