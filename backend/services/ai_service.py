from fastapi import APIRouter, UploadFile, File, HTTPException, Query
import random
from pydantic import BaseModel
from typing import List, Optional

router = APIRouter()

class DiseaseResponse(BaseModel):
    disease: str
    confidence: float
    recommended_treatment: str

class ArbitrageResponse(BaseModel):
    crop: str
    buy_market: str
    buy_price: float
    sell_market: str
    sell_price: float
    profit_margin: float

# Mock Data for Diseases
DISEASES = [
    {"name": "Healthy", "treatment": "Continue regular monitoring and optimal irrigation."},
    {"name": "Leaf Rust", "treatment": "Apply fungicide (Triazoles or Strobilurins) within 48 hours."},
    {"name": "Powdery Mildew", "treatment": "Spray sulfur-based fungicides; improve air circulation."},
    {"name": "Blight", "treatment": "Remove infected leaves; apply copper-based sprays."},
    {"name": "Bacterial Spot", "treatment": "Use streptomycin or copper-oxychloride sprays; avoid overhead irrigation."}
]

# Mock Data for Markets
MARKETS = ["APMC Hyderabad", "APMC Pune", "APMC Nagpur", "APMC Bangalore", "APMC Mumbai", "APMC Indore"]

@router.post("/detect-disease", response_model=DiseaseResponse)
async def detect_disease(file: UploadFile = File(...)):
    # In a real scenario, we would load a .h5 or .pth model here
    # and perform inference: model.predict(image)
    if not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Invalid file type. Please upload a JPG or PNG.")

    # Simulating AI processing time
    # (Mock model logic)
    selected = random.choice(DISEASES)
    confidence = round(random.uniform(0.85, 0.99), 2)
    
    return {
        "disease": selected["name"],
        "confidence": confidence,
        "recommended_treatment": selected["treatment"]
    }

@router.get("/market-arbitrage", response_model=ArbitrageResponse)
async def get_arbitrage(crop: str = Query(..., description="Crop name for arbitrage")):
    # Logic to find price gaps across markets
    buy_market = random.choice(MARKETS)
    sell_market = random.choice([m for m in MARKETS if m != buy_market])
    
    base_price = random.randint(2000, 5000)
    gap = random.randint(200, 800)
    
    return {
        "crop": crop.capitalize(),
        "buy_market": buy_market,
        "buy_price": float(base_price),
        "sell_market": sell_market,
        "sell_price": float(base_price + gap),
        "profit_margin": float(gap)
    }
