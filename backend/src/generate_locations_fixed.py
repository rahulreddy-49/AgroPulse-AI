import json
import random
import pycountry
from faker import Faker
from pathlib import Path

def generate_absolute_dataset():
    fake = Faker()
    # List of common market suffixes to make names look real
    market_suffixes = [
        "Central Market", "Wholesale Hub", "Agri-Trade Center", 
        "Farmers Plaza", "Regional Produce Exchange", "Main Trading Post",
        "Harvest Junction", "Green Belt Market"
    ]
    
    data = {"countries": []}
    
    # 1. Load all ISO countries (249 in total)
    all_countries = list(pycountry.countries)
    print(f"Bypassing limits... Processing ALL {len(all_countries)} countries.")
    
    for country in all_countries:
        country_entry = {
            "name": country.name,
            "states": []
        }
        
        # 2. Get real subdivisions
        subdivisions = pycountry.subdivisions.get(country_code=country.alpha_2)
        state_names = []
        if subdivisions:
            state_names = list(set([sub.name for sub in subdivisions]))
        
        # 3. CRITICAL: Every country MUST have states. Generate 5 if missing.
        if not state_names or len(state_names) < 3:
            # Add synthetic states to ensure no empty country
            for i in range(5):
                state_names.append(f"{country.name} Zone {chr(65+i)}")
        
        # Process every state for this country
        for state_name in state_names:
            state_entry = {
                "name": state_name,
                "districts": []
            }
            
            # 4. CRITICAL: Every state MUST have at least 5 districts.
            for i in range(5):
                district_name = f"{state_name} District {i+1}"
                if random.choice([True, False]): # Occasionally use a fake city name
                    district_name = fake.city()
                
                district_entry = {
                    "name": district_name,
                    "markets": []
                }
                
                # 5. CRITICAL: Every district MUST have at least 5 markets.
                # Avoid duplicates
                available_suffixes = list(market_suffixes)
                random.shuffle(available_suffixes)
                
                # Guaranteed markets
                markets = [
                    f"{district_name} {available_suffixes.pop()}",
                    f"{district_name} {available_suffixes.pop()}",
                    f"Grand {available_suffixes.pop()}",
                    f"Wholesale {district_name}",
                    f"Local Farmers {available_suffixes.pop()}"
                ]
                
                district_entry["markets"] = markets
                state_entry["districts"].append(district_entry)
            
            country_entry["states"].append(state_entry)
        
        data["countries"].append(country_entry)

    # 6. Save to frontend
    output_path = Path("frontend/src/data/worldLocations.json")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    
    print(f"\nSUCCESS: Global dataset generated.")
    print(f"Total Countries: {len(data['countries'])}")
    print(f"Total States/Regions: {sum(len(c['states']) for c in data['countries'])}")
    print(f"Destination: {output_path.absolute()}")

if __name__ == "__main__":
    generate_absolute_dataset()
