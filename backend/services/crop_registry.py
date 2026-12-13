from dataclasses import dataclass, asdict
import json
from pathlib import Path
import re
from typing import Dict, List, Optional


REPO_ROOT = Path(__file__).resolve().parent.parent.parent
CROPS_JSON_PATH = REPO_ROOT / "frontend" / "src" / "data" / "crops.json"

VALID_MAPPING_STATUSES = {"verified", "needs_review", "unmapped"}

# Genuinely non-crop AGMARKNET commodities (livestock, fuelwood, aquaculture) kept separate from agricultural crops
NON_CROP_AGMARKNET_COMMODITIES: Dict[str, dict] = {
    "firewood": {
        "commodity_class": "non_crop_fuel",
        "category": "forestry_and_fuel",
        "reason": "Forestry/fuelwood commodity; excluded from agricultural crop catalogue.",
    },
    "cow": {
        "commodity_class": "non_crop_livestock",
        "category": "livestock",
        "reason": "Livestock commodity; excluded from agricultural crop catalogue.",
    },
    "she buffalo": {
        "commodity_class": "non_crop_livestock",
        "category": "livestock",
        "reason": "Livestock commodity; excluded from agricultural crop catalogue.",
    },
    "ox": {
        "commodity_class": "non_crop_livestock",
        "category": "livestock",
        "reason": "Livestock commodity; excluded from agricultural crop catalogue.",
    },
    "goat": {
        "commodity_class": "non_crop_livestock",
        "category": "livestock",
        "reason": "Livestock commodity; excluded from agricultural crop catalogue.",
    },
    "fish": {
        "commodity_class": "non_crop_aquaculture",
        "category": "aquaculture",
        "reason": "Aquaculture/fishery commodity; excluded from agricultural crop catalogue.",
    },
    "wood": {
        "commodity_class": "non_crop_forestry",
        "category": "forestry_and_fuel",
        "reason": "Forestry/timber commodity; excluded from agricultural crop catalogue.",
    },
}


def _slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.strip().lower()).strip("_")


def normalize_crop_token(value: str) -> str:
    """
    Normalize whitespace, case, and safe punctuation spacing cleanly without merging distinct tokens.
    For example: 'Green Gram (Moong) (Whole)' == 'Green Gram(Moong)(Whole)'
                 'Red gram / Arhar / Tur (whole)' == 'Red gram/Arhar/Tur(whole)'
    """
    token = re.sub(r"\s+", " ", (value or "").strip().lower())
    token = re.sub(r"\s*([()/,-])\s*", r"\1", token)
    return token


@dataclass(frozen=True)
class CanonicalCrop:
    crop_id: str
    display_name: str
    category: str
    aliases: tuple[str, ...]
    official_agmarknet_names: tuple[str, ...]
    mapping_status: str
    season: str
    price_unit: str

    def to_dict(self) -> dict:
        data = asdict(self)
        data["aliases"] = list(self.aliases)
        data["official_agmarknet_names"] = list(self.official_agmarknet_names)
        return data


# Ambiguous / non-specific raw commodity strings that must remain in `needs_review`
# rather than silently merging with a specific botanical crop (e.g. 'basil' != Holy Basil 'Tulsi').
AMBIGUOUS_AGMARKNET_COMMODITIES: Dict[str, dict] = {
    "basil": {
        "suggested_crop_id": None,
        "reason": "Culinary sweet basil vs. medicinal Holy Basil (Tulsi) cannot be resolved without botanical variety.",
    },
    "buttery": {
        "suggested_crop_id": None,
        "reason": "Ambiguous raw AGMARKNET commodity string ('buttery'); cannot determine botanical identity safely.",
    },
    "banana - green": {
        "suggested_crop_id": "banana",
        "reason": "Unripe culinary/plantain grade ('Banana - Green') differs in pricing regime from ripe dessert Banana; held for variety review.",
    },
    "mango(raw-ripe)": {
        "suggested_crop_id": "mango",
        "reason": "Mixed raw/unripe pickling grade ('Mango(Raw-Ripe)') held for grade-separation review.",
    },
    "mango (raw-ripe)": {
        "suggested_crop_id": "mango",
        "reason": "Mixed raw/unripe pickling grade ('Mango (Raw-Ripe)') held for grade-separation review.",
    },
    "sweet pumpkin": {
        "suggested_crop_id": "pumpkin",
        "reason": "Regional 'Sweet Pumpkin' label may overlap with Cucurbita maxima vs. standard Pumpkin; held for review.",
    },
}

