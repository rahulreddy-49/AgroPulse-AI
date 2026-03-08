import json
import random
import pycountry
from faker import Faker
from pathlib import Path

def generate_hierarchical_data():
    fake = Faker()
    # Support multiple locales for better names if possible, but default to English for consistency
    
    data = {"countries": []}
    
    # Get all countries from pycountry
    all_countries = list(pycountry.countries)
    # Limiting to a subset for performance if needed, but user asked for "around 195"
    # We will process all available countries.
    
    print(f"Generating data for {len(all_countries)} countries...")
    
    for country in all_countries:
        country_entry = {
            "name": country.name,
            "states": []
        }
        
        # Try to get subdivisions (states/provinces) from pycountry
        subdivisions = pycountry.subdivisions.get(country_code=country.alpha_2)
        
        # Determine state names
        state_names = []
        if subdivisions:
            # Filter for primary subdivisions (like states, provinces, regions)
            # Usually these have different types, but we just want the names
            state_names = list(set([sub.name for sub in subdivisions]))
        
        # Requirement: Every country must have states. Generate 3-7 if none found.
        if not state_names:
            state_names = [f"{country.name} {fake.city()} Region" for _ in range(random.randint(3, 7))]
        
        # Limit states for very large countries to keep file size manageable but realistic
        # (Some countries have hundreds of subdivisions)
        if len(state_names) > 15:
            state_names = random.sample(state_names, 15)

        for state_name in state_names:
            state_entry = {
                "name": state_name,
                "districts": []
            }
            
            # Requirement: Generate at least 5 districts per state
            num_districts = random.randint(5, 8)
            for _ in range(num_districts):
                district_name = fake.city()
                district_entry = {
                    "name": district_name,
                    "markets": []
                }
                
                # Requirement: At least 3 markets per district
                num_markets = random.randint(3, 5)
                market_templates = [
                    "Central Agricultural Market",
                    "Wholesale Crop Market",
                    "Farmer Trading Market",
                    "Regional Produce Hub",
                    "Green Harvest Center",
                    "Village Trade Point"
                ]
                
                markets = []
                # Include a mix of specific names and template-based names
                markets.append(f"{district_name} APMC")
                while len(markets) < num_markets:
                    market_name = random.choice(market_templates)
                    if market_name not in markets:
                        markets.append(market_name)
                
                district_entry["markets"] = markets
                state_entry["districts"].append(district_entry)
            
            country_entry["states"].append(state_entry)
        
        data["countries"].append(country_entry)

    # Output file path - saving to frontend/src/data/ as expected by the React component
    output_path = Path("frontend/src/data/worldLocations.json")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    
    print(f"Dataset generated successfully at {output_path}")
    print(f"Total countries: {len(data['countries'])}")

if __name__ == "__main__":
    generate_hierarchical_data()
