import os
from google import genai
from dotenv import load_dotenv

# Load .env
env_path = os.path.join(os.path.dirname(__file__), '..', '.env')
load_dotenv(dotenv_path=env_path)

api_key = os.getenv("GEMINI_API_KEY")
print(f"Gemini API Key: {api_key[:10]}...")

if not api_key:
    print("Error: GEMINI_API_KEY not found.")
    exit(1)

client = genai.Client(api_key=api_key)

try:
    response = client.models.generate_content(
        model="gemini-2.0-flash", 
        contents="Say hello from AgroPulse-AI via the new Gemini SDK!"
    )
    print("Gemini Connection Test Success!")
    print(f"Response: {response.text}")
except Exception as e:
    print(f"Gemini Connection Test Failed: {e}")
