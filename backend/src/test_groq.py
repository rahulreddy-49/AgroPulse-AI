import os
from groq import Groq
from dotenv import load_dotenv

# Load .env - use absolute path to be sure
env_path = os.path.join(os.path.dirname(__file__), '..', '.env')
load_dotenv(dotenv_path=env_path)

api_key = os.getenv("GROQ_API_KEY")
print(f"API Key: {api_key[:10]}...")

if not api_key:
    print("Error: GROQ_API_KEY not found.")
    exit(1)

client = Groq(api_key=api_key)

try:
    completion = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[{"role": "user", "content": "Say hello from AgroPulse-AI!"}],
        max_tokens=20
    )
    print("Groq Connection Test Success!")
    print(f"Response: {completion.choices[0].message.content}")
except Exception as e:
    print(f"Groq Connection Test Failed: {e}")
