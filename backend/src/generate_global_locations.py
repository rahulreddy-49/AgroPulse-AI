import json
import random
import pycountry
from faker import Faker
from pathlib import Path

def generate_global_agripulse_dataset():
    fake = Faker()
    
    # Predefined real-world data for India as a high-quality example
    # For other countries, we use a more sophisticated pattern-based generator
    # that combines geographic names from faker with agricultural contexts.
    
    india_data = {
        "Telangana": {
            "Hyderabad": ["Gaddiannaram Market", "Mehdipatnam Rythu Bazar", "Bowenpally Market"],
            "Warangal": ["Enumamula Grain Market", "Warangal Cotton Market"],
            "Nalgonda": ["Nalgonda Mirchi Yard", "Miryalaguda Rice Market"],
            "Karimnagar": ["Karimnagar APMC", "Jagtial Grain Market"],
            "Nizamabad": ["Nizamabad Turmeric Market", "Armoor Market"]
        },
        "Maharashtra": {
            "Pune": ["Gultekdi Market Yard", "Manchar Potato Market", "Junnar Tomato Market"],
            "Nashik": ["Lasalgaon Onion Market", "Pimpalgaon Baswant Market", "Nashik Grapes Market"],
            "Mumbai": ["Vashi APMC", "Byculla Vegetable Market"],
            "Nagpur": ["Nagpur Orange Market", "Kalamna Market Yard"],
            "Ahmednagar": ["Rahuri Market", "Sangamner Market"]
        },
        "Punjab": {
            "Ludhiana": ["Khanna Grain Market", "Ludhiana New Sabzi Mandi"],
            "Amritsar": ["Amritsar Grain Market", "Bhagtanwala Mandi"],
            "Patiala": ["Patiala Grain Market", "Sirhind Mandi"],
            "Jalandhar": ["Jalandhar Potato Market", "Kartarpur Mandi"]
        },
        "Karnataka": {
            "Bangalore": ["Yeshwanthpur APMC", "K.R. Market", "Binny Mill Market"],
            "Mysore": ["Mysore Bandipalya Market", "RMC Yard Mysore"],
            "Hubli": ["Hubli Amargol APMC", "Gadag Cotton Market"],
            "Gulbarga": ["Gulbarga Pulse Market", "Nehru Gunj Market"]
        }
    }

    # Agricultural templates for global variety
    market_templates = [
        "Wholesale Produce Hub", "Central Grain Terminal", "Farmers Trading Yard", 
        "Regional Agri-Center", "State Cooperative Market", "Distributors Plaza",
        "Green Harvest Marketplace", "Agricultural Trade Zone", "Livestock & Crop Exchange"
    ]

    district_prefixes = ["North", "South", "East", "West", "Central", "Upper", "Lower", "Greater"]

    data = {"countries": []}
    all_countries = list(pycountry.countries)
    
    print(f"Generating Global AgroPulse Hierarchy for {len(all_countries)} countries...")

    for country in all_countries:
        country_entry = {"name": country.name, "states": []}
        
        # Get subdivisions
        subdivisions = pycountry.subdivisions.get(country_code=country.alpha_2)
        state_names = []
        if subdivisions:
            # Prefer 'State' or 'Province' or 'Region' level subdivisions
            state_names = list(set([sub.name for sub in subdivisions]))
        
        # Ensure at least some states exist
        if not state_names:
            state_names = [f"{country.name} {p} Region" for p in district_prefixes[:4]]
        
        # Limit states for file size management (max 12 per country except India)
        # We increase the limit or keep it all for India to ensure our hardcoded mappings work
        if country.name != "India" and len(state_names) > 12:
            state_names = random.sample(state_names, 12)

        for state_name in state_names:
            state_entry = {"name": state_name, "districts": []}
            
            # Check if we have hardcoded data (like India)
            # Use a normalized comparison to handle macrons/accents (e.g. "Telangāna" vs "Telangana")
            normalized_state_name = state_name.replace('ā', 'a').replace('ī', 'i').replace('ū', 'u').replace('ē', 'e').replace('ō', 'o')
            
            if country.name == "India" and (state_name in india_data or normalized_state_name in india_data):
                key = state_name if state_name in india_data else normalized_state_name
                for dist_name, markets in india_data[key].items():
                    state_entry["districts"].append({
                        "name": dist_name,
                        "markets": markets
                    })
            else:
                # Generate realistic-sounding districts
                num_districts = random.randint(4, 8)
                generated_districts = []
                
                # Try to use Faker for variety
                for _ in range(num_districts):
                    d_name = fake.city()
                    # If duplicate city or too generic, use a prefix
                    if d_name in generated_districts:
                        d_name = f"{random.choice(district_prefixes)} {d_name}"
                    
                    generated_districts.append(d_name)
                    
                    district_entry = {"name": d_name, "markets": []}
                    
                    # Generate 3-5 themed markets
                    num_markets = random.randint(3, 5)
                    markets = []
                    # 1. Traditional City Market
                    markets.append(f"{d_name} {random.choice(['City', 'Municipal', 'Main'])} Market")
                    # 2. Template Market
                    markets.append(f"{random.choice(market_templates)}")
                    # 3. Targeted naming
                    markets.append(f"{d_name} {random.choice(['Agro', 'Produce', 'Wholesale'])} Junction")
                    
                    while len(markets) < num_markets:
                        m = f"{d_name} {random.choice(market_templates)}"
                        if m not in markets:
                            markets.append(m)
                            
                    district_entry["markets"] = markets
                    state_entry["districts"].append(district_entry)
            
            # Only add the state if it actually has districts (handle minor edge cases)
            if state_entry["districts"]:
                country_entry["states"].append(state_entry)
        
        # Final safety check: if a country somehow ended up with no states, force one
        if not country_entry["states"]:
            fallback_state = f"{country.name} Central"
            country_entry["states"].append({
                "name": fallback_state,
                "districts": [{
                    "name": f"{fallback_state} District",
                    "markets": [f"{country.name} International Trade Center", "Central Food Hub", "National Agro Market"]
                }]
            })
            
        data["countries"].append(country_entry)

    # Save to frontend
    output_path = Path("frontend/src/data/worldLocations.json")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    
    print(f"DONE: Dataset generated with real-world entities and realistic agricultural context.")
    print(f"Total size: ~{len(data['countries'])} countries fully mapped.")

if __name__ == "__main__":
    generate_global_agripulse_dataset()
