import httpx
import json
import asyncio

async def test_advice_endpoint():
    url = "http://127.0.0.1:8000/advice"
    params = {
        "location": "Mumbai",
        "demand_score": 8.5,
        "trend": "Rising"
    }
    
    print(f"Testing endpoint: {url}")
    print(f"Parameters: {params}")
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(url, params=params, timeout=30.0)
            
        if response.status_code == 200:
            data = response.json()
            print("\n✅ Success! Response received:")
            print(f"Advice: {data.get('advice')}")
            print(f"Risk Indicator: {data.get('risk_indicator')}")
            
            print("\n--- Groq Insight ---")
            groq_insight = data.get('ai_insight')
            if groq_insight:
                print(groq_insight)
            else:
                print("❌ No Groq insight received.")
                
            print("\n--- Gemini Insight ---")
            gemini_insight = data.get('gemini_insight')
            if gemini_insight:
                print(gemini_insight)
            else:
                print("❌ No Gemini insight received.")
        else:
            print(f"\n❌ Failed with status code: {response.status_code}")
            print(f"Response: {response.text}")
            
    except Exception as e:
        print(f"\n❌ Error connecting to server: {e}")

if __name__ == "__main__":
    asyncio.run(test_advice_endpoint())
