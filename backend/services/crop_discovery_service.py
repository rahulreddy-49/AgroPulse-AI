from datetime import datetime, timezone
from typing import Dict, List, Optional, Sequence, Tuple

from services.crop_registry import CropRegistry, crop_registry, normalize_crop_token
from services.geo_and_crop_store import GeoAndCropStore
from services.market_repository import MarketRepository


class CropDiscoveryService:
    """
    Repeatable agricultural commodity discovery and review-queue builder.
    Scans raw commodity labels from SQLite observations, audits, or external feeds,
    normalizes punctuation/whitespace safely, compares against all registered canonical crops
    without forcing ambiguous matches, detects duplicate variants, and maintains an auditable
    review queue in SQLite. Never auto-promotes unverified commodities.
    """

    def __init__(
        self,
        *,
        store: Optional[GeoAndCropStore] = None,
        repository: Optional[MarketRepository] = None,
        crops: Optional[CropRegistry] = None,
    ):
        self.repository = repository or MarketRepository()
        self.store = store or GeoAndCropStore(db_path=self.repository.db_path)
        self.crops = crops or crop_registry

    def sync_catalog_to_store(self) -> int:
        """Persist all canonical crops with full metadata and evidence into SQLite crop_registry_catalog."""
        rows: List[dict] = []
        for crop in self.crops.get_all_crops():
            rows.append(
                {
                    "crop_id": crop.crop_id,
                    "display_name": crop.display_name,
                    "category": crop.category,
                    "aliases": list(crop.aliases),
                    "local_names": list(crop.local_names),
                    "official_agmarknet_names": list(crop.official_agmarknet_names),
                    "accepted_units": list(crop.accepted_units),
                    "price_unit": crop.price_unit,
                    "season": crop.season,
                    "mapping_confidence": crop.mapping_confidence,
                    "mapping_status": crop.mapping_status,
                    "classification": crop.classification,
                    "provenance": crop.provenance,
                    "evidence_note": crop.evidence_note,
                }
            )
        return self.store.upsert_crop_catalog_batch(rows)

    def discover_from_records(
        self,
        raw_commodities: Sequence[Tuple[str, int]],
        *,
        source_name: str = "AGMARKNET SQLite Inventory",
        discovered_date: Optional[str] = None,
        persist: bool = True,
    ) -> dict:
        """
        Inspect (raw_commodity_name, count) pairs, classify every item, detect normalized
        duplicates, and build the review queue without modifying verified canonical mappings.
        """
        dt_str = discovered_date or datetime.now(timezone.utc).date().isoformat()
        by_norm: Dict[str, dict] = {}
        raw_variants_by_norm: Dict[str, set[str]] = {}

        for raw_name, count in raw_commodities:
            cleaned_raw = " ".join(str(raw_name or "").split())
            if not cleaned_raw:
                continue
            norm = normalize_crop_token(cleaned_raw)
            raw_variants_by_norm.setdefault(norm, set()).add(cleaned_raw)

            existing_entry = by_norm.get(norm)
            if existing_entry is None:
                res = self.crops.resolve_agmarknet_commodity(cleaned_raw)
                crop_obj = res.get("crop")
                classification = str(res.get("classification") or "UNKNOWN")
                if classification == "UNKNOWN" and res.get("status") == "unmapped":
                    # Distinguish known registered crops without AGMARKNET string vs brand-new unknown strings
                    by_alias = self.crops.resolve_crop(cleaned_raw)
                    if by_alias is not None:
                        crop_obj = by_alias
                        classification = "NEEDS_REVIEW"

                suggested_cid = (
                    crop_obj.crop_id
                    if crop_obj is not None
                    else res.get("suggested_crop_id")
                )
                confidence = (
                    crop_obj.mapping_confidence
                    if (crop_obj is not None and res.get("status") == "verified")
                    else ("medium_review" if classification == "NEEDS_REVIEW" else "unverified")
                )
                resolution_status = (
                    "RESOLVED"
                    if classification in {"VERIFIED_CROP", "VERIFIED_ALIAS", "NON_CROP"}
                    else "NEEDS_REVIEW"
                )
                evidence = (
                    res.get("reason")
                    or (crop_obj.evidence_note if crop_obj is not None else "Newly discovered unmapped commodity; held in review queue (never auto-promoted).")
                )
                by_norm[norm] = {
                    "raw_commodity_norm": norm,
                    "raw_commodity": cleaned_raw,
                    "discovered_from": source_name,
                    "discovered_date": dt_str,
                    "sample_count": int(count),
                    "classification": classification,
                    "suggested_crop_id": suggested_cid,
                    "mapping_confidence": confidence,
                    "resolution_status": resolution_status,
                    "evidence_note": evidence,
                    "raw_variants": [],
                }
            else:
                existing_entry["sample_count"] += int(count)

        duplicate_groups: List[dict] = []
        items: List[dict] = []
        for norm, entry in sorted(by_norm.items(), key=lambda kv: (-kv[1]["sample_count"], kv[0])):
            variants = sorted(raw_variants_by_norm.get(norm, set()))
            entry["raw_variants"] = variants
            if len(variants) > 1:
                duplicate_groups.append(
                    {"normalized_token": norm, "raw_variants": variants}
                )
            items.append(entry)

        if persist and items:
            self.store.upsert_discovery_queue(items)

        class_counts: Dict[str, int] = {}
        for it in items:
            cl = it["classification"]
            class_counts[cl] = class_counts.get(cl, 0) + 1

        review_queue = [it for it in items if it["resolution_status"] == "NEEDS_REVIEW"]
        return {
            "source": source_name,
            "discovered_date": dt_str,
            "total_unique_normalized_commodities": len(items),
            "classification_counts": class_counts,
            "duplicate_variant_groups": duplicate_groups,
            "review_queue_count": len(review_queue),
            "review_queue": review_queue,
            "all_discovered": items,
        }

    def scan_sqlite_commodities(self, *, persist: bool = True) -> dict:
        """Scan all distinct commodities across observations, quarantine, and rejection tables."""
        with self.repository._connect() as conn:
            rows = conn.execute(
                """
                SELECT commodity, SUM(cnt) AS total_cnt
                FROM (
                    SELECT commodity, COUNT(*) AS cnt FROM market_observations GROUP BY commodity
                    UNION ALL
                    SELECT commodity, COUNT(*) AS cnt FROM quarantined_records GROUP BY commodity
                    UNION ALL
                    SELECT commodity, COUNT(*) AS cnt FROM rejected_records WHERE commodity IS NOT NULL GROUP BY commodity
                )
                GROUP BY commodity
                ORDER BY total_cnt DESC
                """
            ).fetchall()
        pairs = [(str(r["commodity"]), int(r["total_cnt"])) for r in rows if r["commodity"]]
        return self.discover_from_records(
            pairs,
            source_name="SQLite curated + audit tables",
            persist=persist,
        )

