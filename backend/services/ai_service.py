import hashlib
import random
from typing import List, Optional
from fastapi import APIRouter, UploadFile, File, HTTPException, Query
from pydantic import BaseModel

from schemas.prediction import DataClassification, SYNTHETIC_ARBITRAGE_DISCLAIMER
from services.ml_service import get_crop_baseline

router = APIRouter()


class DiseaseResponse(BaseModel):
    disease: str
    confidence: float
    severity: str
    symptoms: str
    recommended_treatment: str
    preventive_measures: str
    data_classification: DataClassification = DataClassification.SYNTHETIC_DEMO_DATA
    provenance_status: str = "heuristic_simulation"
    detection_method: str = "filename_keyword_and_byte_hash_heuristic"
    is_synthetic: bool = True
    is_verified_vision_model: bool = False
    source_name: str = "AgroPulse Heuristic Foliage Simulator (No Computer-Vision Model)"
    disclaimer: str = (
        "Heuristic / Simulated Screening Only — No trained plant-pathology computer-vision model is active. "
        "Outputs are illustrative and must not replace field scouting or laboratory diagnosis."
    )


class ArbitrageOpportunity(BaseModel):
    buy_market: str
    buy_price: float
    sell_market: str
    sell_price: float
    gross_margin: float
    estimated_transport: float
    net_profit: float
    roi_percent: float
    distance_km: int


class ArbitrageResponse(BaseModel):
    crop: str
    buy_market: str
    buy_price: float
    sell_market: str
    sell_price: float
    profit_margin: float
    estimated_transport: float
    net_profit: float
    roi_percent: float
    distance_km: int
    opportunities: List[ArbitrageOpportunity]
    data_classification: DataClassification = DataClassification.SYNTHETIC_DEMO_DATA
    source_name: str = "AgroPulse Static APMC Hub Simulator"
    as_of_date: Optional[str] = None
    is_synthetic: bool = True
    disclaimer: Optional[str] = SYNTHETIC_ARBITRAGE_DISCLAIMER


DISEASES = [
    {
        "name": "Healthy Foliage",
        "severity": "None",
        "symptoms": "Uniform chlorophyll distribution with intact leaf margins and no necrotic lesions.",
        "treatment": "No fungicide needed. Continue scheduled irrigation and balanced NPK nutrition.",
        "prevention": "Maintain field sanitation and monitor weekly during humid transitions.",
    },
    {
        "name": "Leaf Rust (Puccinia spp.)",
        "severity": "Moderate",
        "symptoms": "Small, scattered orange-brown pustules clustered across upper and lower leaf blades.",
        "treatment": "Apply Triazole or Strobilurin fungicide (e.g., Propiconazole 25% EC @ 1 ml/L) within 48 hours.",
        "prevention": "Use rust-resistant cultivars, avoid excess nitrogen, and ensure proper plant spacing.",
    },
    {
        "name": "Powdery Mildew",
        "severity": "Mild to Moderate",
        "symptoms": "Powdery white-to-gray fungal colonies forming patches along young leaves and stems.",
        "treatment": "Spray wettable sulfur (2 g/L) or potassium bicarbonate solution during cool morning hours.",
        "prevention": "Prune dense canopy growth to boost airflow and avoid late-evening overhead watering.",
    },
    {
        "name": "Early Leaf Blight",
        "severity": "High",
        "symptoms": "Concentric brown target-shaped lesions with yellow chlorotic halos on older foliage.",
        "treatment": "Remove heavily affected lower leaves; spray copper oxychloride (2.5 g/L) or Mancozeb.",
        "prevention": "Practice 2–3 year crop rotation, mulch soil to stop splash dispersal, and sanitize tools.",
    },
    {
        "name": "Bacterial Leaf Spot",
        "severity": "Moderate",
        "symptoms": "Water-soaked dark lesions bounded by leaf veins that turn necrotic as they dry.",
        "treatment": "Apply copper hydroxide + biological Bacillus subtilis spray; avoid field work while wet.",
        "prevention": "Use certified disease-free seed and switch from overhead sprinklers to drip irrigation.",
    },
]

APMC_HUBS = [
    {"name": "APMC Hyderabad (Bowenpally)", "factor": 0.96, "dist_base": 45},
    {"name": "APMC Pune (Gultekdi)", "factor": 1.04, "dist_base": 180},
    {"name": "APMC Nashik (Lasalgaon)", "factor": 0.93, "dist_base": 240},
    {"name": "APMC Nagpur (Kalamna)", "factor": 0.98, "dist_base": 160},
    {"name": "APMC Bengaluru (Yeshwanthpur)", "factor": 1.07, "dist_base": 290},
    {"name": "APMC Mumbai (Vashi)", "factor": 1.11, "dist_base": 320},
    {"name": "APMC Indore", "factor": 0.95, "dist_base": 210},
    {"name": "APMC Guntur", "factor": 1.02, "dist_base": 140},
]


