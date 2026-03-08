import os
import google.generativeai as genai
from dotenv import load_dotenv
from loguru import logger

# Load environment variables
load_dotenv()

class GeminiService:
    def __init__(self):
        self.api_key = os.getenv("GEMINI_API_KEY")
        if not self.api_key:
            logger.error("GEMINI_API_KEY not found in environment variables")
        else:
            try:
                genai.configure(api_key=self.api_key)
                logger.info("Gemini service configured successfully")
            except Exception as e:
                logger.error(f"Failed to configure Gemini service: {e}")

    async def get_farming_advice(self, weather_data: dict, demand_score: float, trend: str):
        if not self.api_key:
            return "Gemini AI service is currently unavailable. GEMINI_API_KEY is not set."

        prompt = f"""
        As an expert Agricultural Advisor, provide strategic advice based on the following data:
        - Weather: {weather_data['condition']}, Temperature: {weather_data['temperature']}°C, Humidity: {weather_data['humidity']}%
        - Market Demand Score: {demand_score}/10
        - Price Trend: {trend}
        
        Provide a concise, professional recommendation for a farmer in India. 
        Limit the response to 3-4 bullet points.
        Include a risk assessment and suggest the best crop to focus on.
        """
        
        try:
            model = genai.GenerativeModel("gemini-1.5-flash")
            response = await model.generate_content_async(prompt)
            return response.text
        except Exception as e:
            logger.error(f"Error calling Gemini API: {str(e)}")
            if "429" in str(e):
                return "Gemini API quota exceeded. Please try again later."
            return f"Error generating AI advice (Gemini): {str(e)}"

gemini_service = GeminiService()
