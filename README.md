# AgroPulse-AI 🌱
### *Smart Farming & Market Intelligence Platform*

**AgroPulse-AI** is an AI-powered agricultural intelligence web application combining a **FastAPI + Scikit-Learn** backend with a **React + TypeScript + Vite** dashboard. It provides calibrated INR crop price predictions, live Open-Meteo weather intelligence, cross-mandi arbitrage analytics, geospatial mapping, leaf disease screening, an interactive AI agronomy advisor, and self-service CSV model retraining.

---

## 🚀 Key Features
- **📈 Market Benchmark & Trends**: Real-time INR/quintal market benchmarks, 12-month seasonal area/bar visualizations, volatility index, and demand scoring.
- **🤖 ML Price Architect & Profit Simulator**: Scaled RandomForest v2.0 regressor (`R² = 0.96`) predicting crop prices with confidence bands, feature importance weights, and net farm profit simulation.
- **☁️ Climate Intelligence**: Live Open-Meteo weather telemetry (with automatic regional fallback) paired with tactical irrigation and market timing advice.
- **🗺️ Geospatial Intelligence**: Interactive Leaflet location picker and multi-layer GeoSpatial Intelligence Center (rainfall heatmap, crop suitability zones, APMC proximity markers, NDVI overlay, and polygon area measurement).
- **⚖️ Market Arbitrage Finder**: Cross-APMC price spread calculator factoring in distance and estimated freight costs.
- **🔬 AI Crop Health Scanner**: Leaf image upload with pathology classification, severity scoring, and treatment/prevention guidance.
- **💬 AI Strategy Tutor**: Context-aware agronomy assistant available both as an embedded workspace and a floating helper.
- **🧪 Data Lab (CSV Retraining)**: Upload custom CSV datasets (or download the built-in template) to retrain and version the ML model live.

---

## 🛠 Tech Stack
- **Frontend**: React 19, TypeScript, Vite, Tailwind CSS 4, Framer Motion, Recharts, React-Leaflet, Lucide React
- **Backend**: Python, FastAPI, Uvicorn, Scikit-Learn, Pandas, NumPy, Joblib, HTTPX, Loguru

---

## 📂 Project Structure

```text
AgroPulse-AI/
├── backend/
│   ├── models/             # Serialized RandomForest v2 artifacts (.joblib)
│   ├── schemas/            # Pydantic v2 request/response models
│   ├── services/           # ML, Weather, Arbitrage, Disease & LLM services
│   ├── main.py             # FastAPI application entrypoint
│   ├── requirements.txt    # Backend Python dependencies
│   └── .env.example        # Environment variable template
├── frontend/
│   ├── public/             # Static assets & favicon
│   ├── src/
│   │   ├── api/            # Typed Axios API client
│   │   ├── components/     # Charts, Maps, Scanner, Arbitrage, Tutor, etc.
│   │   ├── data/           # Curated crops & agricultural locations datasets
│   │   ├── pages/          # LandingPage & Dashboard
│   │   ├── services/       # Demo simulation data
│   │   └── utils/          # Currency & number formatters
│   ├── index.html
│   ├── package.json
│   └── vite.config.ts
└── README.md
```

---

## ⚙️ Running Locally

### 1. Backend (FastAPI)
```bash
cd backend
.\venv\Scripts\activate
pip install -r requirements.txt
python main.py
```
Backend API & Swagger docs run at `http://localhost:8000` (`http://localhost:8000/docs`).

### 2. Frontend (React + Vite)
```bash
cd frontend
npm install
npm run dev
```
Web app runs at `http://localhost:5173`.

---

## 📡 Core API Endpoints
| Endpoint | Method | Description |
| :--- | :--- | :--- |
| `/health` | GET | Service & ML model readiness check |
| `/model-info` | GET | Active model version, MAE, RMSE, R², and sample count |
| `/predict` | POST | Crop price prediction in INR/quintal |
| `/weather` | GET | Live weather telemetry for a location |
| `/market-price` | GET | Calibrated market benchmark & 12-month price curve |
| `/advice` | GET | Weather + market agronomic advisory |
| `/chat` | POST | Interactive AI agronomy advisor |
| `/api/ai/market-arbitrage` | GET | Cross-mandi arbitrage opportunities |
| `/api/ai/detect-disease` | POST | Leaf image disease screening |
| `/upload` | POST | Retrain RandomForest model from CSV |
| `/sample-csv` | GET | Download sample training CSV template |
