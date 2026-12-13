import asyncio
from dataclasses import dataclass, asdict
from datetime import date, datetime, timezone
import json
from typing import Any, Dict, List, Optional, Sequence, Tuple

import httpx

from services.crop_registry import CanonicalCrop, CropRegistry, crop_registry
from services.market_ingest_service import (
    DATA_GOV_RESOURCE_HISTORICAL,
    MAX_PAGE_LIMIT,
    MarketIngestService,
    build_partition_key,
)
from services.market_repository import MarketRepository
from services.universal_crop_coverage import (
    PRIORITY_A_CROP_IDS,
    PRIORITY_C_CROP_IDS,
    UniversalCropCoverageService,
)


HARD_MAX_NEW_INSERTS = 5000
HARD_MAX_PARTITIONS_PER_PLAN = 200
HARD_MAX_INSERTS_PER_CROP = 400
HARD_MAX_WHEAT_INSERTS = 300
DEFAULT_PRIORITY_A_TARGET = 350
DEFAULT_PRIORITY_B_TARGET = 200


@dataclass(frozen=True)
class PlannedPartition:
    priority: int
    tier_label: str
    canonical_crop_id: str
    commodity: str
    state: str
    arrival_date: str  # ISO YYYY-MM-DD
    partition_key: str
    reason: str
    resume_offset: int = 0
    per_partition_max_records: int = 100
    per_partition_max_pages: int = 1

    def to_dict(self) -> dict:
        return asdict(self)


# Verified state/season targets paired dynamically with CropRegistry canonical crops.
# Any verified canonical crop not listed here automatically falls back to GENERAL_DEFAULT_STATES.
GENERAL_DEFAULT_STATES: Tuple[str, ...] = ("Maharashtra", "Madhya Pradesh", "Uttar Pradesh")
DEFAULT_MULTI_YEAR_MONTHS: Tuple[str, ...] = (
    "2024-06", "2024-11",
    "2025-01", "2025-03", "2025-07", "2025-11",
    "2026-01", "2026-03", "2026-05", "2026-08", "2026-10", "2026-11",
)
DEFAULT_SAMPLE_DAYS: Tuple[int, ...] = (6, 15, 22, 11, 25)

CROP_STATE_HINTS: Dict[str, Tuple[str, ...]] = {
    "pigeonpea_tur": ("Maharashtra", "Madhya Pradesh", "Karnataka", "Telangana", "Gujarat"),
    "groundnut": ("Gujarat", "Rajasthan", "Madhya Pradesh", "Karnataka"),
    "green_gram_moong": ("Rajasthan", "Maharashtra", "Madhya Pradesh", "Karnataka"),
    "soybean": ("Madhya Pradesh", "Maharashtra", "Rajasthan", "Karnataka"),
    "rice": ("Uttar Pradesh", "Telangana", "Punjab", "West Bengal"),
    "maize": ("Madhya Pradesh", "Maharashtra", "Karnataka"),
    "potato": ("Uttar Pradesh", "West Bengal", "Maharashtra", "Punjab"),
    "turmeric": ("Maharashtra", "Telangana", "Tamil Nadu"),
    "radish": ("Uttar Pradesh", "Maharashtra", "Odisha", "Haryana"),
    "chickpea_chana": ("Madhya Pradesh", "Maharashtra", "Rajasthan"),
    "cassava": ("Tamil Nadu", "Keralam"),
    "wheat": ("Punjab", "Madhya Pradesh", "Maharashtra", "Uttar Pradesh"),
    "mustard": ("Rajasthan", "Uttar Pradesh", "Madhya Pradesh"),
    "lentil_masoor": ("Madhya Pradesh", "Uttar Pradesh"),
    "black_gram_urad": ("Madhya Pradesh", "Uttar Pradesh", "Maharashtra"),
    "onion": ("Maharashtra", "Madhya Pradesh", "Karnataka"),
    "tomato": ("Maharashtra", "Karnataka", "Uttar Pradesh"),
    "okra": ("Maharashtra", "Uttar Pradesh", "Gujarat"),
    "eggplant": ("Maharashtra", "Uttar Pradesh", "West Bengal"),
    "cauliflower": ("Uttar Pradesh", "Maharashtra"),
    "bottle_gourd": ("Uttar Pradesh", "Maharashtra"),
    "papaya": ("Maharashtra", "Uttar Pradesh", "Gujarat"),
    "pumpkin": ("Uttar Pradesh", "Maharashtra", "West Bengal"),
    "ridge_gourd": ("Maharashtra", "Telangana"),
    "ivy_gourd_tindora": ("Tamil Nadu", "Karnataka"),
    "banana": ("Maharashtra", "Keralam", "Tamil Nadu"),
    "cotton": ("Gujarat", "Maharashtra", "Telangana"),
    "guar_seed": ("Rajasthan", "Gujarat"),
    "garlic": ("Madhya Pradesh", "Rajasthan"),
    "cumin": ("Gujarat", "Rajasthan"),
    "lemon": ("Maharashtra", "Gujarat"),
    "carrot": ("Uttar Pradesh", "Maharashtra"),
    "cabbage": ("Maharashtra", "Uttar Pradesh", "West Bengal"),
}