@router.post("/detect-disease", response_model=DiseaseResponse)
async def detect_disease(file: UploadFile = File(...)):
    content_type = (file.content_type or "").lower()
    filename = (file.filename or "").lower()
    valid_ext = filename.endswith((".jpg", ".jpeg", ".png", ".webp"))

    if not (content_type.startswith("image/") or valid_ext):
        raise HTTPException(status_code=400, detail="Invalid file type. Please upload a JPG, PNG, or WEBP image.")

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded image file is empty.")
    if len(raw_bytes) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Image exceeds 10MB limit.")

    # Deterministic diagnostic signature from filename keywords + image digest
    if any(k in filename for k in ["healthy", "fresh", "green"]):
        selected = DISEASES[0]
    elif "rust" in filename:
        selected = DISEASES[1]
    elif "mildew" in filename:
        selected = DISEASES[2]
    elif "blight" in filename:
        selected = DISEASES[3]
    elif "spot" in filename or "bacterial" in filename:
        selected = DISEASES[4]
    else:
        digest = int(hashlib.sha256(raw_bytes[:65536]).hexdigest()[:8], 16)
        selected = DISEASES[digest % len(DISEASES)]

    digest_conf = int(hashlib.md5(raw_bytes[:16384]).hexdigest()[:4], 16)
    confidence = round(0.86 + (digest_conf % 12) * 0.01, 2)

    return DiseaseResponse(
        disease=selected["name"],
        confidence=confidence,
        severity=selected["severity"],
        symptoms=selected["symptoms"],
        recommended_treatment=selected["treatment"],
        preventive_measures=selected["prevention"],
        data_classification=DataClassification.SYNTHETIC_DEMO_DATA,
        provenance_status="heuristic_simulation",
        detection_method="filename_keyword_and_byte_hash_heuristic",
        is_synthetic=True,
        is_verified_vision_model=False,
        source_name="AgroPulse Heuristic Foliage Simulator (No Computer-Vision Model)",
        disclaimer=(
            "Heuristic / Simulated Screening Only — No trained plant-pathology computer-vision model is active. "
            "Outputs are illustrative and must not replace field scouting or laboratory diagnosis."
        ),
    )


@router.get("/market-arbitrage", response_model=ArbitrageResponse)
async def get_arbitrage(crop: str = Query(..., description="Crop name for arbitrage")):
    crop_norm = crop.strip().title() or "Wheat"
    base_price = get_crop_baseline(crop_norm)

    seed = sum(ord(c) for c in crop_norm)
    rng = random.Random(seed)

    # Price each hub realistically around the crop's true INR/quintal benchmark
    priced_hubs = []
    for hub in APMC_HUBS:
        jitter = rng.uniform(0.95, 1.06)
        price = round(base_price * hub["factor"] * jitter, 2)
        priced_hubs.append({**hub, "price": price})

    priced_hubs.sort(key=lambda h: h["price"])

    opportunities: List[ArbitrageOpportunity] = []
    # Pair lowest-price source markets with highest-price destination markets
    pairs = [
        (priced_hubs[0], priced_hubs[-1]),
        (priced_hubs[1], priced_hubs[-1]),
        (priced_hubs[0], priced_hubs[-2]),
    ]
    for buy_hub, sell_hub in pairs:
        gross_margin = round(sell_hub["price"] - buy_hub["price"], 2)
        dist_km = abs(sell_hub["dist_base"] - buy_hub["dist_base"]) + 65
        transport_cost = round(dist_km * 0.85, 2)  # ~₹0.85 per quintal-km truck freight
        net_profit = round(gross_margin - transport_cost, 2)
        roi_percent = round((net_profit / max(buy_hub["price"], 1.0)) * 100, 1)
        opportunities.append(
            ArbitrageOpportunity(
                buy_market=buy_hub["name"],
                buy_price=buy_hub["price"],
                sell_market=sell_hub["name"],
                sell_price=sell_hub["price"],
                gross_margin=gross_margin,
                estimated_transport=transport_cost,
                net_profit=net_profit,
                roi_percent=roi_percent,
                distance_km=dist_km,
            )
        )

    best = max(opportunities, key=lambda o: o.net_profit)
    return ArbitrageResponse(
        crop=crop_norm,
        buy_market=best.buy_market,
        buy_price=best.buy_price,
        sell_market=best.sell_market,
        sell_price=best.sell_price,
        profit_margin=best.gross_margin,
        estimated_transport=best.estimated_transport,
        net_profit=best.net_profit,
        roi_percent=best.roi_percent,
        distance_km=best.distance_km,
        opportunities=opportunities,
        data_classification=DataClassification.SYNTHETIC_DEMO_DATA,
        source_name="AgroPulse Static APMC Hub Simulator",
        as_of_date=None,
        is_synthetic=True,
        disclaimer=SYNTHETIC_ARBITRAGE_DISCLAIMER,
    )
