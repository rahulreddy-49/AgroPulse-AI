import os
from groq import Groq
from dotenv import load_dotenv
from loguru import logger

# Load environment variables
load_dotenv()

class GroqService:
    def __init__(self):
        self.api_key = os.getenv("GROQ_API_KEY")
        if not self.api_key:
            logger.error("GROQ_API_KEY not found in environment variables")
            self.client = None
        else:
            self.client = Groq(api_key=self.api_key)
            logger.info("Groq client initialized successfully")

    async def get_farming_advice(self, weather_data: dict, demand_score: float, trend: str):
        if not self.client:
            return "Groq AI service is currently unavailable. Please check your API key."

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
            completion = self.client.chat.completions.create(
                model="llama-3.3-70b-versatile",
                messages=[
                    {"role": "system", "content": "You are a professional agricultural consultant providing data-driven advice to farmers."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.7,
                max_tokens=500,
            )
            return completion.choices[0].message.content
        except Exception as e:
            logger.error(f"Error calling Groq API: {str(e)}")
            return f"Error generating AI advice: {str(e)}"

groq_service = GroqService()
