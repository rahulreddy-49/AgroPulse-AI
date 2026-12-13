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
    local_names: tuple[str, ...] = ()
    accepted_units: tuple[str, ...] = ("INR/quintal",)
    mapping_confidence: str = "unverified"
    classification: str = "UNKNOWN"
    provenance: str = "frontend/src/data/crops.json"
    evidence_note: str = ""

    def to_dict(self) -> dict:
        data = asdict(self)
        data["aliases"] = list(self.aliases)
        data["official_agmarknet_names"] = list(self.official_agmarknet_names)
        data["local_names"] = list(self.local_names)
        data["accepted_units"] = list(self.accepted_units)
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
    "papaya (raw)": {
        "suggested_crop_id": "papaya",
        "reason": "Unripe vegetable-grade Papaya ('Papaya (Raw)', n=84,830) differs in market grade from ripe dessert Papaya.",
    },
    "tamarind seed": {
        "suggested_crop_id": "tamarind",
        "reason": "Industrial seed byproduct ('Tamarind Seed', n=23,575) differs in market value from edible Tamarind Fruit pulp.",
    },
    "squash(chappal kadoo)": {
        "suggested_crop_id": "zucchini",
        "reason": "Chappan Kaddu / summer squash (n=53,006) vs. Courgette/Zucchini requires horticultural variety separation.",
    },
    "kinnow": {
        "suggested_crop_id": "orange",
        "reason": "Hybrid mandarin cultivar ('Kinnow', n=164,945) intentionally kept separate from Nagpur Santra Orange pending cultivar policy.",
    },
    "raya": {
        "suggested_crop_id": "mustard",
        "reason": "Northern Indian oilseed ('Raya', Brassica juncea, n=2,038) overlaps regionally with Mustard vs. Rapeseed naming.",
    },
    "pegeon pea (arhar fali)": {
        "suggested_crop_id": "pigeonpea_tur",
        "reason": "Fresh green pigeonpea pods ('Pegeon Pea (Arhar Fali)', n=25,761) have distinct moisture/unit pricing vs. dry whole Arhar.",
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


# Phase 3C.9 Evidence-Verified Resolutions & Newly Discovered AGMARKNET Crops.
# Every promotion or kept-review classification records its explicit resource_id check & sample count.
PHASE_3C9_EVIDENCE_RESOLUTIONS: Dict[str, dict] = {
    "barley": {
        "local_names": ("Jau",),
        "official_agmarknet_names": ("Barley (Jau)",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed official string 'Barley (Jau)' with total=438,792 rows (sample=1,070 INR/qtl).",
    },
    "finger millet": {
        "local_names": ("Ragi", "Nachni", "Kelvaragu"),
        "official_agmarknet_names": ("Ragi (Finger Millet)",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Ragi (Finger Millet)' with total=119,186 rows (sample=820 INR/qtl).",
    },
    "little millet": {
        "aliases": ("Little Millet", "Kutki", "Sama", "Samai", "Same", "Savi"),
        "local_names": ("Kutki", "Sama", "Same", "Savi"),
        "official_agmarknet_names": ("Same/Savi",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Kharif",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed Kannada/AGMARKNET name 'Same/Savi' (Panicum sumatrense) with total=18,794 rows.",
    },
    "horse gram (kulthi)": {
        "crop_id": "horse_gram_kulthi",
        "local_names": ("Kulthi", "Gahat", "Ulavalu", "Kollu"),
        "official_agmarknet_names": ("Kulthi(Horse Gram)",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Kulthi(Horse Gram)' with total=159,387 rows (sample=2,800 INR/qtl).",
    },
    "cowpea (lobia)": {
        "crop_id": "cowpea_lobia",
        "aliases": ("Cowpea (Lobia)", "Cowpea Grain", "Lobia", "Chawli", "Karamani", "Alasande"),
        "local_names": ("Lobia", "Karamani", "Chawli", "Alasande"),
        "official_agmarknet_names": ("Cowpea (Lobia/Karamani)", "Karamani"),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Cowpea (Lobia/Karamani)' (72,399) and 'Karamani' (5,372).",
    },
    "field pea (matar dry)": {
        "crop_id": "field_pea_matar_dry",
        "local_names": ("Matar", "Sukha Matar"),
        "official_agmarknet_names": ("Peas(Dry)",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed dry pulse 'Peas(Dry)' (total=295,663), separated cleanly from vegetable 'Green Peas'.",
    },
    "castor seed": {
        "local_names": ("Arandi", "Erand", "Amudalu"),
        "official_agmarknet_names": ("Castor Seed",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Castor Seed' with total=358,855 rows (sample=2,350 INR/qtl).",
    },
    "sunflower": {
        "aliases": ("Sunflower", "Surajmukhi"),
        "local_names": ("Surajmukhi", "Suryakanthi"),
        "official_agmarknet_names": ("Sunflower",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Kharif/Rabi",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Sunflower' with total=156,123 rows (sample=3,201 INR/qtl).",
    },
    "rapeseed": {
        "aliases": ("Rapeseed", "Toria", "Lahi"),
        "local_names": ("Toria", "Lahi"),
        "official_agmarknet_names": ("Toria",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Rabi",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed Brassica rapa oilseed 'Toria' (total=35,838 rows); mixed 'Raya' held for review.",
    },
    "safflower (kardi)": {
        "crop_id": "safflower_kardi",
        "local_names": ("Kardi", "Kusum", "Kusuma"),
        "official_agmarknet_names": ("Safflower",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Safflower' with total=49,956 rows.",
    },
    "niger seed (ramtil)": {
        "crop_id": "niger_seed_ramtil",
        "local_names": ("Ramtil", "Kalatil", "Valasulu"),
        "official_agmarknet_names": ("Niger Seed(Ramtil)",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Niger Seed(Ramtil)' with total=375 rows (sample=9,800 INR/qtl).",
    },
    "sweet potato": {
        "aliases": ("Sweet Potato", "Shakarkand", "Chilakada Dumpa"),
        "local_names": ("Shakarkand", "Ratalu", "Chilakada Dumpa"),
        "official_agmarknet_names": ("Sweet Potato",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Rabi",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Sweet Potato' with total=201,370 rows (sample=1,300 INR/qtl).",
    },
    "broccoli": {
        "aliases": ("Broccoli", "Brocoli"),
        "official_agmarknet_names": ("Brocoli",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Rabi",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed AGMARKNET spelling variant 'Brocoli' (total=4 rows).",
    },
    "fenugreek leaves (methi)": {
        "crop_id": "fenugreek_leaves_methi",
        "local_names": ("Methi Bhaji", "Hari Methi"),
        "official_agmarknet_names": ("Methi(Leaves)",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Methi(Leaves)' (total=221,251 rows), kept separate from spice seed 'Methi Seeds'.",
    },
    "ash gourd": {
        "aliases": ("Ash Gourd", "Ashgourd", "Petha", "Boodidha Gummadi"),
        "local_names": ("Petha", "Safed Kaddu", "Boodidha Gummadi"),
        "official_agmarknet_names": ("Ashgourd",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "All-Season",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Ashgourd' with total=377,964 rows.",
    },
    "sponge gourd": {
        "aliases": ("Sponge Gourd", "Gilki", "Nenua", "Neti Beerakaya"),
        "local_names": ("Gilki", "Nenua", "Ghosale"),
        "official_agmarknet_names": ("Sponge gourd",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Zaid/Kharif",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Sponge gourd' with total=148,801 rows, kept separate from Ridge Gourd (Tori).",
    },
    "pointed gourd (parwal)": {
        "crop_id": "pointed_gourd_parwal",
        "aliases": ("Pointed Gourd (Parwal)", "Parwal", "Parval", "Potol"),
        "local_names": ("Parwal", "Parval", "Potol"),
        "official_agmarknet_names": ("Pointed gourd (Parval)",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Zaid/Kharif",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Pointed gourd (Parval)' with total=251,237 rows.",
    },
    "cluster beans (guar phali)": {
        "crop_id": "cluster_beans_guar_phali",
        "aliases": ("Cluster Beans (Guar Phali)", "Cluster beans", "Gawar Phali", "Goruchikkudu"),
        "local_names": ("Gawar Phali", "Goruchikkudu"),
        "official_agmarknet_names": ("Cluster beans",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Kharif/Zaid",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed fresh vegetable pod 'Cluster beans' (312,770), separated from commercial seed 'Guar Seed(Cluster Beans Seed)'.",
    },
    "turnip": {
        "aliases": ("Turnip", "Shalgam"),
        "local_names": ("Shalgam",),
        "official_agmarknet_names": ("Turnip",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Rabi",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Turnip' with total=71,738 rows (sample=1,100 INR/qtl).",
    },
    "kohlrabi (knool khol)": {
        "crop_id": "kohlrabi_knool_khol",
        "aliases": ("Kohlrabi (Knool Khol)", "Kohlrabi", "Knool Khol", "Knol Khol", "Ganth Gobhi", "Navil Kosu"),
        "local_names": ("Ganth Gobhi", "Navil Kosu", "Nolkol"),
        "official_agmarknet_names": ("Knool Khol",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Rabi",
        "provenance": "Discovered via data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Knool Khol' (Brassica oleracea Gongylodes) with total=136,478 rows.",
    },
    "round gourd (tinda)": {
        "crop_id": "round_gourd_tinda",
        "aliases": ("Round Gourd (Tinda)", "Tinda", "Apple Gourd", "Dilpasand"),
        "local_names": ("Tinda", "Dilpasand"),
        "official_agmarknet_names": ("Tinda",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Zaid/Kharif",
        "provenance": "Discovered via data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed Praecitrullus fistulosus 'Tinda' with total=169,454 rows.",
    },
    "watermelon": {
        "aliases": ("Watermelon", "Water Melon", "Tarbooz", "Kalingad"),
        "local_names": ("Tarbooz", "Puchakaya"),
        "official_agmarknet_names": ("Water Melon",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Zaid",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Water Melon' with total=303,095 rows.",
    },
    "muskmelon": {
        "aliases": ("Muskmelon", "Karbuja", "Kharbuja", "Musk Melon"),
        "local_names": ("Kharbuja", "Karbuja"),
        "official_agmarknet_names": ("Karbuja(Musk Melon)",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Zaid",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Karbuja(Musk Melon)' with total=152,668 rows.",
    },
    "pomegranate": {
        "aliases": ("Pomegranate", "Anar", "Dalimb", "Danimma"),
        "local_names": ("Anar", "Dalimb", "Danimma"),
        "official_agmarknet_names": ("Pomegranate",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "All-Season",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Pomegranate' with total=619,744 rows (unit quarantine handles per-kg outliers).",
    },
    "guava": {
        "aliases": ("Guava", "Amrud", "Peru", "Jama"),
        "local_names": ("Amrud", "Peru", "Jama"),
        "official_agmarknet_names": ("Guava",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Winter/All-Season",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Guava' with total=374,266 rows.",
    },
    "grapes": {
        "aliases": ("Grapes", "Angoor", "Draksha"),
        "local_names": ("Angoor", "Draksha"),
        "official_agmarknet_names": ("Grapes",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Rabi/Spring",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Grapes' with total=395,678 rows.",
    },
    "pineapple": {
        "aliases": ("Pineapple", "Ananas"),
        "local_names": ("Ananas",),
        "official_agmarknet_names": ("Pineapple",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "All-Season",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Pineapple' with total=284,093 rows.",
    },
    "sweet lime (mosambi)": {
        "crop_id": "sweet_lime_mosambi",
        "aliases": ("Sweet Lime (Mosambi)", "Mosambi", "Mousambi", "Sweet Lime", "Bathayi"),
        "local_names": ("Mosambi", "Mousambi", "Bathayi", "Sathukudi"),
        "official_agmarknet_names": ("Mousambi(Sweet Lime)",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "All-Season",
        "provenance": "Discovered via data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed Citrus limetta 'Mousambi(Sweet Lime)' with total=580,423 rows.",
    },
    "amla (indian gooseberry)": {
        "crop_id": "amla_indian_gooseberry",
        "aliases": ("Amla (Indian Gooseberry)", "Amla", "Awla", "Nelli Kai", "Usirikaya"),
        "local_names": ("Amla", "Nelli Kai", "Usirikaya"),
        "official_agmarknet_names": ("Amla(Nelli Kai)",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Winter",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Amla(Nelli Kai)' with total=121,018 rows.",
    },
    "ber (indian jujube)": {
        "crop_id": "ber_indian_jujube",
        "aliases": ("Ber (Indian Jujube)", "Ber", "Borehannu", "Regu"),
        "local_names": ("Ber", "Borehannu", "Regu Pandu"),
        "official_agmarknet_names": ("Borehannu",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Winter",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed Kannada/AGMARKNET name 'Borehannu' (Ziziphus mauritiana) with total=1,120 rows.",
    },
    "jamun": {
        "aliases": ("Jamun", "Jambul", "Java Plum", "Neredu"),
        "local_names": ("Jamun", "Narale Hannu", "Neredu"),
        "official_agmarknet_names": ("Jamun(Narale Hannu)",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Kharif/Summer",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Jamun(Narale Hannu)' with total=13,112 rows.",
    },
    "jackfruit": {
        "aliases": ("Jackfruit", "Jack Fruit", "Kathal", "Phanas", "Panasa"),
        "local_names": ("Kathal", "Phanas", "Panasa"),
        "official_agmarknet_names": ("Jack Fruit",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Zaid/Kharif",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Jack Fruit' with total=65,416 rows.",
    },
    "fig": {
        "aliases": ("Fig", "Anjeer", "Anjura", "Athi"),
        "local_names": ("Anjeer", "Anjura"),
        "official_agmarknet_names": ("Fig(Anjura/Anjeer)",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Perennial",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Fig(Anjura/Anjeer)' with total=3,198 rows.",
    },
    "pear": {
        "aliases": ("Pear", "Nashpati", "Marasebu"),
        "local_names": ("Nashpati", "Marasebu"),
        "official_agmarknet_names": ("Pear(Marasebu)",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Summer/Autumn",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Pear(Marasebu)' with total=55,189 rows.",
    },
    "peach": {
        "aliases": ("Peach", "Aadoo"),
        "local_names": ("Aadoo",),
        "official_agmarknet_names": ("Peach",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Summer",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Peach' with total=18,411 rows.",
    },
    "plum": {
        "aliases": ("Plum", "Aloobukhara"),
        "local_names": ("Aloobukhara",),
        "official_agmarknet_names": ("Plum",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Summer",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Plum' with total=32,218 rows.",
    },
    "custard apple": {
        "aliases": ("Custard Apple", "Sharifa", "Sitaphal"),
        "local_names": ("Sharifa", "Sitaphal", "Seethapalam"),
        "official_agmarknet_names": ("Custard Apple (Sharifa)",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Kharif/Winter",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Custard Apple (Sharifa)' with total=11,015 rows (sample=5,000 INR/qtl).",
    },
    "lychee": {
        "aliases": ("Lychee", "Litchi"),
        "local_names": ("Litchi",),
        "official_agmarknet_names": ("Litchi",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Litchi' with total=23,250 rows (sample=5,000 INR/qtl).",
    },
    "cherry": {
        "aliases": ("Cherry", "Gillass"),
        "official_agmarknet_names": ("Cherry",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Summer",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Cherry' with total=6,730 rows (sample=7,500 INR/qtl).",
    },
    "black pepper": {
        "local_names": ("Kali Mirch", "Miriyalu", "Kurumulaku"),
        "official_agmarknet_names": ("Black pepper",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Black pepper' with total=98,700 rows (sample=80,000 INR/qtl).",
    },
    "cardamom": {
        "local_names": ("Elaichi", "Elakki", "Yalakulu"),
        "official_agmarknet_names": ("Cardamoms",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Cardamoms' with total=13,487 rows (high-value spice INR/qtl).",
    },
    "clove": {
        "aliases": ("Clove", "Cloves", "Laung", "Lavangam"),
        "local_names": ("Laung", "Lavangam"),
        "official_agmarknet_names": ("Cloves",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Perennial",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Cloves' with total=5,717 rows.",
    },
    "nutmeg": {
        "aliases": ("Nutmeg", "Jaiphal", "Jathikai"),
        "local_names": ("Jaiphal", "Jajikaya"),
        "official_agmarknet_names": ("Nutmeg",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Perennial",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Nutmeg' with total=9,551 rows.",
    },
    "fennel": {
        "aliases": ("Fennel", "Saunf", "Soanf", "Sompu"),
        "local_names": ("Saunf", "Soanf", "Sompu"),
        "official_agmarknet_names": ("Soanf",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Rabi",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed Foeniculum vulgare 'Soanf' with total=59,010 rows (sample=7,630 INR/qtl).",
    },
    "ajwain (carom seeds)": {
        "crop_id": "ajwain_carom_seeds",
        "aliases": ("Ajwain (Carom Seeds)", "Ajwain", "Ajwan", "Omam", "Vamu"),
        "local_names": ("Ajwain", "Vamu", "Omam"),
        "official_agmarknet_names": ("Ajwan",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Rabi",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed Trachyspermum ammi 'Ajwan' with total=55,770 rows (sample=7,605 INR/qtl).",
    },
    "tamarind": {
        "aliases": ("Tamarind", "Imli", "Chintapandu", "Puli"),
        "local_names": ("Imli", "Chintapandu", "Puli"),
        "official_agmarknet_names": ("Tamarind Fruit",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Winter/Spring",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Tamarind Fruit' (130,754 rows); byproduct 'Tamarind Seed' kept separate in review.",
    },
    "bay leaf": {
        "aliases": ("Bay Leaf", "Tejpatta", "Biryani Leaf"),
        "local_names": ("Tejpatta", "Bagharak"),
        "official_agmarknet_names": ("Bay leaf (Tejpatta)",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Perennial",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Bay leaf (Tejpatta)' with total=4,388 rows (sample=2,800 INR/qtl).",
    },
    "saffron": {
        "aliases": ("Saffron", "Kesar", "Kumkuma Puvvu"),
        "local_names": ("Kesar",),
        "official_agmarknet_names": ("Saffron",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Autumn",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Saffron' with total=213 rows (specialty Kashmir pricing unit review noted).",
    },
    "jute": {
        "local_names": ("Pat", "Paat", "San"),
        "official_agmarknet_names": ("Jute",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Jute' with total=128,124 rows (sample=6,200 INR/qtl on 20/07/2025).",
    },
    "sugarcane": {
        "local_names": ("Ganna", "Cheruku", "Karumbu"),
        "official_agmarknet_names": ("Sugarcane",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Sugarcane' with total=2,958 rows (INR/quintal FRP alignment).",
    },
    "tea": {
        "aliases": ("Tea", "Chai Patti"),
        "local_names": ("Chai", "Theyaku"),
        "official_agmarknet_names": ("Tea",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Perennial",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Tea' with total=9,056 rows (sample=7,100 INR/qtl).",
    },
    "coffee": {
        "aliases": ("Coffee", "Kapi"),
        "official_agmarknet_names": ("Coffee",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Perennial",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Coffee' with total=19,593 rows (sample=5,600 INR/qtl).",
    },
    "rubber": {
        "aliases": ("Rubber", "Natural Rubber"),
        "official_agmarknet_names": ("Rubber",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Perennial",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Rubber' with total=47,970 rows (sample=15,200 INR/qtl).",
    },
    "tobacco": {
        "aliases": ("Tobacco", "Tambaku", "Pogaku"),
        "local_names": ("Tambaku", "Pogaku"),
        "official_agmarknet_names": ("Tobacco",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Rabi",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Tobacco' with total=27,138 rows.",
    },
    "arecanut": {
        "aliases": ("Arecanut", "Betelnut", "Supari", "Adike"),
        "local_names": ("Supari", "Adike", "Vakka"),
        "official_agmarknet_names": ("Arecanut(Betelnut/Supari)",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Perennial",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Arecanut(Betelnut/Supari)' with total=407,328 rows (sample=16,500 INR/qtl).",
    },
    "cashew": {
        "aliases": ("Cashew", "Cashewnut", "Cashewnuts", "Kaju", "Jeedipappu"),
        "local_names": ("Kaju", "Jeedipappu"),
        "official_agmarknet_names": ("Cashewnuts",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Perennial",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Cashewnuts' with total=68,602 rows (sample=10,500 INR/qtl).",
    },
    "mint": {
        "aliases": ("Mint", "Pudina"),
        "local_names": ("Pudina",),
        "official_agmarknet_names": ("Mint(Pudina)",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "All-Season",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Mint(Pudina)' with total=192,070 rows (sample=2,300 INR/qtl).",
    },
    "colocasia (arbi)": {
        "crop_id": "colocasia_arbi",
        "aliases": ("Colocasia (Arbi)", "Colacasia", "Arbi", "Arvi", "Chama Dumpa"),
        "local_names": ("Arbi", "Arvi", "Chama Dumpa"),
        "official_agmarknet_names": ("Colacasia",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Kharif",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Colacasia' with total=361,579 rows (sample=2,200 INR/qtl).",
    },
    "yam": {
        "aliases": ("Yam", "Ratalu", "Dioscorea"),
        "local_names": ("Ratalu",),
        "official_agmarknet_names": ("Yam (Ratalu)",),
        "mapping_status": "verified",
        "mapping_confidence": "high",
        "season": "Kharif",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Confirmed 'Yam (Ratalu)' with total=74,498 rows (distinct from Elephant Foot Yam / Suran).",
    },
    # Explicitly retained in NEEDS_REVIEW due to unit / dry-vs-fresh ambiguity:
    "coconut": {
        "accepted_units": ("INR/1000 nuts", "INR/quintal"),
        "mapping_status": "needs_review",
        "mapping_confidence": "medium_review",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Held in NEEDS_REVIEW: total=520,977 rows use mixed units (INR/1000 nuts vs INR/qtl across states); dry Copra is verified separately.",
    },
    "ginger": {
        "mapping_status": "needs_review",
        "mapping_confidence": "medium_review",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Held in NEEDS_REVIEW: AGMARKNET separates 'Ginger(Green)' (1.03M) from 'Ginger(Dry)' with 4x-10x moisture price spread.",
    },
    "chili pepper": {
        "mapping_status": "needs_review",
        "mapping_confidence": "medium_review",
        "provenance": "data.gov.in AGMARKNET 35985678-0d79-46b4-9ed6-6f13308a1d24",
        "evidence_note": "Held in NEEDS_REVIEW: fresh 'Green Chilli' (2.32M) and dried spice 'Dry Chillies'/'Chili Red' (150k+) span incompatible price bands.",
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

                base_spec = CURATED_CROP_SPECS.get(raw_lower) or CURATED_CROP_SPECS.get(normalize_crop_token(display_name)) or {}
                override_spec = PHASE_3C9_EVIDENCE_RESOLUTIONS.get(raw_lower) or PHASE_3C9_EVIDENCE_RESOLUTIONS.get(normalize_crop_token(display_name)) or {}
                spec = {**base_spec, **override_spec}
                crop_id = spec.get("crop_id") or _slugify(display_name)
                if crop_id in self._crops_by_id:
                    self._duplicates_in_source.append(display_name)
                    continue

                aliases = tuple(dict.fromkeys((display_name, *spec.get("aliases", ()))))
                agm_names = tuple(spec.get("official_agmarknet_names", ()))
                status = spec.get("mapping_status", "unmapped")
                if status not in VALID_MAPPING_STATUSES:
                    status = "needs_review"

                classification = (
                    "VERIFIED_CROP"
                    if status == "verified"
                    else ("NEEDS_REVIEW" if status == "needs_review" else "UNKNOWN")
                )
                confidence = spec.get(
                    "mapping_confidence",
                    "high" if status == "verified" else ("medium_review" if status == "needs_review" else "unverified"),
                )
                default_unit = spec.get(
                    "price_unit",
                    "unknown" if status == "unmapped" else "INR/quintal",
                )
                accepted_units = tuple(spec.get("accepted_units", (default_unit,) if default_unit != "unknown" else ()))

                record = CanonicalCrop(
                    crop_id=crop_id,
                    display_name=display_name,
                    category=category,
                    aliases=aliases,
                    official_agmarknet_names=agm_names,
                    mapping_status=status,
                    season=spec.get("season", "Unknown"),
                    price_unit=default_unit,
                    local_names=tuple(spec.get("local_names", ())),
                    accepted_units=accepted_units,
                    mapping_confidence=confidence,
                    classification=classification,
                    provenance=spec.get("provenance", "AgroPulse-AI Curated Crop Taxonomy"),
                    evidence_note=spec.get(
                        "evidence_note",
                        "Confirmed AGMARKNET official string match"
                        if status == "verified"
                        else (
                            "Held in review pending unit or variety disambiguation"
                            if status == "needs_review"
                            else "Registered crop; no verified external AGMARKNET source string mapped yet"
                        ),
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
            return {
                "status": "unmapped",
                "classification": "UNKNOWN",
                "crop": None,
                "needs_review": True,
            }
        if norm in self._non_crop_index:
            nc = self._non_crop_index[norm]
            return {
                "status": "non_crop",
                "classification": "NON_CROP",
                "crop": None,
                "needs_review": False,
                "commodity_class": nc["commodity_class"],
                "category": nc["category"],
                "reason": nc["reason"],
            }
        if norm in self._ambiguous_index:
            return {
                "status": "needs_review",
                "classification": "NEEDS_REVIEW",
                "crop": None,
                "needs_review": True,
                "suggested_crop_id": self._ambiguous_index[norm].get("suggested_crop_id"),
                "reason": self._ambiguous_index[norm]["reason"],
            }
        crop_id = self._agmarknet_index.get(norm) or self._alias_index.get(norm)
        if not crop_id:
            return {
                "status": "unmapped",
                "classification": "UNKNOWN",
                "crop": None,
                "needs_review": True,
            }
        crop = self._crops_by_id[crop_id]
        classification = "VERIFIED_ALIAS" if crop.mapping_status == "verified" and norm in self._agmarknet_index else crop.classification
        return {
            "status": crop.mapping_status,
            "classification": classification,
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