CROP_MONTH_HINTS: Dict[str, Tuple[str, ...]] = {
    "wheat": ("2024-06", "2025-01", "2025-07", "2025-09", "2026-02", "2026-04"),
}


def _pick_weekday_iso(ym: str, day_num: int, max_date: date) -> Optional[str]:
    yr, mo = (int(x) for x in ym.split("-"))
    for delta in (0, 1, -1, 2, -2):
        d = day_num + delta
        if not (1 <= d <= 28):
            continue
        cand = date(yr, mo, d)
        if cand > max_date:
            continue
        if cand.weekday() == 6:  # Avoid Sundays when most APMCs are closed
            continue
        return cand.isoformat()
    return None


class BudgetCoordinator:
    """
    Async-safe insertion and partition quota governor.
    Enforces strict global (<= 5000) and per-crop (<= 400, Wheat <= 300) ceilings
    before and at each insertion boundary, and logs dynamic quota redistributions.
    """

    def __init__(
        self,
        *,
        global_max_inserts: int = HARD_MAX_NEW_INSERTS,
        global_max_partitions: int = HARD_MAX_PARTITIONS_PER_PLAN,
        default_crop_cap: int = HARD_MAX_INSERTS_PER_CROP,
        wheat_cap: int = HARD_MAX_WHEAT_INSERTS,
        crop_targets: Optional[Dict[str, int]] = None,
    ):
        self._lock = asyncio.Lock()
        self.global_max_inserts = max(1, min(int(global_max_inserts), HARD_MAX_NEW_INSERTS))
        self.global_max_partitions = max(1, min(int(global_max_partitions), HARD_MAX_PARTITIONS_PER_PLAN))
        self.default_crop_cap = max(1, min(int(default_crop_cap), HARD_MAX_INSERTS_PER_CROP))
        self.wheat_cap = max(1, min(int(wheat_cap), HARD_MAX_WHEAT_INSERTS))

        self.global_inserted = 0
        self.partitions_attempted = 0
        self.crop_inserted: Dict[str, int] = {}
        self.crop_targets: Dict[str, int] = dict(crop_targets or {})
        self.exhausted_crops: set[str] = set()
        self.redistribution_log: List[dict] = []

    def crop_hard_cap(self, crop_id: str) -> int:
        if crop_id == "wheat":
            return min(self.wheat_cap, self.default_crop_cap)
        return self.default_crop_cap

    def crop_remaining(self, crop_id: str) -> int:
        cap = self.crop_hard_cap(crop_id)
        used = self.crop_inserted.get(crop_id, 0)
        return max(0, min(cap - used, self.global_max_inserts - self.global_inserted))

    def global_remaining(self) -> int:
        return max(0, self.global_max_inserts - self.global_inserted)

    def can_attempt_partition(self, crop_id: str) -> bool:
        return (
            self.partitions_attempted < self.global_max_partitions
            and self.global_remaining() > 0
            and self.crop_remaining(crop_id) > 0
        )

    def snapshot(self) -> dict:
        return {
            "global_max_inserts": self.global_max_inserts,
            "global_inserted": self.global_inserted,
            "global_remaining": self.global_remaining(),
            "global_max_partitions": self.global_max_partitions,
            "partitions_attempted": self.partitions_attempted,
            "default_crop_cap": self.default_crop_cap,
            "wheat_cap": self.wheat_cap,
            "crop_inserted": dict(sorted(self.crop_inserted.items(), key=lambda x: (-x[1], x[0]))),
            "crop_targets": dict(self.crop_targets),
            "exhausted_crops": sorted(self.exhausted_crops),
            "redistribution_log": list(self.redistribution_log),
        }

    def record_crop_exhausted(self, crop_id: str, reason: str) -> None:
        if crop_id in self.exhausted_crops:
            return
        self.exhausted_crops.add(crop_id)
        target = self.crop_targets.get(crop_id, self.crop_hard_cap(crop_id))
        used = self.crop_inserted.get(crop_id, 0)
        unused = max(0, target - used)
        if unused > 0:
            self.redistribution_log.append(
                {
                    "crop_id": crop_id,
                    "initial_target": target,
                    "inserted": used,
                    "returned_to_pool": unused,
                    "reason": reason,
                }
            )

    async def execute_partition_guarded(
        self,
        *,
        svc: MarketIngestService,
        crop_id: str,
        **partition_kwargs: Any,
    ) -> dict:
        """
        Execute one partition strictly inside an async lock for quota reservation + reconciliation,
        passing the exact remaining insert ceiling to the repository insertion boundary.
        """
        async with self._lock:
            if not self.can_attempt_partition(crop_id):
                return {
                    "partition_key": build_partition_key(
                        partition_kwargs.get("resource_id", DATA_GOV_RESOURCE_HISTORICAL),
                        date_str=partition_kwargs["date_str"],
                        state=partition_kwargs.get("state", ""),
                        commodity=partition_kwargs.get("commodity", ""),
                    ),
                    "resource_id": partition_kwargs.get("resource_id", DATA_GOV_RESOURCE_HISTORICAL),
                    "date": partition_kwargs["date_str"],
                    "state": partition_kwargs.get("state", ""),
                    "commodity": partition_kwargs.get("commodity", ""),
                    "status": "skipped_budget",
                    "fetch_status": "budget_exhausted",
                    "skipped": True,
                    "fetched": 0,
                    "inserted": 0,
                    "duplicates": 0,
                    "quarantined": 0,
                    "rejected": 0,
                    "warnings": 0,
                    "budget_stopped": True,
                    "budget_stop_reason": "coordinator_limit_reached",
                }
            allowed_inserts = self.crop_remaining(crop_id)
            per_crop_caps = {crop_id: allowed_inserts}
            self.partitions_attempted += 1

            p_res = await svc.execute_partition_checkpointed(
                max_new_inserts=allowed_inserts,
                per_crop_remaining=per_crop_caps,
                **partition_kwargs,
            )

            ins = int(p_res.get("inserted") or 0)
            self.global_inserted += ins
            self.crop_inserted[crop_id] = self.crop_inserted.get(crop_id, 0) + ins
            for cid_k, c_ins in (p_res.get("inserted_by_crop") or {}).items():
                if cid_k != crop_id:
                    self.crop_inserted[cid_k] = self.crop_inserted.get(cid_k, 0) + int(c_ins)
            return p_res


