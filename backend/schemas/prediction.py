from pydantic import BaseModel

class PredictionInput(BaseModel):
    crop_name: str
    demand: float
    rainfall: float
    temperature: float
    region_id: int = 0

class PredictionOutput(BaseModel):
    predicted_price: float
    trend: str
    confidence: float