# Verified AGMARKNET & regional Indian aliases. Unlisted or uncertain mappings default to `needs_review` / `unmapped`.
CURATED_CROP_SPECS: Dict[str, dict] = {
    # --- Cereals & Millets ---
    "rice": {
        "aliases": ("Rice", "Paddy", "Dhan", "Chawal"),
        "official_agmarknet_names": ("Paddy(Common)", "Rice", "Paddy(Dhan)(Common)", "Paddy(Dhan)(Basmati)", "Paddy(Basmati)"),
        "mapping_status": "verified",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    "wheat": {
        "aliases": ("Wheat", "Gehun"),
        "official_agmarknet_names": ("Wheat",),
        "mapping_status": "verified",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "maize": {
        "aliases": ("Maize", "Corn", "Makka"),
        "official_agmarknet_names": ("Maize",),
        "mapping_status": "verified",
        "season": "Kharif/Rabi",
        "price_unit": "INR/quintal",
    },
    "barley": {
        "aliases": ("Barley", "Jau"),
        "official_agmarknet_names": ("Barley (Jau)",),
        "mapping_status": "needs_review",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "sorghum": {
        "aliases": ("Sorghum", "Jowar"),
        "official_agmarknet_names": ("Jowar(Sorghum)",),
        "mapping_status": "verified",
        "season": "Kharif/Rabi",
        "price_unit": "INR/quintal",
    },
    "pearl millet": {
        "aliases": ("Pearl Millet", "Bajra", "Cumbu"),
        "official_agmarknet_names": ("Bajra(Pearl Millet/Cumbu)",),
        "mapping_status": "verified",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    "finger millet": {
        "aliases": ("Finger Millet", "Ragi", "Nachni"),
        "official_agmarknet_names": ("Ragi (Finger Millet)",),
        "mapping_status": "needs_review",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    "foxtail millet": {
        "aliases": ("Foxtail Millet", "Kangni", "Korra"),
        "mapping_status": "unmapped",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    "kodo millet": {
        "aliases": ("Kodo Millet", "Kodra", "Kodon", "Varagu"),
        "official_agmarknet_names": ("Kodo Millet(Varagu)",),
        "mapping_status": "verified",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    "little millet": {
        "aliases": ("Little Millet", "Kutki", "Sama"),
        "mapping_status": "unmapped",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    "barnyard millet": {
        "aliases": ("Barnyard Millet", "Sanwa", "Jhangora"),
        "mapping_status": "unmapped",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    "proso millet": {
        "aliases": ("Proso Millet", "Cheena", "Barri"),
        "mapping_status": "unmapped",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    "browntop millet": {
        "aliases": ("Browntop Millet", "Korale"),
        "mapping_status": "unmapped",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    # --- Pulses & Dals ---
    "chickpea (chana)": {
        "crop_id": "chickpea_chana",
        "aliases": ("Chickpea (Chana)", "Chickpea", "Chana", "Bengal Gram", "Desi Chana"),
        "official_agmarknet_names": ("Bengal Gram(Gram)(Whole)",),
        "mapping_status": "verified",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "kabuli chana": {
        "crop_id": "kabuli_chana",
        "aliases": ("Kabuli Chana", "Kabuli Chickpea", "White Chickpea", "Chole Chana"),
        "official_agmarknet_names": ("Kabuli Chana(Chickpeas-White)",),
        "mapping_status": "verified",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "pigeonpea (tur)": {
        "crop_id": "pigeonpea_tur",
        "aliases": ("Pigeonpea (Tur)", "Pigeonpea", "Tur", "Toor", "Arhar", "Red Gram"),
        "official_agmarknet_names": (
            "Arhar (Tur/Red Gram)(Whole)",
            "Red gram/Arhar/Tur(whole)",
        ),
        "mapping_status": "verified",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    "lentil (masoor)": {
        "crop_id": "lentil_masoor",
        "aliases": ("Lentil (Masoor)", "Lentil", "Masoor", "Masur"),
        "official_agmarknet_names": ("Lentil(Masur)(Whole)", "Lentil (Masur)(Whole)"),
        "mapping_status": "verified",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "green gram (moong)": {
        "crop_id": "green_gram_moong",
        "aliases": ("Green Gram (Moong)", "Green Gram", "Moong", "Mung Bean"),
        "official_agmarknet_names": ("Green Gram(Moong)(Whole)", "Green Gram (Moong)(Whole)"),
        "mapping_status": "verified",
        "season": "Kharif/Zaid",
        "price_unit": "INR/quintal",
    },
    "black gram (urad)": {
        "crop_id": "black_gram_urad",
        "aliases": ("Black Gram (Urad)", "Black Gram", "Urad", "Urd"),
        "official_agmarknet_names": ("Black Gram (Urd Beans)(Whole)", "Black Gram(Urd Beans)(Whole)"),
        "mapping_status": "verified",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    "moth bean (matki)": {
        "crop_id": "moth_bean_matki",
        "aliases": ("Moth Bean (Matki)", "Moth Bean", "Matki", "Moth"),
        "mapping_status": "unmapped",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    "horse gram (kulthi)": {
        "crop_id": "horse_gram_kulthi",
        "aliases": ("Horse Gram (Kulthi)", "Horse Gram", "Kulthi", "Gahat"),
        "official_agmarknet_names": ("Kulthi(Horse Gram)",),
        "mapping_status": "needs_review",
        "season": "Kharif/Rabi",
        "price_unit": "INR/quintal",
    },
    "cowpea (lobia)": {
        "crop_id": "cowpea_lobia",
        "aliases": ("Cowpea (Lobia)", "Cowpea Grain", "Lobia", "Chawli"),
        "official_agmarknet_names": ("Cowpea (Lobia/Karamani)",),
        "mapping_status": "needs_review",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    "field pea (matar dry)": {
        "crop_id": "field_pea_matar_dry",
        "aliases": ("Field Pea (Matar Dry)", "Dry Peas", "Matar Dal"),
        "mapping_status": "unmapped",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "rajma (kidney bean)": {
        "crop_id": "rajma_kidney_bean",
        "aliases": ("Rajma (Kidney Bean)", "Rajma", "Red Kidney Bean"),
        "mapping_status": "unmapped",
        "season": "Kharif/Rabi",
        "price_unit": "INR/quintal",
    },
    "lathyrus (khesari)": {
        "crop_id": "lathyrus_khesari",
        "aliases": ("Lathyrus (Khesari)", "Khesari", "Grass Pea", "Teora", "Lakh"),
        "official_agmarknet_names": ("Lak(Teora)",),
        "mapping_status": "verified",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    # --- Oilseeds ---
    "soybean": {
        "aliases": ("Soybean", "Soyabean", "Bhat"),
        "official_agmarknet_names": ("Soyabean", "Soybean"),
        "mapping_status": "verified",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    "groundnut": {
        "aliases": ("Groundnut", "Peanut", "Moongphali"),
        "official_agmarknet_names": ("Groundnut",),
        "mapping_status": "verified",
        "season": "Kharif/Rabi",
        "price_unit": "INR/quintal",
    },
    "mustard": {
        "aliases": ("Mustard", "Mustard Seed", "Sarson", "Rai", "Rapeseed & Mustard"),
        "official_agmarknet_names": ("Mustard",),
        "mapping_status": "verified",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "sesame (til)": {
        "crop_id": "sesame_til",
        "aliases": ("Sesame (Til)", "Sesame", "Til", "Gingelly"),
        "official_agmarknet_names": ("Sesamum(Sesame,Gingelly,Til)",),
        "mapping_status": "verified",
        "season": "Kharif/Zaid",
        "price_unit": "INR/quintal",
    },
    "linseed": {
        "aliases": ("Linseed", "Alsi", "Flaxseed"),
        "official_agmarknet_names": ("Linseed",),
        "mapping_status": "verified",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "castor seed": {
        "aliases": ("Castor Seed", "Arandi", "Castor"),
        "official_agmarknet_names": ("Castor Seed",),
        "mapping_status": "needs_review",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    "safflower (kardi)": {
        "crop_id": "safflower_kardi",
        "aliases": ("Safflower (Kardi)", "Safflower", "Kardi", "Kusum"),
        "mapping_status": "unmapped",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "niger seed (ramtil)": {
        "crop_id": "niger_seed_ramtil",
        "aliases": ("Niger Seed (Ramtil)", "Niger Seed", "Ramtil"),
        "mapping_status": "unmapped",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    # --- Vegetables ---
    "potato": {
        "aliases": ("Potato", "Aloo"),
        "official_agmarknet_names": ("Potato",),
        "mapping_status": "verified",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "onion": {
        "aliases": ("Onion", "Pyaz", "Kanda"),
        "official_agmarknet_names": ("Onion",),
        "mapping_status": "verified",
        "season": "Rabi/Kharif",
        "price_unit": "INR/quintal",
    },
    "tomato": {
        "aliases": ("Tomato", "Tamatar"),
        "official_agmarknet_names": ("Tomato",),
        "mapping_status": "verified",
        "season": "All-Season",
        "price_unit": "INR/quintal",
    },
    "garlic": {
        "aliases": ("Garlic", "Lahsun"),
        "official_agmarknet_names": ("Garlic",),
        "mapping_status": "verified",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "carrot": {
        "aliases": ("Carrot", "Gajar"),
        "official_agmarknet_names": ("Carrot",),
        "mapping_status": "verified",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "cabbage": {
        "aliases": ("Cabbage", "Patta Gobhi"),
        "official_agmarknet_names": ("Cabbage",),
        "mapping_status": "verified",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "radish": {
        "aliases": ("Radish", "Raddish", "Mooli", "Mullangi"),
        "official_agmarknet_names": ("Raddish", "Radish"),
        "mapping_status": "verified",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "ridge gourd": {
        "aliases": ("Ridge Gourd", "Turai", "Tori", "Jhinga", "Beerakaya"),
        "official_agmarknet_names": ("Ridgeguard(Tori)", "Ridge Gourd"),
        "mapping_status": "verified",
        "season": "Zaid/Kharif",
        "price_unit": "INR/quintal",
    },
    "ivy gourd (tindora)": {
        "crop_id": "ivy_gourd_tindora",
        "aliases": ("Ivy Gourd (Tindora)", "Tindora", "Kundru", "Dondakaya", "Kovakkai", "Thondekai"),
        "official_agmarknet_names": ("Thondekai", "Tindora", "Tendli", "Kovakkai"),
        "mapping_status": "verified",
        "season": "All-Season",
        "price_unit": "INR/quintal",
    },
    "green beans": {
        "aliases": ("Green Beans", "French Beans", "Frasbean", "Farash Bean"),
        "official_agmarknet_names": ("French Beans(Frasbean)", "French Beans (Frasbean)"),
        "mapping_status": "verified",
        "season": "Kharif/Rabi",
        "price_unit": "INR/quintal",
    },
    "peas": {
        "aliases": ("Peas", "Green Peas", "Hara Matar"),
        "official_agmarknet_names": ("Green Peas", "Peas Wet"),
        "mapping_status": "verified",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "fenugreek leaves (methi)": {
        "crop_id": "fenugreek_leaves_methi",
        "aliases": ("Fenugreek Leaves (Methi)", "Methi Bhaji", "Kasuri Methi Fresh"),
        "official_agmarknet_names": ("Methi(Leaves)",),
        "mapping_status": "needs_review",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "cucumber": {
        "aliases": ("Cucumber", "Kheera", "Kakdi"),
        "official_agmarknet_names": ("Cucumbar(Kheera)", "Cucumber(Kheera)"),
        "mapping_status": "verified",
        "season": "Zaid/Kharif",
        "price_unit": "INR/quintal",
    },
    "bitter gourd": {
        "aliases": ("Bitter Gourd", "Karela"),
        "official_agmarknet_names": ("Bitter gourd",),
        "mapping_status": "verified",
        "season": "Zaid/Kharif",
        "price_unit": "INR/quintal",
    },
    "amaranthus greens": {
        "crop_id": "amaranthus_greens",
        "aliases": ("Amaranthus Greens", "Amaranthus", "Chaulai", "Thotakura"),
        "official_agmarknet_names": ("Amaranthus",),
        "mapping_status": "verified",
        "season": "All-Season",
        "price_unit": "INR/quintal",
    },
    "coriander leaves": {
        "crop_id": "coriander_leaves",
        "aliases": ("Coriander Leaves", "Dhania Patta", "Fresh Cilantro"),
        "official_agmarknet_names": ("Coriander(Leaves)",),
        "mapping_status": "verified",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "spinach": {
        "aliases": ("Spinach", "Palak"),
        "official_agmarknet_names": ("Spinach",),
        "mapping_status": "verified",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "beetroot": {
        "aliases": ("Beetroot", "Chukandar"),
        "official_agmarknet_names": ("Beetroot",),
        "mapping_status": "verified",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "bell pepper": {
        "aliases": ("Bell Pepper", "Capsicum", "Shimla Mirch"),
        "official_agmarknet_names": ("Capsicum",),
        "mapping_status": "verified",
        "season": "Kharif/Rabi",
        "price_unit": "INR/quintal",
    },
    "snake gourd": {
        "aliases": ("Snake Gourd", "Snakeguard", "Chichinda", "Pudal"),
        "official_agmarknet_names": ("Snakeguard", "Snake Gourd"),
        "mapping_status": "verified",
        "season": "Kharif/Zaid",
        "price_unit": "INR/quintal",
    },
    "drumstick (moringa)": {
        "crop_id": "drumstick_moringa",
        "aliases": ("Drumstick (Moringa)", "Drumstick", "Moringa", "Sahjan", "Murungai"),
        "official_agmarknet_names": ("Drumstick",),
        "mapping_status": "verified",
        "season": "All-Season",
        "price_unit": "INR/quintal",
    },
    "okra": {
        "aliases": ("Okra", "Bhindi", "Ladies Finger"),
        "official_agmarknet_names": ("Bhindi(Ladies Finger)",),
        "mapping_status": "verified",
        "season": "Zaid/Kharif",
        "price_unit": "INR/quintal",
    },
    "eggplant": {
        "aliases": ("Eggplant", "Brinjal", "Baingan"),
        "official_agmarknet_names": ("Brinjal",),
        "mapping_status": "verified",
        "season": "All-Season",
        "price_unit": "INR/quintal",
    },
    "bottle gourd": {
        "aliases": ("Bottle Gourd", "Lauki", "Dudhi"),
        "official_agmarknet_names": ("Bottle gourd",),
        "mapping_status": "verified",
        "season": "Zaid/Kharif",
        "price_unit": "INR/quintal",
    },
    "cauliflower": {
        "aliases": ("Cauliflower", "Phool Gobhi"),
        "official_agmarknet_names": ("Cauliflower",),
        "mapping_status": "verified",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "pumpkin": {
        "aliases": ("Pumpkin", "Kaddu", "Kashiphal", "Sitaphal"),
        "official_agmarknet_names": ("Pumpkin",),
        "mapping_status": "verified",
        "season": "All-Season",
        "price_unit": "INR/quintal",
    },
    # --- Fruits ---
    "papaya": {
        "aliases": ("Papaya", "Papeeta", "Papita"),
        "official_agmarknet_names": ("Papaya",),
        "mapping_status": "verified",
        "season": "All-Season",
        "price_unit": "INR/quintal",
    },
    "apple": {
        "aliases": ("Apple", "Seb"),
        "official_agmarknet_names": ("Apple",),
        "mapping_status": "verified",
        "season": "Perennial",
        "price_unit": "INR/quintal",
    },
    "banana": {
        "aliases": ("Banana", "Kela"),
        "official_agmarknet_names": ("Banana",),
        "mapping_status": "verified",
        "season": "All-Season",
        "price_unit": "INR/quintal",
    },
    "mango": {
        "aliases": ("Mango", "Aam"),
        "official_agmarknet_names": ("Mango",),
        "mapping_status": "verified",
        "season": "Zaid",
        "price_unit": "INR/quintal",
    },
    "orange": {
        "aliases": ("Orange", "Santra"),
        "official_agmarknet_names": ("Orange",),
        "mapping_status": "verified",
        "season": "Winter",
        "price_unit": "INR/quintal",
    },
    "lemon": {
        "aliases": ("Lemon", "Nimbu", "Pahadi Nimbu"),
        "official_agmarknet_names": ("Lemon",),
        "mapping_status": "verified",
        "season": "All-Season",
        "price_unit": "INR/quintal",
    },
    "lime": {
        "aliases": ("Lime", "Kagzi Lime", "Kagzi Nimbu"),
        "official_agmarknet_names": ("Lime",),
        "mapping_status": "verified",
        "season": "All-Season",
        "price_unit": "INR/quintal",
    },
    "lychee": {
        "aliases": ("Lychee", "Litchi"),
        "mapping_status": "unmapped",
        "season": "Zaid",
        "price_unit": "INR/quintal",
    },
    "sapota (chikoo)": {
        "crop_id": "sapota_chikoo",
        "aliases": ("Sapota (Chikoo)", "Sapota", "Chikoo", "Chiku"),
        "official_agmarknet_names": ("Chikoos(Sapota)", "Sapota"),
        "mapping_status": "verified",
        "season": "All-Season",
        "price_unit": "INR/quintal",
    },
    # --- Spices & Condiments ---
    "turmeric": {
        "aliases": ("Turmeric", "Haldi"),
        "official_agmarknet_names": ("Turmeric",),
        "mapping_status": "verified",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    "ginger": {
        "aliases": ("Ginger", "Adrak"),
        "official_agmarknet_names": ("Ginger(Green)", "Ginger(Dry)"),
        "mapping_status": "needs_review",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    "coriander": {
        "aliases": ("Coriander", "Dhania Seed"),
        "official_agmarknet_names": ("Corriander seed",),
        "mapping_status": "verified",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "fenugreek": {
        "aliases": ("Fenugreek", "Methi Seeds", "Methi Dana"),
        "official_agmarknet_names": ("Methi Seeds",),
        "mapping_status": "verified",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "cumin": {
        "aliases": ("Cumin", "Jeera"),
        "official_agmarknet_names": ("Cummin Seed(Jeera)",),
        "mapping_status": "verified",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "chili pepper": {
        "aliases": ("Chili Pepper", "Chilli", "Chillies", "Mirchi"),
        "official_agmarknet_names": ("Chillies (Red)", "Chili Red", "Green Chilli", "Dry Chillies"),
        "mapping_status": "needs_review",
        "season": "Kharif/Rabi",
        "price_unit": "INR/quintal",
    },
    "black pepper": {
        "aliases": ("Black Pepper", "Kali Mirch"),
        "official_agmarknet_names": ("Black Pepper",),
        "mapping_status": "needs_review",
        "season": "Perennial",
        "price_unit": "INR/quintal",
    },
    "cardamom": {
        "aliases": ("Cardamom", "Green Cardamom", "Choti Elaichi"),
        "official_agmarknet_names": ("Cardamoms",),
        "mapping_status": "needs_review",
        "season": "Perennial",
        "price_unit": "INR/quintal",
    },
    # --- Fibre Crops ---
    "cotton": {
        "aliases": ("Cotton", "Kapas"),
        "official_agmarknet_names": ("Cotton",),
        "mapping_status": "verified",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    "jute": {
        "aliases": ("Jute", "Pat"),
        "official_agmarknet_names": ("Jute",),
        "mapping_status": "needs_review",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    # --- Sugar & Commercial ---
    "guar seed": {
        "aliases": ("Guar Seed", "Cluster Beans Seed", "Gawar Seed"),
        "official_agmarknet_names": ("Guar Seed(Cluster Beans Seed)",),
        "mapping_status": "verified",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    "sugarcane": {
        "aliases": ("Sugarcane", "Ganna"),
        "official_agmarknet_names": ("Sugarcane",),
        "mapping_status": "needs_review",
        "season": "Perennial",
        "price_unit": "INR/quintal",
    },
    # --- Plantation & Beverage ---
    "copra": {
        "aliases": ("Copra", "Dry Coconut", "Khobra"),
        "official_agmarknet_names": ("Copra",),
        "mapping_status": "verified",
        "season": "Perennial",
        "price_unit": "INR/quintal",
    },
    "coconut": {
        "aliases": ("Coconut", "Nariyal"),
        "official_agmarknet_names": ("Coconut",),
        "mapping_status": "needs_review",
        "season": "Perennial",
        "price_unit": "unknown",  # Often quoted per 1000 nuts/pieces rather than quintal
    },
    # --- Fodder ---
    "alfalfa": {
        "aliases": ("Alfalfa", "Lucerne", "Rijka"),
        "mapping_status": "unmapped",
        "season": "Rabi/Perennial",
        "price_unit": "unknown",
    },
    # --- Medicinal & Aromatic ---
    "tulsi": {
        "aliases": ("Tulsi", "Holy Basil"),
        "mapping_status": "unmapped",
        "season": "Kharif/Perennial",
        "price_unit": "unknown",
    },
    "ashwagandha": {
        "aliases": ("Ashwagandha", "Withania", "Indian Ginseng"),
        "official_agmarknet_names": ("Ashwagandha",),
        "mapping_status": "verified",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "isabgol": {
        "aliases": ("Isabgol", "Isabgul", "Psyllium", "Psyllium Husk"),
        "official_agmarknet_names": ("Isabgul(Psyllium)",),
        "mapping_status": "verified",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    # --- Regional & Less-Common ---
    "cassava": {
        "aliases": ("Cassava", "Tapioca", "Maravalli", "Kappa"),
        "official_agmarknet_names": ("Tapioca",),
        "mapping_status": "verified",
        "season": "All-Season",
        "price_unit": "INR/quintal",
    },
    "elephant foot yam (suran)": {
        "crop_id": "elephant_foot_yam",
        "aliases": ("Elephant Foot Yam (Suran)", "Suran", "Jimikand", "Zamikand"),
        "official_agmarknet_names": ("Elephant Yam(Suran)/Amorphophallus",),
        "mapping_status": "verified",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    "amaranth grain (rajgira)": {
        "crop_id": "amaranth_grain_rajgira",
        "aliases": ("Amaranth Grain (Rajgira)", "Rajgira", "Ramdana"),
        "mapping_status": "unmapped",
        "season": "Kharif/Rabi",
        "price_unit": "INR/quintal",
    },
}


class CropRegistry:
    """Canonical crop taxonomy and AGMARKNET commodity alias resolver."""

    def __init__(self, crops_json_path: Path = CROPS_JSON_PATH):
        self.crops_json_path = crops_json_path
        self._crops_by_id: Dict[str, CanonicalCrop] = {}
        self._alias_index: Dict[str, str] = {}
        self._agmarknet_index: Dict[str, str] = {}
        self._ambiguous_index: Dict[str, dict] = {}
        self._non_crop_index: Dict[str, dict] = {}
        self._category_counts: Dict[str, int] = {}
        self._duplicates_in_source: List[str] = []
        self._load()

    def _load(self) -> None:
        raw = json.loads(self.crops_json_path.read_text(encoding="utf-8"))
        seen_names: set[str] = set()

        for amb_key, amb_info in AMBIGUOUS_AGMARKNET_COMMODITIES.items():
            self._ambiguous_index[normalize_crop_token(amb_key)] = dict(amb_info)

        for nc_key, nc_info in NON_CROP_AGMARKNET_COMMODITIES.items():
            self._non_crop_index[normalize_crop_token(nc_key)] = dict(nc_info)

        for category, items in raw.items():
            cat_count = 0
            for display_name in items:
                raw_lower = re.sub(r"\s+", " ", display_name.strip().lower())
                if raw_lower in seen_names:
                    self._duplicates_in_source.append(display_name)
                    continue
                seen_names.add(raw_lower)

                spec = CURATED_CROP_SPECS.get(raw_lower) or CURATED_CROP_SPECS.get(normalize_crop_token(display_name)) or {}
                crop_id = spec.get("crop_id") or _slugify(display_name)
                if crop_id in self._crops_by_id:
                    self._duplicates_in_source.append(display_name)
                    continue

                aliases = tuple(dict.fromkeys((display_name, *spec.get("aliases", ()))))
                agm_names = tuple(spec.get("official_agmarknet_names", ()))
                status = spec.get("mapping_status", "unmapped")
                if status not in VALID_MAPPING_STATUSES:
                    status = "needs_review"

                record = CanonicalCrop(
                    crop_id=crop_id,
                    display_name=display_name,
                    category=category,
                    aliases=aliases,
                    official_agmarknet_names=agm_names,
                    mapping_status=status,
                    season=spec.get("season", "Unknown"),
                    price_unit=spec.get(
                        "price_unit",
                        "unknown" if status == "unmapped" else "INR/quintal",
                    ),
                )
                self._crops_by_id[crop_id] = record
                cat_count += 1
                for alias in aliases:
                    norm_alias = normalize_crop_token(alias)
                    if norm_alias and norm_alias not in self._alias_index:
                        self._alias_index[norm_alias] = crop_id
                for agm in agm_names:
                    norm_agm = normalize_crop_token(agm)
                    if norm_agm and norm_agm not in self._agmarknet_index:
                        self._agmarknet_index[norm_agm] = crop_id

            self._category_counts[category] = cat_count

    def get_all_crops(self) -> List[CanonicalCrop]:
        return list(self._crops_by_id.values())

    def get_crop(self, crop_id: str) -> Optional[CanonicalCrop]:
        return self._crops_by_id.get(crop_id)

    def resolve_crop(self, query: str) -> Optional[CanonicalCrop]:
        norm = normalize_crop_token(query)
        if not norm or norm in self._ambiguous_index or norm in self._non_crop_index:
            return None
        crop_id = self._alias_index.get(norm) or self._agmarknet_index.get(norm)
        if crop_id:
            return self._crops_by_id.get(crop_id)
        return None

    def resolve_agmarknet_commodity(self, raw_commodity: str) -> dict:
        norm = normalize_crop_token(raw_commodity)
        if not norm:
            return {"status": "unmapped", "crop": None, "needs_review": True}
        if norm in self._non_crop_index:
            nc = self._non_crop_index[norm]
            return {
                "status": "non_crop",
                "crop": None,
                "needs_review": False,
                "commodity_class": nc["commodity_class"],
                "category": nc["category"],
                "reason": nc["reason"],
            }
        if norm in self._ambiguous_index:
            return {
                "status": "needs_review",
                "crop": None,
                "needs_review": True,
                "reason": self._ambiguous_index[norm]["reason"],
            }
        crop_id = self._agmarknet_index.get(norm) or self._alias_index.get(norm)
        if not crop_id:
            return {"status": "unmapped", "crop": None, "needs_review": True}
        crop = self._crops_by_id[crop_id]
        return {
            "status": crop.mapping_status,
            "crop": crop,
            "needs_review": crop.mapping_status != "verified",
        }

    def get_summary(self) -> dict:
        crops = list(self._crops_by_id.values())
        return {
            "total_canonical_crops": len(crops),
            "categories": dict(self._category_counts),
            "source_duplicates_detected": list(self._duplicates_in_source),
            "verified_mappings": sum(1 for c in crops if c.mapping_status == "verified"),
            "needs_review_mappings": sum(1 for c in crops if c.mapping_status == "needs_review"),
            "unmapped_crops": sum(1 for c in crops if c.mapping_status == "unmapped"),
            "classified_non_crop_labels": len(self._non_crop_index),
            "explicitly_ambiguous_labels": len(self._ambiguous_index),
        }


crop_registry = CropRegistry()