def _build_dynamic_crop_specs(crops: CropRegistry) -> List[dict]:
    """
    Build balanced expansion specifications dynamically from ALL verified canonical crops
    in CropRegistry rather than maintaining an exclusive hardcoded list.
    """
    specs: List[dict] = []
    priority_a_set = set(PRIORITY_A_CROP_IDS)
    priority_c_set = set(PRIORITY_C_CROP_IDS)
    priority_a_order = {cid: idx for idx, cid in enumerate(PRIORITY_A_CROP_IDS)}

    for crop in crops.get_all_crops():
        if crop.mapping_status != "verified" or not crop.official_agmarknet_names:
            continue
        cid = crop.crop_id
        if cid in priority_a_set:
            priority = 1
            tier_label = "priority_A_exploratory"
            target_quota = DEFAULT_PRIORITY_A_TARGET
            part_cap = 11
            sort_order = priority_a_order[cid]
        elif cid in priority_c_set:
            priority = 3
            tier_label = "priority_C_wheat"
            target_quota = HARD_MAX_WHEAT_INSERTS
            part_cap = 4
            sort_order = 0
        else:
            priority = 2
            tier_label = "priority_B_verified"
            target_quota = DEFAULT_PRIORITY_B_TARGET
            part_cap = 3
            sort_order = 100

        # Query confirmed official AGMARKNET commodity labels (limit <= 2 primary labels per crop)
        commodities = tuple(crop.official_agmarknet_names[:2])
        states = CROP_STATE_HINTS.get(cid, GENERAL_DEFAULT_STATES)
        months = CROP_MONTH_HINTS.get(cid, DEFAULT_MULTI_YEAR_MONTHS)
        specs.append(
            {
                "priority": priority,
                "sort_order": sort_order,
                "tier_label": tier_label,
                "crop_id": cid,
                "display_name": crop.display_name,
                "category": crop.category,
                "commodities": commodities,
                "commodity": commodities[0],
                "states": states,
                "target_months": months,
                "sample_days": DEFAULT_SAMPLE_DAYS,
                "per_partition_max_records": 100,
                "per_partition_max_pages": 1 if priority != 1 else 2,
                "plan_partition_cap": part_cap,
                "target_new_inserts": target_quota,
            }
        )

    specs.sort(key=lambda s: (s["priority"], s["sort_order"], s["crop_id"]))
    return specs


