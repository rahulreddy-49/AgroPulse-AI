from dataclasses import dataclass, asdict
import json
from pathlib import Path
import re
from typing import Dict, List, Optional


REPO_ROOT = Path(__file__).resolve().parent.parent.parent
CROPS_JSON_PATH = REPO_ROOT / "frontend" / "src" / "data" / "crops.json"

VALID_MAPPING_STATUSES = {"verified", "needs_review", "unmapped"}


def _slugify(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "_", value.strip().lower()).strip("_")
    return cleaned


def normalize_crop_token(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "").strip().lower())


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


# Curated domain metadata anchored to verified Indian AGMARKNET naming conventions.
# Any crop absent here or with uncertain mapping is flagged `needs_review` / `unmapped` rather than guessed.
CURATED_CROP_SPECS: Dict[str, dict] = {
    "rice": {
        "aliases": ("Rice", "Paddy", "Dhan"),
        "official_agmarknet_names": ("Rice", "Paddy(Dhan)(Common)", "Paddy(Dhan)(Basmati)"),
        "mapping_status": "verified",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    "wheat": {
        "aliases": ("Wheat",),
        "official_agmarknet_names": ("Wheat",),
        "mapping_status": "verified",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "maize": {
        "aliases": ("Maize", "Corn"),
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
        "mapping_status": "needs_review",
        "season": "Kharif/Rabi",
        "price_unit": "INR/quintal",
    },
    "pearl millet": {
        "aliases": ("Pearl Millet", "Bajra"),
        "official_agmarknet_names": ("Bajra(Pearl Millet/Cumbu)",),
        "mapping_status": "needs_review",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    "finger millet": {
        "aliases": ("Finger Millet", "Ragi"),
        "official_agmarknet_names": ("Ragi (Finger Millet)",),
        "mapping_status": "needs_review",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    "soybean": {
        "aliases": ("Soybean", "Soyabean"),
        "official_agmarknet_names": ("Soyabean", "Soybean"),
        "mapping_status": "verified",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    "groundnut": {
        "aliases": ("Groundnut", "Peanut"),
        "official_agmarknet_names": ("Groundnut",),
        "mapping_status": "verified",
        "season": "Kharif/Rabi",
        "price_unit": "INR/quintal",
    },
    "mustard": {
        "aliases": ("Mustard", "Mustard Seed", "Rapeseed & Mustard"),
        "official_agmarknet_names": ("Mustard",),
        "mapping_status": "verified",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "cotton": {
        "aliases": ("Cotton", "Kapas"),
        "official_agmarknet_names": ("Cotton",),
        "mapping_status": "verified",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    "sugarcane": {
        "aliases": ("Sugarcane",),
        "official_agmarknet_names": ("Sugarcane",),
        "mapping_status": "needs_review",  # FRP often quoted per quintal or tonne depending on state reporting
        "season": "Perennial",
        "price_unit": "INR/quintal",
    },
    "chickpea (chana)": {
        "crop_id": "chickpea_chana",
        "aliases": ("Chickpea (Chana)", "Chickpea", "Chana", "Bengal Gram"),
        "official_agmarknet_names": ("Bengal Gram(Gram)(Whole)",),
        "mapping_status": "verified",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "pigeonpea (tur)": {
        "crop_id": "pigeonpea_tur",
        "aliases": ("Pigeonpea (Tur)", "Pigeonpea", "Tur", "Arhar", "Red Gram"),
        "official_agmarknet_names": ("Arhar (Tur/Red Gram)(Whole)",),
        "mapping_status": "verified",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    "lentil (masoor)": {
        "crop_id": "lentil_masoor",
        "aliases": ("Lentil (Masoor)", "Lentil", "Masoor", "Masur"),
        "official_agmarknet_names": ("Lentil (Masur)(Whole)",),
        "mapping_status": "verified",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "green gram (moong)": {
        "crop_id": "green_gram_moong",
        "aliases": ("Green Gram (Moong)", "Green Gram", "Moong", "Mung Bean"),
        "official_agmarknet_names": ("Green Gram (Moong)(Whole)",),
        "mapping_status": "verified",
        "season": "Kharif/Zaid",
        "price_unit": "INR/quintal",
    },
    "black gram (urad)": {
        "crop_id": "black_gram_urad",
        "aliases": ("Black Gram (Urad)", "Black Gram", "Urad", "Urd"),
        "official_agmarknet_names": ("Black Gram (Urd Beans)(Whole)",),
        "mapping_status": "verified",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    "potato": {
        "aliases": ("Potato",),
        "official_agmarknet_names": ("Potato",),
        "mapping_status": "verified",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "onion": {
        "aliases": ("Onion",),
        "official_agmarknet_names": ("Onion",),
        "mapping_status": "verified",
        "season": "Rabi/Kharif",
        "price_unit": "INR/quintal",
    },
    "tomato": {
        "aliases": ("Tomato",),
        "official_agmarknet_names": ("Tomato",),
        "mapping_status": "verified",
        "season": "All-Season",
        "price_unit": "INR/quintal",
    },
    "garlic": {
        "aliases": ("Garlic",),
        "official_agmarknet_names": ("Garlic",),
        "mapping_status": "verified",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "turmeric": {
        "aliases": ("Turmeric", "Haldi"),
        "official_agmarknet_names": ("Turmeric",),
        "mapping_status": "verified",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    "ginger": {
        "aliases": ("Ginger",),
        "official_agmarknet_names": ("Ginger(Green)", "Ginger(Dry)"),
        "mapping_status": "needs_review",
        "season": "Kharif",
        "price_unit": "INR/quintal",
    },
    "cumin": {
        "aliases": ("Cumin", "Jeera"),
        "official_agmarknet_names": ("Cummin Seed(Jeera)",),
        "mapping_status": "needs_review",
        "season": "Rabi",
        "price_unit": "INR/quintal",
    },
    "chili pepper": {
        "aliases": ("Chili Pepper", "Chilli", "Chillies"),
        "official_agmarknet_names": ("Chillies (Red)", "Green Chilli"),
        "mapping_status": "needs_review",
        "season": "Kharif/Rabi",
        "price_unit": "INR/quintal",
    },
    "black pepper": {
        "aliases": ("Black Pepper",),
        "official_agmarknet_names": ("Black Pepper",),
        "mapping_status": "needs_review",
        "season": "Perennial",
        "price_unit": "INR/quintal",
    },
    "cardamom": {
        "aliases": ("Cardamom",),
        "official_agmarknet_names": ("Cardamoms",),
        "mapping_status": "needs_review",
        "season": "Perennial",
        "price_unit": "INR/quintal",
    },
    "apple": {
        "aliases": ("Apple",),
        "official_agmarknet_names": ("Apple",),
        "mapping_status": "verified",
        "season": "Perennial",
        "price_unit": "INR/quintal",
    },
    "banana": {
        "aliases": ("Banana",),
        "official_agmarknet_names": ("Banana",),
        "mapping_status": "verified",
        "season": "All-Season",
        "price_unit": "INR/quintal",
    },
    "mango": {
        "aliases": ("Mango",),
        "official_agmarknet_names": ("Mango",),
        "mapping_status": "verified",
        "season": "Zaid",
        "price_unit": "INR/quintal",
    },
    "orange": {
        "aliases": ("Orange",),
        "official_agmarknet_names": ("Orange",),
        "mapping_status": "verified",
        "season": "Winter",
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
        self._duplicates_in_source: List[str] = []
        self._load()

    def _load(self) -> None:
        raw = json.loads(self.crops_json_path.read_text(encoding="utf-8"))
        seen_names: set[str] = set()

        for category, items in raw.items():
            for display_name in items:
                norm = normalize_crop_token(display_name)
                if norm in seen_names:
                    self._duplicates_in_source.append(display_name)
                    continue
                seen_names.add(norm)

                spec = CURATED_CROP_SPECS.get(norm, {})
                crop_id = spec.get("crop_id") or _slugify(display_name)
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
                for alias in aliases:
                    self._alias_index[normalize_crop_token(alias)] = crop_id
                for agm in agm_names:
                    self._agmarknet_index[normalize_crop_token(agm)] = crop_id

    def get_all_crops(self) -> List[CanonicalCrop]:
        return list(self._crops_by_id.values())

    def get_crop(self, crop_id: str) -> Optional[CanonicalCrop]:
        return self._crops_by_id.get(crop_id)

    def resolve_crop(self, query: str) -> Optional[CanonicalCrop]:
        norm = normalize_crop_token(query)
        if not norm:
            return None
        crop_id = self._alias_index.get(norm) or self._agmarknet_index.get(norm)
        if crop_id:
            return self._crops_by_id.get(crop_id)
        return None

    def resolve_agmarknet_commodity(self, raw_commodity: str) -> dict:
        norm = normalize_crop_token(raw_commodity)
        if not norm:
            return {"status": "unmapped", "crop": None, "needs_review": True}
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
            "source_duplicates_detected": list(self._duplicates_in_source),
            "verified_mappings": sum(1 for c in crops if c.mapping_status == "verified"),
            "needs_review_mappings": sum(1 for c in crops if c.mapping_status == "needs_review"),
            "unmapped_crops": sum(1 for c in crops if c.mapping_status == "unmapped"),
        }


crop_registry = CropRegistry()

