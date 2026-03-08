import os
from google import genai
from dotenv import load_dotenv

# Load .env
env_path = os.path.join(os.path.dirname(__file__), '..', '.env')
load_dotenv(dotenv_path=env_path)

api_key = os.getenv("GEMINI_API_KEY")
client = genai.Client(api_key=api_key)

try:
    print("Listing available models:")
    for model in client.models.list():
        print(f"Model ID: {model.name}")
except Exception as e:
    print(f"Failed to list models: {e}")
