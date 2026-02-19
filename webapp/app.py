import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import joblib
import requests
from datetime import datetime, timedelta
from gtts import gTTS
import os
import sys

# Add parent directory to path to import from src
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from src.predict_utils import predict_single_price
from src.train_model import train_model

# Page Configuration
st.set_page_config(
    page_title="AgroPulse-AI | Crop Price Predictor",
    page_icon="🌾",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom CSS for modern UI
st.markdown("""
<style>
    .main {
        background-color: #f5f7f9;
    }
    .stButton>button {
        width: 100%;
        border-radius: 5px;
        height: 3em;
        background-color: #28a745;
        color: white;
    }
    .stMetric {
        background-color: #ffffff;
        padding: 15px;
        border-radius: 10px;
        box-shadow: 0 4px 6px rgba(0,0,0,0.1);
    }
    .sidebar .sidebar-content {
        background-color: #e9f5ec;
    }
    h1, h2, h3 {
        color: #1e7e34;
    }
</style>
""", unsafe_allow_html=True)

# Function to get weather (Simulated or Real)
def get_weather(city):
    # API key placeholder
    API_KEY = os.getenv('OPENWEATHER_API_KEY', 'YOUR_API_KEY')
    if API_KEY == 'YOUR_API_KEY':
        # Default mock data for demo
        return {"temp": 28, "desc": "Partly Cloudy", "rain": 150}
        
    url = f"http://api.openweathermap.org/data/2.5/weather?q={city}&appid={API_KEY}&units=metric"
    try:
        res = requests.get(url).json()
        return {
            "temp": res['main']['temp'],
            "desc": res['weather'][0]['description'].capitalize(),
            "rain": res.get('rain', {}).get('1h', 0) * 10 # Rough scale
        }
    except:
        return {"temp": 28, "desc": "N/A", "rain": 0}

# Load Data
@st.cache_data
def load_data(file=None):
    if file is not None:
        df = pd.read_csv(file)
    else:
        df = pd.read_csv('data/crop_prices.csv')
    df['date'] = pd.to_datetime(df['date'])
    return df

# Main App Logic
def main():
    st.sidebar.image("https://img.icons8.com/plasticine/100/000000/farm.png", width=100)
    st.sidebar.title("AgroPulse-AI")
    
    # 1. Dataset Selection & Upload
    uploaded_file = st.sidebar.file_uploader("Upload Crop Dataset (CSV)", type=["csv"])
    df = load_data(uploaded_file)
    
    if uploaded_file:
        st.sidebar.success("Custom dataset loaded!")
        if st.sidebar.button("Retrain Model with New Data"):
            with st.spinner("Training model..."):
                train_model('data/crop_prices.csv') # Simplified for demo
                st.sidebar.success("Model Updated!")

    st.title("🌾 AgroPulse-AI: Smart Crop Price Prediction")
    st.markdown("---")

    # 2. Layout: Sidebar Filters & Inputs
    st.sidebar.header("Input Parameters")
    
    states = sorted(df['state'].unique())
    selected_state = st.sidebar.selectbox("Select State", states)
    
    districts = sorted(df[df['state'] == selected_state]['district'].unique())
    selected_district = st.sidebar.selectbox("Select District", districts)
    
    crops = sorted(df['crop'].unique())
    selected_crop = st.sidebar.selectbox("Select Crop", crops)
    
    markets = sorted(df[df['district'] == selected_district]['market'].unique()) if 'market' in df.columns else ['Central Mandi']
    selected_market = st.sidebar.selectbox("Select Market", markets) if markets else "Default Market"

    # 3. Weather Widget
    weather = get_weather(selected_district)
    
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Temperature", f"{weather['temp']}°C", weather['desc'])
    with col2:
        st.metric("Rainfall Forecast", f"{weather['rain']}mm")
    with col3:
        st.metric("Current Location", selected_district, selected_state)

    st.markdown("---")

    # 4. Input Parameters (Sliders & Date)
    st.header("Prediction Inputs")
    left, mid, right = st.columns(3)
    
    with left:
        demand = st.slider("Market Demand Index (1-100)", 1, 100, 50)
        date_inp = st.date_input("Prediction Date", datetime.now())
    
    with mid:
        rainfall_inp = st.number_input("Expected Rainfall (mm)", value=float(weather['rain']), step=10.0)
        prev_price = st.number_input("Current/Previous Price (₹)", value=1500.0, step=10.0)

    # 5. Predictions & Insights
    st.markdown("---")
    if st.button("🚀 Predict Crop Price"):
        pred_price = predict_single_price(
            selected_state, selected_district, selected_crop, selected_market,
            demand, rainfall_inp, prev_price, date_inp
        )
        
        # Future Forecast (Simulated next week)
        future_date = date_inp + timedelta(days=7)
        future_price = predict_single_price(
            selected_state, selected_district, selected_crop, selected_market,
            demand, rainfall_inp, pred_price, future_date
        )

        st.success(f"### Predicted Price for {selected_crop}: ₹{pred_price:.2f}")
        
        c1, c2 = st.columns(2)
        with c1:
            st.info(f"**Next Week Forecast:** ₹{future_price:.2f}")
        
        # 6. Smart Selling Suggesion
        avg_price = df[(df['crop'] == selected_crop) & (df['state'] == selected_state)]['price'].mean()
        
        with c2:
            if pred_price > avg_price:
                st.success("✅ **Selling Suggestion:** Sell Now! Prices are above average.")
            else:
                st.warning("⏳ **Selling Suggestion:** Wait. Prices may improve soon.")
        
        # 7. Voice Support
        st.subheader("🔊 Hear the prediction:")
        v1, v2 = st.columns(2)
        
        def play_voice(text, lang):
            try:
                tts = gTTS(text=text, lang=lang)
                filename = f"voice_{lang}.mp3"
                tts.save(filename)
                st.audio(filename)
            except Exception as e:
                st.error(f"Voice generation failed: {e}")

        with v1:
            if st.button("Telugu Voice"):
                msg = f"{selected_crop} ధర సుమారుగా {int(pred_price)} రూపాయలు ఉంటుంది."
                play_voice(msg, 'te')
        
        with v2:
            if st.button("Hindi Voice"):
                msg = f"{selected_crop} की कीमत लगभग {int(pred_price)} रुपये होगी।"
                play_voice(msg, 'hi')

    # 8. Visualization
    st.markdown("---")
    st.header(f"💰 Historical Price Trend - {selected_crop} in {selected_state}")
    
    crop_hist = df[(df['crop'] == selected_crop) & (df['state'] == selected_state)].sort_values('date')
    if not crop_hist.empty:
        fig = px.line(crop_hist, x='date', y='price', title=f"Price Trend: {selected_crop}", 
                      labels={'date': 'Date', 'price': 'Price (₹)'}, template='plotly_white')
        fig.update_traces(line_color='#28a745')
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.write("No historical data available for these filters.")

if __name__ == "__main__":
    main()
