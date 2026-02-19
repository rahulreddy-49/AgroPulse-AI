import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import joblib
import requests
import random
from datetime import datetime, timedelta
from gtts import gTTS
import os
import sys

# Add parent directory to path to import from src
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(BASE_DIR)
from src.predict_utils import predict_single_price
from src.train_model import train_model

# Page Configuration
st.set_page_config(
    page_title="AgroPulse-AI | Smart Farming Dashboard",
    page_icon="🌾",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Custom CSS for modern n8n-style UI and Welcome Screen
st.markdown("""
<style>
    /* n8n-inspired styling */
    :root {
        --primary-blue: #3B82F6;
        --secondary-green: #10B981;
        --accent-orange: #F59E0B;
        --bg-light: #F8FAFC;
        --grid-line: #E5E7EB;
        --text-main: #1E293B;
    }

    .main {
        background-color: var(--bg-light);
        color: var(--text-main);
    }
    
    .stMetric {
        background-color: #ffffff;
        padding: 20px;
        border-radius: 12px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.1);
        border: 1px solid var(--grid-line);
    }
    
    .stButton>button {
        width: 100%;
        border-radius: 8px;
        height: 3.5em;
        background-color: var(--primary-blue);
        color: white;
        font-weight: 600;
        border: none;
        transition: all 0.2s ease;
    }
    
    .stButton>button:hover {
        background-color: #2563EB;
        box-shadow: 0 4px 12px rgba(59, 130, 246, 0.2);
    }
    
    h1, h2, h3 {
        color: #0F172A;
        font-weight: 700;
    }

    /* Welcome Screen styles */
    .welcome-bg {
        background: linear-gradient(rgba(0, 0, 0, 0.4), rgba(0, 0, 0, 0.4)), 
                    url('https://images.unsplash.com/photo-1500382017468-9049fed747ef?ixlib=rb-1.2.1&auto=format&fit=crop&w=1950&q=80');
        background-size: cover;
        background-position: center;
        height: 100vh;
        width: 100%;
        position: fixed;
        top: 0;
        left: 0;
        z-index: 1000;
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        text-align: center;
    }
    
    .welcome-card {
        background: rgba(255, 255, 255, 0.1);
        backdrop-filter: blur(12px);
        padding: 3rem;
        border-radius: 24px;
        border: 1px solid rgba(255, 255, 255, 0.2);
        max-width: 800px;
        color: white;
    }

</style>
""", unsafe_allow_html=True)

# --- LOCATION DATA ---
COUNTRIES = {
    "India": ["Andhra Pradesh", "Telangana", "Maharashtra", "Punjab", "Haryana", "Karnataka", "Tamil Nadu", "Gujarat", "Uttar Pradesh", "Bihar"],
    "United States": ["California", "Texas", "Florida", "Illinois", "Nebraska", "Kansas", "Iowa", "Ohio"],
    "Brazil": ["Mato Grosso", "Paraná", "Rio Grande do Sul", "Goiás"],
    "France": ["Auvergne-Rhône-Alpes", "Bretagne", "Grand Est", "Nouvelle-Aquitaine"],
    "China": ["Henan", "Shandong", "Sichuan", "Hebei"],
    "Spanish": ["Andalucía", "Castilla-La Mancha", "Aragón"],
    "Arabic (Egypt)": ["Cairo", "Alexandria", "Giza", "Dakahliya"]
}

DISTRICTS = {
    "Andhra Pradesh": ["Guntur", "Krishna", "Kurnool", "Visakhapatnam", "Nellore"],
    "Telangana": ["Hyderabad", "Warangal", "Nizamabad", "Khammam", "Karimnagar"],
    "Maharashtra": ["Pune", "Nashik", "Nagpur", "Ahmednagar", "Solapur"],
    "California": ["Fresno", "Kern", "Tulare", "Monterey", "Merced"],
    # ... more added dynamically
}

# --- UTILITIES ---
@st.cache_data(ttl=3600)
def get_user_location():
    """Detect user country via IP Geolocation"""
    try:
        res = requests.get('https://ipapi.co/json', timeout=3).json()
        return res.get('country_name', 'India')
    except:
        return 'India'

# --- WEATHER & MARKET UTILITIES ---
@st.cache_data(ttl=600)  # Refresh every 10 minutes
def get_weather(location):
    API_KEY = os.getenv('OPENWEATHER_API_KEY', 'YOUR_API_KEY')
    if API_KEY == 'YOUR_API_KEY' or not location:
        # Realistic Mock for Demonstration with location-aware randomness
        np.random.seed(sum(ord(c) for c in location) if location else 42)
        return {
            "temp": round(25 + np.random.uniform(0, 10), 1),
            "desc": "Partly Cloudy", 
            "rain": round(np.random.uniform(0, 15), 1), 
            "humidity": np.random.randint(40, 70), 
            "wind": round(np.random.uniform(5, 20), 1), 
            "condition": "Cloudy", 
            "icon": "⛅",
            "location_used": location or "Default"
        }
    
    url = f"https://api.openweathermap.org/data/2.5/weather?q={location},IN&appid={API_KEY}&units=metric"
    try:
        res = requests.get(url).json()
        if res.get('cod') != 200:
            return None # Signal failure for fallback
            
        cond = res['weather'][0]['main']
        icon_map = {"Clear": "☀️", "Clouds": "☁️", "Rain": "🌧️", "Drizzle": "🌦️", "Thunderstorm": "⛈️", "Mist": "🌫️"}
        return {
            "temp": res['main']['temp'],
            "desc": res['weather'][0]['description'].capitalize(),
            "rain": res.get('rain', {}).get('1h', 0),
            "humidity": res['main']['humidity'],
            "wind": res['wind']['speed'],
            "condition": cond,
            "icon": icon_map.get(cond, "🌡️"),
            "location_used": res.get('name', location)
        }
    except:
        return None

def get_weather_insight(weather, crop):
    rain, temp, cond = weather['rain'], weather['temp'], weather['condition']
    if rain > 30: return f"🌧️ **Supply Warning:** Heavy rain ({rain}mm) expected. This often restricts market arrivals, causing temporary price hikes for {crop}."
    if temp > 38: return f"🔥 **Heat Alert:** High temperature ({temp}°C) may reduce harvest quality. Expect some price volatility."
    if cond == 'Clear': return f"☀️ **Optimal weather:** Great for harvesting and stable supply. Prices likely to remain steady."
    return f"✨ **Farmer Insight:** Current weather supports consistent growth. Focus on market demand."

# --- INTELLIGENT DEMAND ENGINE ---
def calculate_demand_index(crop_df, weather, crop_name):
    """
    Automates Market Demand Index calculation (1-100).
    """
    score = 55  # Base Demand
    reasons = []

    if crop_df.empty:
        return 50, "Market data unavailable. Assuming moderate demand."

    # 1. Price Trend Impact (Recent Momentum)
    recent_prices = crop_df.sort_values('date', ascending=False).head(5)['price']
    if len(recent_prices) >= 2:
        trend = recent_prices.iloc[0] / recent_prices.iloc[1]
        if trend > 1.05:
            score += 15
            reasons.append("Rising prices indicating strong buyer interest.")
        elif trend < 0.95:
            score -= 15
            reasons.append("Falling prices suggesting weak market pull.")

    # 2. Volatility Impact
    avg_p = crop_df['price'].mean()
    volatility = (crop_df['price'].std() / avg_p) * 100 if avg_p > 0 else 0
    if volatility > 20:
        score = (score + 50) / 2 # Pull towards moderate due to uncertainty
        reasons.append("High volatility causing market caution.")

    # 3. Weather Impact
    if weather['rain'] > 20:
        score += 10
        reasons.append("Supply disruptions expected due to rain.")
    elif weather['temp'] > 38:
        score += 5
        reasons.append("Heatwave may affect local supply quality.")

    # 4. Supply Proxy (Data Density)
    recent_count = len(crop_df[crop_df['date'] > (datetime.now() - timedelta(days=30))])
    if recent_count < 3:
        score += 10
        reasons.append("Low local supply detected in recent records.")
    elif recent_count > 15:
        score -= 10
        reasons.append("High market arrivals suggesting surplus supply.")

    # Final Normalization
    score = max(1, min(100, score))
    
    # Generate Brief Explanation
    if score > 70:
        status = "High Demand 🔥"
        color = "green"
    elif score < 40:
        status = "Low Demand 📉"
        color = "red"
    else:
        status = "Moderate Demand ⚖️"
        color = "yellow"
        
    explanation = f"{status}: " + (" ".join(reasons) if reasons else "Market demand is currently stable.")
    return score, explanation, color

# --- STRATEGIC ADVICE ENGINE ---
def get_strategic_advice(pred_price, avg_price, volatility, crop_name):
    """
    Generates intelligent selling recommendations for farmers.
    """
    advice = []
    
    # 1. Price Momentum Logic
    if pred_price > avg_price * 1.05:
        advice.append("✅ **Good Time to Sell:** Current predicted price is significantly above the local average. Selling now could maximize your profit.")
    elif pred_price < avg_price * 0.95:
        advice.append("⏳ **Hold Suggestion:** Prices are currently lower than the historical average. If possible, wait for a market recovery.")
    else:
        advice.append("⚖️ **Stable Market:** Prices are currently near the average. Decisions should be based on your immediate cash needs.")

    # 2. Volatility Logic
    if volatility > 15:
        advice.append("⚠️ **Market Instability:** High price fluctuations detected in your region. Check rates daily as they may change rapidly.")
    else:
        advice.append("🛡️ **Stable Pricing:** Market volatility is low. Prices are expected to remain consistent in the short term.")

    # 3. Crop-Specific Storage Insight
    perishables = ['Tomato', 'Onion', 'Potato', 'Vegetables', 'Fruit']
    is_perishable = any(p.lower() in crop_name.lower() for p in perishables)
    
    if is_perishable:
        advice.append("📦 **Storage Alert:** This is a perishable crop. Avoid long storage without cold-chain facilities to prevent rotting.")
    else:
        advice.append("🌾 **Storage Advantage:** This crop can be stored for longer periods. Consider warehousing if you are waiting for better seasonal pricing.")

    # 4. Supply/Demand Insight
    if pred_price > avg_price:
        advice.append("📈 **Demand Insight:** Strong market pull detected. Buyers are currently active.")
    else:
        advice.append("📉 **Oversupply Risk:** Potential market saturation detected. Prices may remain cool due to high stock availability.")

    return advice

# Load Data
@st.cache_data
def load_data(file=None):
    try:
        if file is not None:
            df = pd.read_csv(file)
        else:
            default_path = os.path.join(BASE_DIR, 'data', 'crop_prices.csv')
            df = pd.read_csv(default_path)
        
        # Standardize column names
        df.columns = [col.lower().strip() for col in df.columns]

        # Expanded Intelligence Mapping
        mapping = {
            'commodity': 'crop', 'crop_name': 'crop', 'item': 'crop', 'product': 'crop', 'crop': 'crop',
            'province': 'state', 'state_name': 'state', 'region': 'state', 'state': 'state',
            'city': 'district', 'district_name': 'district', 'location': 'district', 'dist': 'district',
            'mandi': 'market', 'market_name': 'market', 'center': 'market',
            'modal_price': 'price', 'rate': 'price', 'value': 'price', 'cost': 'price', 'price': 'price',
            'arrival_date': 'date', 'reported_date': 'date', 'date_of_arrival': 'date', 'date': 'date'
        }
        
        detected_mappings = []
        for old_col, new_col in mapping.items():
            if old_col in df.columns and new_col not in df.columns:
                df = df.rename(columns={old_col: new_col})
                detected_mappings.append(f"{old_col} → {new_col}")

        # Core Columns check
        core_cols = ['state', 'district', 'crop', 'market', 'price', 'date']
        missing = [c for c in core_cols if c not in df.columns]
        
        if missing:
            for col in missing:
                if col == 'price': df[col] = 0.0
                elif col == 'date': df[col] = datetime.now().strftime('%Y-%m-%d')
                else: df[col] = 'Unknown'
            st.warning(f"⚠️ Missing columns {missing} were handled with default values.")

        # Cleaning
        df = df.drop_duplicates()
        if 'date' in df.columns:
            df['date'] = pd.to_datetime(df['date'], errors='coerce').fillna(pd.Timestamp.now())
        
        # Store metadata for UI feedback
        st.session_state['mapped_cols'] = detected_mappings
        st.session_state['clean_status'] = True
            
        return df
    except Exception as e:
        st.error(f"❌ Error loading dataset: {e}")
        return pd.DataFrame()

# --- DASHBOARD LOGIC ---
def main():
    st.sidebar.image("https://img.icons8.com/plasticine/100/000000/farm.png", width=100)
    st.sidebar.title("AgroPulse Dashboard")
    
    # 1. DATA LOADING
    uploaded_file = st.sidebar.file_uploader("📂 Upload Crop Prices (CSV)", type=["csv"])
    if uploaded_file:
        df = load_data(uploaded_file)
        if 'last_uploaded' not in st.session_state or st.session_state.last_uploaded != uploaded_file.name:
            with st.spinner("🚀 Auto-Adapting AI to New Data..."):
                temp_path = os.path.join(BASE_DIR, 'data', 'auto_train.csv')
                df.to_csv(temp_path, index=False)
                train_model(temp_path)
                st.session_state.last_uploaded = uploaded_file.name
    else:
        df = load_data(None)

    if df.empty:
        st.error("❌ Dataset empty or unavailable.")
        st.stop()

    # 2. FILTERS
    st.sidebar.header("📍 Geography & Crop")
    
    # Dynamically populate lists based on Country (from session state or selector)
    selected_country = st.session_state.get('country', 'India')
    available_states = COUNTRIES.get(selected_country, ["Default State"])
    selected_state = st.sidebar.selectbox("🗺️ State", available_states, placeholder="Search state...", help="Type to search for your state")
    
    available_districts = DISTRICTS.get(selected_state, sorted(df[df['state'] == selected_state]['district'].unique()))
    if not available_districts: available_districts = ["Manual Input Required"]
    
    selected_district = st.sidebar.selectbox("🏙️ District/City", available_districts, placeholder="Search district...")
    
    if selected_district == "Manual Input Required":
        selected_district = st.sidebar.text_input("📝 Enter Village/Area Name", "My Village")

    crops = sorted(df['crop'].unique())
    selected_crop = st.sidebar.selectbox("🌾 Crop", crops, placeholder="Search crop...")
    
    markets = sorted(df[df['district'] == selected_district]['market'].unique()) if 'market' in df.columns else ['Central Mandi']
    selected_market = st.sidebar.selectbox("🏬 Market", markets) if markets else "Default Market"

    # Refresh Button
    if st.sidebar.button("🔄 Refresh Data"):
        st.cache_data.clear()
        st.rerun()

    # 3. HEADER
    with st.spinner("Fetching latest market insights..."):
        st.title("🚜 Smart Farmer AI Assistant")
        st.markdown(f"**Market Report for {selected_crop} in {selected_district}, {selected_state} ({selected_country})**")
        st.markdown("---")

    # 4. WEATHER OVERVIEW
    # Try District, then State as fallback
    weather = get_weather(selected_district)
    using_fallback = False
    
    if not weather:
        weather = get_weather(selected_state)
        using_fallback = True
        
    # If state also fails, use default mock data by passing None
    if not weather:
        weather = get_weather(None)
        using_fallback = True

    st.subheader(f"🌤️ Live Weather: {selected_district}")
    if using_fallback:
        st.caption(f"ℹ️ District data unavailable. Showing weather for: **{weather['location_used']}**")
    else:
        st.caption(f"📍 Location used: **{weather['location_used']}**")

    w1, w2, w3, w4, w5 = st.columns(5)
    w1.metric("Condition", f"{weather['icon']} {weather['condition']}")
    w2.metric("Temp", f"{weather['temp']}°C")
    w3.metric("Humidity", f"{weather['humidity']}%")
    w4.metric("Wind Speed", f"{weather['wind']} km/h")
    w5.metric("Rainfall Est.", f"{weather['rain']}mm")
    
    insight = get_weather_insight(weather, selected_crop)
    st.info(f"💡 {insight}")
    st.markdown("---")

    # 5. MARKET INTELLIGENCE (HISTORICAL)
    st.subheader("📊 Market Intelligence & Volatility")
    
    # Dynamic Filtering with Fallback
    # Try District + State + Crop
    crop_df = df[(df['crop'] == selected_crop) & 
                 (df['state'] == selected_state) & 
                 (df['district'] == selected_district)]
    
    level = "District"
    
    if crop_df.empty:
        # Fallback to State + Crop
        crop_df = df[(df['crop'] == selected_crop) & (df['state'] == selected_state)]
        level = "State"
        if not crop_df.empty:
            st.warning(f"⚠️ No specific data for {selected_district}. Showing averages for **{selected_state}**.")
        else:
            st.error(f"❌ No data available for {selected_crop} in {selected_state}.")
            st.stop()

    avg_p = crop_df['price'].mean()
    max_p = crop_df['price'].max()
    min_p = crop_df['price'].min()
    # Volatility Index (Coefficient of Variation)
    volatility = (crop_df['price'].std() / avg_p) * 100 if len(crop_df) > 1 and avg_p > 0 else 0
    
    m1, m2, m3, m4 = st.columns(4)
    m1.metric(f"Avg Price ({level})", f"₹{avg_p:.2f}")
    m2.metric("Highest Price", f"₹{max_p:.2f}", delta=f"+₹{max_p-avg_p:.0f}")
    m3.metric("Lowest Price", f"₹{min_p:.2f}", delta=f"-₹{avg_p-min_p:.0f}", delta_color="inverse")
    m4.metric("Volatility Index", f"{volatility:.1f}%")

    # 6. AI FORECAST
    st.subheader("🤖 AI Price Forecast & Automated Demand")
    
    # --- AUTOMATIC DEMAND CALCULATION ---
    demand_idx, demand_msg, demand_color = calculate_demand_index(crop_df, weather, selected_crop)
    
    col_d1, col_d2 = st.columns([1, 2])
    with col_d1:
        st.metric("Market Demand Score", f"{demand_idx}", f"{demand_msg.split(':')[0]}")
    with col_d2:
        if demand_color == "green":
            st.success(demand_msg)
        elif demand_color == "red":
            st.error(demand_msg)
        else:
            st.warning(demand_msg)

    # Current Prediction (using automatic demand_idx)
    # Get the previous price for trend comparison
    if not crop_df.empty:
        # Use latest historical price
        previous_price = crop_df.sort_values('date', ascending=False).iloc[0]['price']
    else:
        previous_price = avg_p

    pred_today = predict_single_price(selected_state, selected_district, selected_crop, selected_market, 
                                     demand_idx, weather['rain'], previous_price, datetime.now())
    
    # Next Week Forecast
    pred_next = predict_single_price(selected_state, selected_district, selected_crop, selected_market, 
                                    demand_idx, weather['rain'], pred_today, datetime.now() + timedelta(days=7))
    
    # Trend Logic based on user instructions
    if pred_today > previous_price:
        trend_dir = "Rising 📈"
        trend_color = "normal"
    elif pred_today < previous_price:
        trend_dir = "Falling 📉"
        trend_color = "inverse"
    else:
        trend_dir = "Stable ⚖️"
        trend_color = "off"
    
    f1, f2, f3 = st.columns(3)
    f1.metric("Current Predicted Rate", f"₹{pred_today:.2f}", delta=f"₹{pred_today-previous_price:.2f}", delta_color=trend_color)
    f2.metric("Next Week Forecast", f"₹{pred_next:.2f}", delta=f"{((pred_next/pred_today)-1)*100:.1f}%")
    f3.metric("Trend Status", trend_dir)

    # 7. STRATEGIC RECOMMENDATIONS
    st.subheader("💡 Strategic Recommendations & Alerts")
    
    # Decisions based on AI & Data
    advice_list = get_strategic_advice(pred_today, avg_p, volatility, selected_crop)
    for adv in advice_list:
        st.info(adv)
        
    st.markdown("---")

    # 8. DATA VISUALIZATION
    st.subheader("📊 Market Trends & Visual Analytics")
    v_col1, v_col2, v_col3 = st.columns(3)
    
    with v_col1:
        with st.spinner("Preparing smart recommendations..."):
            # Time Trend for the selected level (District or State)
            fig_time = px.line(crop_df.sort_values('date'), x='date', y='price', 
                              title=f"Price Over Time ({level})",
                              line_shape='spline', markers=True, template='plotly_white')
            fig_time.update_traces(line_color="#3B82F6", line_width=3, marker=dict(size=8, color='#3B82F6'))
            fig_time.update_layout(
                plot_bgcolor='white',
                paper_bgcolor='rgba(0,0,0,0)',
                xaxis=dict(showgrid=True, gridcolor='#E5E7EB'),
                yaxis=dict(showgrid=True, gridcolor='#E5E7EB'),
                margin=dict(l=20, r=20, t=40, b=20),
            )
            st.plotly_chart(fig_time, use_container_width=True)
        
    with v_col2:
        # District Comparison across the state
        state_crop_data = df[(df['crop'] == selected_crop) & (df['state'] == selected_state)]
        dist_data = state_crop_data.groupby('district')['price'].mean().reset_index()
        fig_dist = px.bar(dist_data, x='district', y='price', title=f"Price Variation across {selected_state}",
                         color='price', color_continuous_scale=['#3B82F6', '#10B981'], template='plotly_white')
        fig_dist.update_layout(
            plot_bgcolor='white',
            xaxis=dict(showgrid=False),
            yaxis=dict(showgrid=True, gridcolor='#E5E7EB'),
            margin=dict(l=20, r=20, t=40, b=20),
        )
        st.plotly_chart(fig_dist, use_container_width=True)

    with v_col3:
        # Crop Comparison in District
        crop_comp = df[df['district'] == selected_district].groupby('crop')['price'].mean().reset_index()
        fig_crop = px.bar(crop_comp, y='crop', x='price', title=f"Competing Crops in {selected_district}",
                         orientation='h', color='price', color_continuous_scale=['#F59E0B', '#10B981'], template='plotly_white')
        fig_crop.update_layout(
            plot_bgcolor='white',
            xaxis=dict(showgrid=True, gridcolor='#E5E7EB'),
            yaxis=dict(showgrid=False),
            margin=dict(l=20, r=20, t=40, b=20),
        )
        st.plotly_chart(fig_crop, use_container_width=True)

    # 9. MULTILINGUAL VOICE SUPPORT
    st.markdown("---")
    st.subheader("🔊 Multilingual Prediction Summary")
    v1, v2, v3 = st.columns(3)
    
    def generate_and_play(text, lang):
        try:
            tts = gTTS(text=text, lang=lang)
            filename = f"report_{lang}.mp3"
            tts.save(filename)
            st.audio(filename)
        except Exception as e:
            st.error(f"Voice generation failed: {e}")

    with v1:
        if st.button("🇺🇸 Listen in English"):
            msg = f"The current predicted price for {selected_crop} is {int(pred_today)} rupees. We suggest you to {advice_list[0].split('**')[1].lower()}."
            generate_and_play(msg, 'en')
    with v2:
        if st.button("🇮🇳 Listen in Telugu"):
            msg = f"{selected_crop} ప్రస్తుత అంచనా ధర {int(pred_today)} రూపాయలు. మేము మీకు {selected_crop} అమ్మకానికి అనుకూలంగా ఉన్నట్లు భావిస్తున్నాము."
            generate_and_play(msg, 'te')
    with v3:
        if st.button("🇮🇳 Listen in Hindi"):
            msg = f"{selected_crop} की वर्तमान अनुमानित कीमत {int(pred_today)} रुपये है। आपको बाजार की स्थिति के अनुसार निर्णय लेना चाहिए।"
            generate_and_play(msg, 'hi')

if __name__ == "__main__":
    if 'started' not in st.session_state:
        st.session_state['started'] = False
        st.session_state['language'] = 'English'
        st.session_state['country'] = get_user_location()

    if not st.session_state['started']:
        # --- PREMIUM LANDING PAGE (UI/UX) ---
        # 1. Particles & CSS & JS for Slogan / Voice
        st.markdown("""
        <style>
            .stApp {
                background: linear-gradient(rgba(0, 50, 0, 0.45), rgba(0, 0, 0, 0.55)), 
                            url('https://images.unsplash.com/photo-1500382017468-9049fed747ef?ixlib=rb-1.2.1&auto=format&fit=crop&w=1950&q=80');
                background-size: cover; background-position: center; background-attachment: fixed;
            }
            #particles-js {
                position: fixed; width: 100%; height: 100%; top: 0; left: 0; z-index: -1;
            }
            .glass-container {
                display: flex; flex-direction: column; align-items: center; justify-content: center;
                min-height: 80vh; text-align: center; color: white;
            }
            .glass-panel {
                background: rgba(255, 255, 255, 0.1); backdrop-filter: blur(15px);
                border: 1px solid rgba(255, 255, 255, 0.15); border-radius: 24px;
                padding: 3rem 2rem; box-shadow: 0 20px 40px rgba(0,0,0,0.4);
                width: 100%; max-width: 850px; animation: fadeIn 1.2s ease;
                margin-top: 2rem;
            }
            .slogan-rotate {
                font-size: 2.5rem; font-weight: 800; color: #FFC107; height: 4rem;
                margin: 1.5rem 0; text-shadow: 0 0 15px rgba(255, 193, 7, 0.5);
                transition: opacity 0.6s ease-in-out;
                display: flex; align-items: center; justify-content: center;
            }
            .fixed-bottom {
                position: fixed; bottom: 2rem; left: 50%; transform: translateX(-50%);
                z-index: 1000; width: 100%; max-width: 400px;
            }
            @keyframes fadeIn {
                from { opacity: 0; transform: translateY(30px); }
                to { opacity: 1; transform: translateY(0); }
            }
        </style>
        
        <script src="https://cdn.jsdelivr.net/particles.js/2.0.0/particles.min.js"></script>
        <div id="particles-js"></div>
        <script>
            // Particle JS Initialization
            particlesJS("particles-js", {
                "particles": {
                    "number": { "value": 60, "density": { "enable": true, "value_area": 800 } },
                    "color": { "value": "#ffffff" },
                    "opacity": { "value": 0.4, "random": true },
                    "size": { "value": 3, "random": true },
                    "line_linked": { "enable": false },
                    "move": { "enable": true, "speed": 1.5, "direction": "top", "random": true, "out_mode": "out" }
                }
            });

            // Slogan Rotation
            const slogans = [
                "Farmer is the backbone of our world",
                "Smart Farming Starts with Smart Decisions",
                "Empowering Farmers with AI Intelligence",
                "Grow More. Earn More. Waste Less.",
                "Technology for Prosperous Agriculture",
                "From Soil to Market — Powered by AI",
                "Data-Driven Farming for a Better Tomorrow",
                "Your Crop, Your Profit, Our Intelligence",
                "Precision Farming for Maximum Yield",
                "Supporting Farmers, Strengthening Nations"
            ];
            let sloganIndex = 0;
            const updateSlogan = () => {
                const el = document.getElementById("slogan-text");
                if (!el) return;
                el.style.opacity = 0;
                setTimeout(() => {
                    sloganIndex = (sloganIndex + 1) % slogans.length;
                    el.innerText = `"${slogans[sloganIndex]}"`;
                    el.style.opacity = 1;
                }, 600);
            };
            setInterval(updateSlogan, 3000);

            // Voice Welcome
            const speakWelcome = (lang) => {
                const msgs = {
                    "English": "Welcome to AgroPulse AI — your smart farming assistant.",
                    "Hindi": "एग्रोपल्स एआई में आपका स्वागत है।",
                    "Telugu": "ఆగ్రోపల్స్ ఏఐ కి స్వాగతం.",
                    "Spanish": "Bienvenido a AgroPulse AI — su asistente agrícola inteligente.",
                    "French": "Bienvenue sur AgroPulse AI — votre assistant agricole intelligent.",
                    "Arabic": "مرحباً بكم في AgroPulse AI — مساعدك الزراعي الذكي.",
                    "Chinese": "欢迎来到 AgroPulse AI — 您的智能农业助手。",
                    "Portuguese": "Bem-vindo ao AgroPulse AI — o seu assistente agrícola inteligente."
                };
                const voices = { "English": "en-US", "Hindi": "hi-IN", "Telugu": "te-IN", "Spanish": "es-ES", "French": "fr-FR", "Arabic": "ar-SA", "Chinese": "zh-CN", "Portuguese": "pt-BR" };
                const utterance = new SpeechSynthesisUtterance(msgs[lang] || msgs["English"]);
                utterance.lang = voices[lang] || "en-US";
                window.speechSynthesis.speak(utterance);
            };
            window.onload = () => speakWelcome("{st.session_state.language}");
        </script>
        """, unsafe_allow_html=True)

        # 2. Main Glass Panel
        st.markdown('<div class="glass-container">', unsafe_allow_html=True)
        st.markdown('<div class="glass-panel">', unsafe_allow_html=True)
        
        st.image("https://img.icons8.com/plasticine/200/000000/farm.png", width=140)
        st.markdown('<h1 style="color: white; font-size: 5rem; margin-bottom: 0px; font-weight: 800; text-shadow: 2px 2px 15px rgba(0,0,0,0.5);">AgroPulse-AI</h1>', unsafe_allow_html=True)
        st.markdown('<p style="font-size: 1.5rem; color: rgba(255,255,255,0.85); font-weight: 400;">Modern High-End AI Agriculture Intelligence Dashboard</p>', unsafe_allow_html=True)
        
        st.markdown('<div id="slogan-text" class="slogan-rotate">"Farmer is the backbone of our world"</div>', unsafe_allow_html=True)
        st.markdown('<p style="font-size: 1.1rem; opacity: 0.9; margin-top: 1rem;">AI-powered insights for smarter farming decisions.</p>', unsafe_allow_html=True)
        
        st.write("---")
        
        c1, c2 = st.columns(2)
        with c1:
            st.session_state['language'] = st.selectbox("🌐 Preferred Language", 
                ["English", "Hindi", "Telugu", "Spanish", "French", "Arabic", "Chinese", "Portuguese"])
        with c2:
            st.session_state['country'] = st.selectbox("🌍 Search Your Country", 
                list(COUNTRIES.keys()), 
                index=list(COUNTRIES.keys()).index(st.session_state['country']) if st.session_state['country'] in COUNTRIES else 0)
        
        st.markdown('</div></div>', unsafe_allow_html=True)

        # 3. Fixed Bottom Button
        st.markdown('<div class="fixed-bottom">', unsafe_allow_html=True)
        if st.button("🚀 GET STARTED"):
            st.session_state['started'] = True
            st.rerun()
        st.markdown('</div>', unsafe_allow_html=True)
        
    else:
        main()