class MarketExpansionPlanner:
    """
    Universal, coverage-driven multi-crop historical AGMARKNET planner and resumable engine.
    Dynamically reads ALL canonical crops from CropRegistry, accounts for all 195+ crops via
    UniversalCropCoverageService, prevents Wheat starvation, enforces per-crop and global insert
    quotas at the insertion boundary, and logs adaptive redistributions cleanly.
    """

    def __init__(
        self,
        repository: Optional[MarketRepository] = None,
        *,
        crops: CropRegistry = crop_registry,
    ):
        self.repository = repository or MarketRepository()
        self.crops = crops
        self.universal_service = UniversalCropCoverageService(
            repository=self.repository,
            crops=self.crops,
        )

    def get_dynamic_crop_specs(self) -> List[dict]:
        return _build_dynamic_crop_specs(self.crops)

    def analyze_coverage_gaps(self) -> dict:
        """Inspect current SQLite coverage by crop, month, state, and multi-date mandi pairs dynamically."""
        universal = self.universal_service.build_matrix()
        by_id = {c["crop_id"]: c for c in universal["crops"]}

        with self.repository._connect() as conn:
            obs_rows = conn.execute(
                """
                SELECT arrival_date, canonical_crop_id
                FROM market_observations
                WHERE verification_status = 'verified_official'
                  AND canonical_crop_id IS NOT NULL
                """
            ).fetchall()

        crop_months: Dict[str, set[str]] = {}
        for r in obs_rows:
            crop_months.setdefault(str(r["canonical_crop_id"]), set()).add(str(r["arrival_date"])[:7])

        gap_summary: List[dict] = []
        for spec in self.get_dynamic_crop_specs():
            cid = spec["crop_id"]
            u_row = by_id.get(cid, {})
            covered_m = crop_months.get(cid, set())
            missing_m = [m for m in spec["target_months"] if m not in covered_m]
            gap_summary.append(
                {
                    "priority": spec["priority"],
                    "tier_label": spec["tier_label"],
                    "crop_id": cid,
                    "display_name": spec["display_name"],
                    "commodity": spec["commodity"],
                    "commodities": list(spec["commodities"]),
                    "current_observations": u_row.get("total_observations", 0),
                    "current_distinct_dates": u_row.get("distinct_dates", 0),
                    "current_months": sorted(covered_m),
                    "missing_target_months": missing_m,
                    "longitudinal_pairs_ge5_dates": u_row.get("longitudinal_pairs_ge5_dates", 0),
                    "ml_readiness": u_row.get("ml_readiness", "NOT_READY"),
                }
            )

        return {
            "total_verified_crop_rows": sum(c["total_observations"] for c in universal["crops"]),
            "total_canonical_crops": universal["total_canonical_crops"],
            "distinct_crops_with_data": universal["crops_with_observations"],
            "priority_gaps": gap_summary,
        }

    def build_plan(
        self,
        *,
        resource_id: str = DATA_GOV_RESOURCE_HISTORICAL,
        max_partitions: int = HARD_MAX_PARTITIONS_PER_PLAN,
        reference_date: Optional[date] = None,
        priorities: Optional[Sequence[int]] = None,
        include_resumable: bool = True,
        min_existing_rows_skip: int = 5,
    ) -> dict:
        """
        Build a deterministic, balanced round-robin multi-crop collection plan driven by CropRegistry.
        """
        ref_d = reference_date or datetime.now(timezone.utc).date()
        bounded_max_parts = max(1, min(int(max_partitions), HARD_MAX_PARTITIONS_PER_PLAN))
        allowed_priorities = set(priorities) if priorities else {1, 2, 3}

        gaps = self.analyze_coverage_gaps()
        crop_months_map = {g["crop_id"]: set(g["current_months"]) for g in gaps["priority_gaps"]}
        crop_obs_map = {g["crop_id"]: int(g["current_observations"]) for g in gaps["priority_gaps"]}
        existing_partitions = {
            p["partition_key"]: p for p in self.repository.list_partitions(source_dataset_id=resource_id)
        }
        existing_observed = self.repository.get_existing_partition_keys_observed()

        planned: List[PlannedPartition] = []
        planned_keys: set[str] = set()
        skipped_completed: List[str] = []
        skipped_already_covered: List[str] = []

        # Build candidate queues per crop inside each priority bucket for round-robin balancing
        all_specs = self.get_dynamic_crop_specs()
        spec_by_id = {s["crop_id"]: s for s in all_specs}

        # Sort Priority B dynamically by fewest existing observations so neglected verified crops advance first
        def _spec_sort_key(s: dict) -> tuple:
            if s["priority"] == 2:
                return (s["priority"], crop_obs_map.get(s["crop_id"], 0), s["crop_id"])
            return (s["priority"], s["sort_order"], s["crop_id"])

        ordered_specs = sorted(
            [s for s in all_specs if s["priority"] in allowed_priorities],
            key=_spec_sort_key,
        )

        # 1. Queue resumable partial/failed partitions per priority tier (excluding completed/unmapped)
        resumable_items: List[PlannedPartition] = []
        if include_resumable:
            for pkey, part in existing_partitions.items():
                if part.get("status") not in {"partial", "failed"}:
                    continue
                d_from = part.get("date_from")
                d_to = part.get("date_to")
                st_f = str(part.get("state_filter") or "")
                cm_f = str(part.get("commodity_filter") or "")
                if not d_from or d_from != d_to or not st_f or not cm_f:
                    continue
                resolved = self.crops.resolve_agmarknet_commodity(cm_f)
                c_obj = resolved.get("crop")
                if not c_obj or c_obj.mapping_status != "verified":
                    continue
                spec = spec_by_id.get(c_obj.crop_id)
                prio = spec["priority"] if spec else 2
                if prio not in allowed_priorities:
                    continue
                next_off = int(part.get("next_offset") or 0)
                if next_off <= 0:
                    continue
                planned_keys.add(pkey)
                resumable_items.append(
                    PlannedPartition(
                        priority=prio,
                        tier_label="resume_incomplete",
                        canonical_crop_id=c_obj.crop_id,
                        commodity=cm_f,
                        state=st_f,
                        arrival_date=d_from,
                        partition_key=pkey,
                        reason=f"Resume previously {part.get('status')} partition from offset={next_off}",
                        resume_offset=next_off,
                        per_partition_max_records=100,
                        per_partition_max_pages=2 if prio == 1 else 1,
                    )
                )

        # Cap wheat resumables so wheat never starves Priority A/B crops in balanced runs
        wheat_resumable_seen = 0
        filtered_resumable: List[PlannedPartition] = []
        resumable_items.sort(key=lambda item: (item.priority, item.canonical_crop_id, item.arrival_date))
        for item in resumable_items:
            if item.canonical_crop_id == "wheat":
                if wheat_resumable_seen >= 2 and 1 in allowed_priorities:
                    continue
                wheat_resumable_seen += 1
            filtered_resumable.append(item)

        # 2. Generate candidate partitions per crop (prioritizing missing months first across multi-year spans)
        per_crop_queues: Dict[Tuple[int, str], List[PlannedPartition]] = {}
        for spec in ordered_specs:
            cid = spec["crop_id"]
            covered_months = crop_months_map.get(cid, set())
            ordered_months = [m for m in spec["target_months"] if m not in covered_months] + [
                m for m in spec["target_months"] if m in covered_months
            ]
            crop_queue: List[PlannedPartition] = []
            crop_cap = int(spec["plan_partition_cap"])

            for ym in ordered_months:
                for day_num in spec["sample_days"]:
                    iso_dt = _pick_weekday_iso(ym, day_num, ref_d)
                    if not iso_dt:
                        continue
                    for st in spec["states"]:
                        for comm in spec["commodities"]:
                            if len(crop_queue) >= crop_cap:
                                break
                            pkey = build_partition_key(
                                resource_id,
                                date_str=iso_dt,
                                state=st,
                                commodity=comm,
                            )
                            if pkey in planned_keys:
                                continue
                            prev = existing_partitions.get(pkey)
                            if prev and prev.get("status") == "complete":
                                skipped_completed.append(pkey)
                                continue
                            obs_count = existing_observed.get((iso_dt, st.lower(), comm.lower()), 0)
                            if obs_count >= min_existing_rows_skip and not (prev and prev.get("status") == "partial"):
                                skipped_already_covered.append(pkey)
                                continue

                            planned_keys.add(pkey)
                            resume_off = (
                                int(prev.get("next_offset") or 0)
                                if (prev and prev.get("status") in {"partial", "failed"})
                                else 0
                            )
                            gap_tag = "missing_month" if ym not in covered_months else "longitudinal_depth"
                            crop_queue.append(
                                PlannedPartition(
                                    priority=spec["priority"],
                                    tier_label=spec["tier_label"],
                                    canonical_crop_id=cid,
                                    commodity=comm,
                                    state=st,
                                    arrival_date=iso_dt,
                                    partition_key=pkey,
                                    reason=f"{spec['tier_label']}:{gap_tag} ({ym})",
                                    resume_offset=resume_off,
                                    per_partition_max_records=spec["per_partition_max_records"],
                                    per_partition_max_pages=spec["per_partition_max_pages"],
                                )
                            )
                        if len(crop_queue) >= crop_cap:
                            break
                    if len(crop_queue) >= crop_cap:
                        break
                if len(crop_queue) >= crop_cap:
                    break
            if crop_queue:
                per_crop_queues[(spec["priority"], cid)] = crop_queue

        # Reserve balanced partition shares across tiers when all 3 tiers are active
        # so Priority A (~62%), Priority B (~36%), and Priority C Wheat (~2%) all advance together.
        bucket_limits: Dict[int, int] = {}
        if allowed_priorities == {1, 2, 3} and bounded_max_parts >= 20:
            p3_limit = min(4, max(1, bounded_max_parts // 50))
            p1_limit = int(bounded_max_parts * 0.62)
            p2_limit = max(0, bounded_max_parts - p1_limit - p3_limit)
            bucket_limits = {1: p1_limit, 2: p2_limit, 3: p3_limit}

        # 3. Interleave round-robin within each priority bucket (Priority 1 -> Priority 2 -> Priority 3)
        # First include non-wheat Priority 1/2 resumables, keeping Priority 1 strictly at the top if present.
        added_per_bucket: Dict[int, int] = {1: 0, 2: 0, 3: 0}
        for item in filtered_resumable:
            if len(planned) >= bounded_max_parts:
                break
            if item.priority <= 2 or 1 not in allowed_priorities:
                planned.append(item)
                added_per_bucket[item.priority] = added_per_bucket.get(item.priority, 0) + 1

        for prio in sorted(allowed_priorities):
            bucket_keys = [k for k in per_crop_queues if k[0] == prio]
            idx_map = {k: 0 for k in bucket_keys}
            prio_cap = bucket_limits.get(prio, bounded_max_parts)
            made_progress = True
            while (
                len(planned) < bounded_max_parts
                and added_per_bucket.get(prio, 0) < prio_cap
                and made_progress
            ):
                made_progress = False
                for k in bucket_keys:
                    if len(planned) >= bounded_max_parts or added_per_bucket.get(prio, 0) >= prio_cap:
                        break
                    pos = idx_map[k]
                    q = per_crop_queues[k]
                    if pos < len(q):
                        planned.append(q[pos])
                        idx_map[k] = pos + 1
                        added_per_bucket[prio] = added_per_bucket.get(prio, 0) + 1
                        made_progress = True

        # Append any remaining Priority 3 wheat resumables at the end if space remains
        for item in filtered_resumable:
            if len(planned) >= bounded_max_parts:
                break
            if item not in planned:
                planned.append(item)

        # Track already-completed partitions for crops within active priorities cleanly
        active_crop_ids = {s["crop_id"] for s in ordered_specs}
        skipped_completed_set: set[str] = set()
        for pkey, prev in existing_partitions.items():
            if prev.get("status") != "complete":
                continue
            cm_f = str(prev.get("commodity_filter") or "")
            if not cm_f:
                continue
            res_c = self.crops.resolve_agmarknet_commodity(cm_f).get("crop")
            if res_c and res_c.crop_id in active_crop_ids:
                skipped_completed_set.add(pkey)

        planned_crop_ids = {p.canonical_crop_id for p in planned}
        all_skipped_completed = sorted(skipped_completed_set | set(skipped_completed))
        return {
            "resource_id": resource_id,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "coverage_gaps": gaps,
            "planned_count": len(planned),
            "planned_distinct_crops": len(planned_crop_ids),
            "skipped_completed_count": len(all_skipped_completed),
            "skipped_already_covered_count": len(skipped_already_covered),
            "planned_partitions": [p.to_dict() for p in planned],
        }

    async def execute_plan(
        self,
        *,
        ingest_service: Optional[MarketIngestService] = None,
        resource_id: str = DATA_GOV_RESOURCE_HISTORICAL,
        max_new_inserts: int = HARD_MAX_NEW_INSERTS,
        max_partitions: int = HARD_MAX_PARTITIONS_PER_PLAN,
        max_per_crop: int = HARD_MAX_INSERTS_PER_CROP,
        max_wheat_inserts: int = HARD_MAX_WHEAT_INSERTS,
        page_size: int = MAX_PAGE_LIMIT,
        inter_request_delay_seconds: float = 1.25,
        priorities: Optional[Sequence[int]] = None,
        client: Optional[httpx.AsyncClient] = None,
        reference_date: Optional[date] = None,
    ) -> dict:
        """
        Execute a bounded, checkpointed, multi-crop balanced expansion run.
        Enforces max_new_inserts (<= 5000), max_partitions (<= 200), per-crop cap (<= 400),
        and wheat cap (<= 300) BOTH in the planner coordinator AND at the repository insertion boundary.
        """
        svc = ingest_service or MarketIngestService(repository=self.repository)
        bounded_inserts = max(1, min(int(max_new_inserts), HARD_MAX_NEW_INSERTS))
        bounded_parts = max(1, min(int(max_partitions), HARD_MAX_PARTITIONS_PER_PLAN))
        bounded_page_size = max(1, min(int(page_size), MAX_PAGE_LIMIT))

        initial_stats = self.repository.get_stats()
        plan = self.build_plan(
            resource_id=resource_id,
            max_partitions=bounded_parts,
            reference_date=reference_date,
            priorities=priorities,
        )
        planned_items = plan["planned_partitions"]

        specs_map = {s["crop_id"]: s for s in self.get_dynamic_crop_specs()}
        crop_targets = {
            item["canonical_crop_id"]: specs_map.get(item["canonical_crop_id"], {}).get(
                "target_new_inserts", DEFAULT_PRIORITY_B_TARGET
            )
            for item in planned_items
        }
        coordinator = BudgetCoordinator(
            global_max_inserts=bounded_inserts,
            global_max_partitions=bounded_parts,
            default_crop_cap=max_per_crop,
            wheat_cap=max_wheat_inserts,
            crop_targets=crop_targets,
        )

        # Count remaining planned partitions per crop so we detect crop source exhaustion cleanly
        remaining_planned_by_crop: Dict[str, int] = {}
        for item in planned_items:
            cid = item["canonical_crop_id"]
            remaining_planned_by_crop[cid] = remaining_planned_by_crop.get(cid, 0) + 1

        started_at = datetime.now(timezone.utc).isoformat()
        results: List[dict] = []
        total_fetched = 0
        total_duplicates = 0
        total_quarantined = 0
        total_rejected = 0
        total_warnings = 0
        completed_parts = 0
        partial_parts = 0
        failed_parts = 0
        empty_parts = 0
        skipped_parts = 0
        stopped_reason = "plan_exhausted"

        owns_client = client is None
        async_client = client or svc._build_default_client(
            timeout_seconds=max(svc.timeout_seconds, 25.0),
            user_agent="AgroPulseAI-ExpansionEngine/1.0",
        )
        try:
            for idx, item in enumerate(planned_items):
                cid = item["canonical_crop_id"]
                remaining_planned_by_crop[cid] = max(0, remaining_planned_by_crop.get(cid, 1) - 1)

                if coordinator.partitions_attempted >= bounded_parts:
                    stopped_reason = "max_partitions_reached"
                    break
                if coordinator.global_remaining() <= 0:
                    stopped_reason = "max_new_inserts_reached"
                    break
                if coordinator.crop_remaining(cid) <= 0:
                    skipped_parts += 1
                    continue

                if results and inter_request_delay_seconds > 0:
                    await svc._sleep(inter_request_delay_seconds)

                p_res = await coordinator.execute_partition_guarded(
                    svc=svc,
                    crop_id=cid,
                    resource_id=resource_id,
                    date_str=item["arrival_date"],
                    state=item["state"],
                    commodity=item["commodity"],
                    page_size=bounded_page_size,
                    max_records=int(item["per_partition_max_records"]),
                    max_pages=int(item["per_partition_max_pages"]),
                    deterministic_sort=True,
                    resume=True,
                    skip_completed=True,
                    inter_request_delay_seconds=inter_request_delay_seconds,
                    client=async_client,
                    reference_date=reference_date,
                )
                p_res["priority"] = item["priority"]
                p_res["tier_label"] = item["tier_label"]
                p_res["canonical_crop_id"] = cid
                p_res["plan_reason"] = item["reason"]
                results.append(p_res)

                total_fetched += int(p_res.get("fetched") or 0)
                total_duplicates += int(p_res.get("duplicates") or 0)
                total_quarantined += int(p_res.get("quarantined") or 0)
                total_rejected += int(p_res.get("rejected") or 0)
                total_warnings += int(p_res.get("warnings") or 0)

                if p_res.get("skipped"):
                    skipped_parts += 1
                elif p_res.get("status") == "complete":
                    if p_res.get("empty_source"):
                        empty_parts += 1
                    else:
                        completed_parts += 1
                elif p_res.get("status") == "partial":
                    partial_parts += 1
                else:
                    failed_parts += 1

                if remaining_planned_by_crop[cid] == 0 and coordinator.crop_remaining(cid) > 0:
                    coordinator.record_crop_exhausted(
                        cid,
                        f"Completed all planned partitions ({coordinator.crop_inserted.get(cid, 0)} inserted vs cap {coordinator.crop_hard_cap(cid)}).",
                    )

                f_stat = p_res.get("fetch_status")
                if f_stat in {"auth_failed", "rate_limited", "unavailable"}:
                    stopped_reason = f"halted_on_{f_stat}"
                    break
        finally:
            if owns_client:
                await async_client.aclose()

        total_inserted = coordinator.global_inserted
        if coordinator.global_remaining() <= 0:
            stopped_reason = "max_new_inserts_reached"

        final_stats = self.repository.get_stats()
        dates_touched = sorted({r["date"] for r in results if not r.get("skipped") and r.get("date")})
        self.repository.record_ingestion_run(
            source_dataset_id=resource_id,
            source_name=f"data.gov.in AGMARKNET Balanced Expansion ({resource_id})",
            started_at=started_at,
            status="success" if stopped_reason in {"plan_exhausted", "max_partitions_reached", "max_new_inserts_reached"} else stopped_reason,
            fetched_count=total_fetched,
            accepted_count=max(total_fetched - total_quarantined - total_rejected, 0),
            inserted_count=total_inserted,
            updated_count=0,
            rejected_count=total_rejected,
            duplicate_count=total_duplicates,
            quarantined_count=total_quarantined,
            date_from=dates_touched[0] if dates_touched else None,
            date_to=dates_touched[-1] if dates_touched else None,
            window_complete=False,
            date_completeness_json=json.dumps(
                [
                    {
                        "partition_key": r["partition_key"],
                        "date": r["date"],
                        "state_filter": r["state"],
                        "commodity_filter": r["commodity"],
                        "crop_id": r.get("canonical_crop_id"),
                        "status": r["status"],
                        "api_total": r.get("api_total"),
                        "fetched": r["fetched"],
                        "inserted": r["inserted"],
                    }
                    for r in results
                ]
            ),
            ordering_mode="balanced_universal_planner",
            error_message=None if failed_parts == 0 else f"{failed_parts} partition(s) failed ({stopped_reason})",
        )

        return {
            "resource_id": resource_id,
            "started_at": started_at,
            "finished_at": datetime.now(timezone.utc).isoformat(),
            "stopped_reason": stopped_reason,
            "safety_limits": {
                "max_new_inserts": bounded_inserts,
                "max_partitions": bounded_parts,
                "max_per_crop": coordinator.default_crop_cap,
                "max_wheat_inserts": coordinator.wheat_cap,
                "page_size": bounded_page_size,
                "inter_request_delay_seconds": inter_request_delay_seconds,
            },
            "budget_summary": coordinator.snapshot(),
            "initial_stats": initial_stats,
            "final_stats": final_stats,
            "plan_skipped_completed_count": plan["skipped_completed_count"],
            "plan_skipped_already_covered_count": plan["skipped_already_covered_count"],
            "partitions_attempted": len(results),
            "partitions_completed_nonempty": completed_parts,
            "partitions_completed_empty_source": empty_parts,
            "partitions_partial": partial_parts,
            "partitions_failed": failed_parts,
            "partitions_skipped_complete": skipped_parts,
            "totals": {
                "fetched": total_fetched,
                "inserted": total_inserted,
                "duplicates": total_duplicates,
                "quarantined": total_quarantined,
                "rejected": total_rejected,
                "warnings": total_warnings,
            },
            "partition_results": results,
        }
