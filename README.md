# AgroPulse_AI 🌱
### *Smart Farming for a Sustainable Future.*

> "Farmer is the backbone of our world."  
> "Empowering farmers with technology."  
> "Smart farming for a sustainable future."

---

## 🌟 Project Vision
**AgroPulse_AI** is a comprehensive AI-powered agriculture intelligence platform designed to bridge the gap between traditional farming and data-driven decision making. By leveraging Machine Learning and real-time data analytics, we empower farmers with precise crop price predictions, actionable weather insights, and localized market trends, ensuring higher profitability and food security.

---

## 🚀 Key Features
- **🤖 AI Crop Price Prediction**: Utilizes a Random Forest model to forecast future crop prices with high precision.
- **☁️ Real-time Weather Integration**: Live weather monitoring and specific farming advice based on environmental conditions.
- **📊 Market Trend & Volatility Analysis**: Interactive dashboards showing price fluctuations and demand indices.
- **📍 Region-based Insights**: Granular data filtering by Country, State, and District levels.
- **📉 Interactive Visualizations**: Dynamic charts using Recharts for historical and predicted data.
- **💬 AI Tutor Assistant**: A built-in AI companion to answer farming queries and guide users.
- **🔄 Model Retraining**: Ability to upload custom CSV datasets to retrain the underlying ML model for specific local markets.

---

## 🧠 Machine Learning Details
The platform uses a **Random Forest Regressor** to analyze multiple factors affecting crop prices:
- **Rainfall**: Critical for irrigation planning and yield impact.
- **Temperature**: Real-time thermal data impacting crop growth.
- **Demand Index**: Market-side pressure affecting valuation.
- **Region ID**: Categorical data for localized variations.
- **Price History**: Temporal patterns for seasonal forecasting.

**Self-Service ML**: Users can update the intelligence of the platform by uploading updated regional datasets via the /upload endpoint, triggering an automated retraining pipeline.

---

## 🛠 Tech Stack
### **Frontend**
- **Framework**: React 19 + Vite
- **Styling**: Tailwind CSS 4
- **Animations**: Framer Motion
- **Icons**: Lucide React
- **Charts**: Recharts

### **Backend**
- **Language**: Python 3.10+
- **Framework**: FastAPI
- **Server**: Uvicorn
- **ML Libraries**: Scikit-Learn, Pandas, NumPy, Joblib

---

## 🏗 System Architecture Overview

```mermaid
graph TD
    A[User / Frontend] -->|API Requests| B[FastAPI Backend]
    B -->|Predict| C[ML Model - Random Forest]
    B -->|Fetch Weather| D[Weather Service]
    B -->|Retrain| C
    C -->|Price Logic| B
    D -->|Advice Logic| B
    B -->|JSON Response| A
```

---

## 📂 Project Folder Structure

```text
AgroPulse-AI/
├── backend/                # FastAPI Application
│   ├── models/             # Serialized ML Models (.joblib)
│   ├── schemas/            # Pydantic Data Models
│   ├── services/           # ML and Weather Logic
│   ├── src/                # Utility & Training Scripts
│   └── main.py             # API Entry Point
├── frontend/               # React + Vite Application
│   ├── src/
│   │   ├── api/            # API Integration
│   │   ├── components/     # UI Components (Tutor, Charts, etc.)
│   │   ├── pages/          # Dashboard & Landing
│   │   └── App.tsx         # Main Component
└── README.md
```

---

## ⚙️ Installation & Setup

### **1. Clone the Repository**

```bash
git clone https://github.com/your-repo/AgroPulse-AI.git
cd AgroPulse-AI
```

### **2. Backend Setup**

```bash
cd backend
python -m venv venv
# Windows:
.\venv\Scripts\activate
# Linux/Mac:
source venv/bin/activate

pip install -r requirements.txt
```

#### **Data Generation & Training (Optional)**
If you need to generate sample data or retrain the model:
```bash
# From within the backend/ folder
python src/generate_data.py
python src/train_model.py
```

#### **Run the Backend**
```bash
python main.py
```
*The API will be available at http://localhost:8000*

### **3. Frontend Setup**

```bash
cd ../frontend
npm install
npm run dev
```
*The Web App will be available at http://localhost:5173*

---

## 📡 API Endpoints Overview
| Endpoint | Method | Description |
| :--- | :--- | :--- |
| /predict | POST | Get price prediction using ML features. |
| /weather | GET | Fetch real-time weather and advice. |
| /market-data | GET | Retrieve market metrics and historical trends. |
| /upload | POST | Upload CSV to retrain the ML model. |
| /advice | GET | Get AI-generated farming tips. |

---

## ☁️ Weather Integration
Our WeatherPanel component communicates with the backend weather_service.py to fetch live atmospheric data. Beyond just numbers, the platform provides **Contextual Advice**—for example, suggesting specific irrigation adjustments when high temperatures are detected.

---

## 📈 Charts & Visualization
We use Recharts to provide:
- **Price Volatility Charts**: Visualizing the risk factor in markets.
- **Historical Analysis**: Comparing seasonal trends over time.
- **Demand Indexing**: Showing the correlation between demand and price.

---

## 🔄 Model Retraining Feature
The DataUpload component allows advanced users or administrators to provide fresh datasets. This ensures that the Random Forest model never becomes obsolete and adapts to new economic or climatic shifts in specific regions.

---

## 🔮 Future Enhancements
- 🎙 **Voice Support**: Natural language processing for voice commands.
- 📱 **Mobile App**: Cross-platform Flutter or React Native application.
- 📩 **SMS Alerts**: Integration with Twilio for instant alerts on price drops.
- 🌱 **Crop Recommendations**: Personalized advice on *what* to plant based on predicted ROI.

---

## 🚜 Use Cases
- **Farmers**: Plan harvesting times to coincide with peak market prices.
- **Cooperatives**: Aggregating regional data for better logistics.
- **Policy Makers**: Monitoring price volatility across different districts.

---

## 🏆 Advantages for Farmers
1. **Reduced Risk**: Avoid selling at low prices due to lack of information.
2. **Optimized Input**: Save on water and fertilizers through weather-aware advice.
3. **Data Literacy**: Easy-to-understand visualizations for complex market data.

---

## 🏁 Conclusion & Impact
AgroPulse_AI aims to transform the agricultural landscape by turning raw data into strategic assets. By putting the power of AI into the hands of those who feed the world, we contribute to a more resilient and sustainable global food system.

**"The farmer is the only man in our economy who buys everything at retail, sells everything at wholesale, and pays the freight both ways. We give them back the control."**

---
© 2026 AgroPulse_AI Team. Built with ❤️ for the farming community.
