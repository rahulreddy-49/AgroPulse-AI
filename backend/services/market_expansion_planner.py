from dataclasses import dataclass, asdict
from datetime import date, datetime, timedelta, timezone
import json
from typing import Any, Dict, List, Optional, Sequence, Tuple

import httpx

from services.crop_registry import CropRegistry, crop_registry
from services.market_ingest_service import (
    DATA_GOV_RESOURCE_HISTORICAL,
    MAX_PAGE_LIMIT,
    MarketIngestService,
    build_partition_key,
)
from services.market_repository import MarketRepository


HARD_MAX_NEW_INSERTS = 5000
HARD_MAX_PARTITIONS_PER_PLAN = 200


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
    per_partition_max_records: int = 120
    per_partition_max_pages: int = 2

    def to_dict(self) -> dict:
        return asdict(self)


# Verified state/commodity target matrix grounded in Phase 3C.5/3C.6 & data.gov.in AGMARKNET seasonal availability
PRIORITY_CROP_SPECIFICATIONS: List[dict] = [
    # Priority 1: Wheat (PILOT_READY -> broaden longitudinal multi-mandi & 12-month seasonal coverage)
    {
        "priority": 1,
        "tier_label": "priority_1_wheat",
        "crop_id": "wheat",
        "commodity": "Wheat",
        "states": ("Punjab", "Maharashtra", "Madhya Pradesh", "Uttar Pradesh"),
        "target_months": (
            "2025-04", "2025-05", "2025-11", "2025-12",
            "2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-07", "2026-09", "2026-10",
        ),
        "sample_days": (4, 8, 12, 16, 20, 24, 28),
        "per_partition_max_records": 150,
        "per_partition_max_pages": 2,
        "plan_partition_cap": 50,
    },
    # Priority 2: Exploratory crops -> build multi-month + multi-mandi depth
    {
        "priority": 2,
        "tier_label": "priority_2_exploratory",
        "crop_id": "turmeric",
        "commodity": "Turmeric",
        "states": ("Telangana", "Maharashtra"),
        "target_months": ("2025-11", "2026-01", "2026-03", "2026-04", "2026-06", "2026-08", "2026-10", "2026-11"),
        "sample_days": (5, 10, 15, 20, 25),
        "per_partition_max_records": 100,
        "per_partition_max_pages": 1,
        "plan_partition_cap": 10,
    },
    {
        "priority": 2,
        "tier_label": "priority_2_exploratory",
        "crop_id": "chickpea_chana",
        "commodity": "Bengal Gram(Gram)(Whole)",
        "states": ("Madhya Pradesh", "Maharashtra"),
        "target_months": ("2025-04", "2025-11", "2026-03", "2026-04", "2026-06", "2026-09", "2026-11"),
        "sample_days": (6, 15, 24),
        "per_partition_max_records": 100,
        "per_partition_max_pages": 1,
    },
    {
        "priority": 2,
        "tier_label": "priority_2_exploratory",
        "crop_id": "pigeonpea_tur",
        "commodity": "Arhar (Tur/Red Gram)(Whole)",
        "states": ("Maharashtra", "Madhya Pradesh", "Telangana"),
        "target_months": ("2025-11", "2026-01", "2026-03", "2026-05", "2026-08", "2026-10"),
        "sample_days": (7, 16, 25),
        "per_partition_max_records": 100,
        "per_partition_max_pages": 1,
    },
    {
        "priority": 2,
        "tier_label": "priority_2_exploratory",
        "crop_id": "soybean",
        "commodity": "Soyabean",
        "states": ("Maharashtra", "Madhya Pradesh"),
        "target_months": ("2025-11", "2026-02", "2026-05", "2026-08", "2026-10", "2026-11"),
        "sample_days": (8, 17, 26),
        "per_partition_max_records": 100,
        "per_partition_max_pages": 1,
    },
    {
        "priority": 2,
        "tier_label": "priority_2_exploratory",
        "crop_id": "groundnut",
        "commodity": "Groundnut",
        "states": ("Gujarat", "Rajasthan"),
        "target_months": ("2025-11", "2026-02", "2026-05", "2026-08", "2026-10", "2026-11"),
        "sample_days": (5, 14, 23),
        "per_partition_max_records": 100,
        "per_partition_max_pages": 1,
    },
    {
        "priority": 2,
        "tier_label": "priority_2_exploratory",
        "crop_id": "green_gram_moong",
        "commodity": "Green Gram(Moong)(Whole)",
        "states": ("Rajasthan", "Madhya Pradesh"),
        "target_months": ("2025-11", "2026-03", "2026-06", "2026-09", "2026-10", "2026-11"),
        "sample_days": (6, 15, 24),
        "per_partition_max_records": 100,
        "per_partition_max_pages": 1,
    },
    {
        "priority": 2,
        "tier_label": "priority_2_exploratory",
        "crop_id": "rice",
        "commodity": "Paddy(Common)",
        "states": ("Telangana", "Punjab", "Uttar Pradesh"),
        "target_months": ("2025-11", "2026-01", "2026-04", "2026-08", "2026-10", "2026-11"),
        "sample_days": (7, 15, 24),
        "per_partition_max_records": 100,
        "per_partition_max_pages": 1,
    },
    {
        "priority": 2,
        "tier_label": "priority_2_exploratory",
        "crop_id": "maize",
        "commodity": "Maize",
        "states": ("Madhya Pradesh", "Maharashtra"),
        "target_months": ("2025-11", "2026-02", "2026-06", "2026-09", "2026-11"),
        "sample_days": (6, 15, 24),
        "per_partition_max_records": 100,
        "per_partition_max_pages": 1,
    },
    {
        "priority": 2,
        "tier_label": "priority_2_exploratory",
        "crop_id": "potato",
        "commodity": "Potato",
        "states": ("Uttar Pradesh", "Maharashtra"),
        "target_months": ("2025-11", "2026-03", "2026-06", "2026-09", "2026-11"),
        "sample_days": (5, 15, 25),
        "per_partition_max_records": 100,
        "per_partition_max_pages": 1,
    },
    {
        "priority": 2,
        "tier_label": "priority_2_exploratory",
        "crop_id": "cassava",
        "commodity": "Tapioca",
        "states": ("Tamil Nadu",),
        "target_months": ("2026-03", "2026-06", "2026-09", "2026-11"),
        "sample_days": (10, 20),
        "per_partition_max_records": 100,
        "per_partition_max_pages": 1,
    },
    {
        "priority": 2,
        "tier_label": "priority_2_exploratory",
        "crop_id": "ridge_gourd",
        "commodity": "Ridgeguard(Tori)",
        "states": ("Maharashtra", "Telangana"),
        "target_months": ("2026-04", "2026-08", "2026-10", "2026-11"),
        "sample_days": (9, 19),
        "per_partition_max_records": 100,
        "per_partition_max_pages": 1,
    },
    {
        "priority": 2,
        "tier_label": "priority_2_exploratory",
        "crop_id": "ivy_gourd_tindora",
        "commodity": "Thondekai",
        "states": ("Tamil Nadu",),
        "target_months": ("2026-04", "2026-08", "2026-11"),
        "sample_days": (9, 19),
        "per_partition_max_records": 100,
        "per_partition_max_pages": 1,
    },
    {
        "priority": 2,
        "tier_label": "priority_2_exploratory",
        "crop_id": "radish",
        "commodity": "Raddish",
        "states": ("Maharashtra", "Uttar Pradesh"),
        "target_months": ("2026-02", "2026-06", "2026-10", "2026-11"),
        "sample_days": (11, 21),
        "per_partition_max_records": 100,
        "per_partition_max_pages": 1,
    },
    # Priority 3: Verified high-value staples (including Papaya & Pumpkin keeping verified status)
    {
        "priority": 3,
        "tier_label": "priority_3_verified",
        "crop_id": "onion",
        "commodity": "Onion",
        "states": ("Maharashtra", "Madhya Pradesh"),
        "target_months": ("2026-03", "2026-06", "2026-09", "2026-11"),
        "sample_days": (12, 22),
        "per_partition_max_records": 100,
        "per_partition_max_pages": 1,
    },
    {
        "priority": 3,
        "tier_label": "priority_3_verified",
        "crop_id": "papaya",
        "commodity": "Papaya",
        "states": ("Maharashtra",),
        "target_months": ("2026-05", "2026-09", "2026-11"),
        "sample_days": (14,),
        "per_partition_max_records": 100,
        "per_partition_max_pages": 1,
    },
    {
        "priority": 3,
        "tier_label": "priority_3_verified",
        "crop_id": "pumpkin",
        "commodity": "Pumpkin",
        "states": ("Maharashtra",),
        "target_months": ("2026-05", "2026-09", "2026-11"),
        "sample_days": (14,),
        "per_partition_max_records": 100,
        "per_partition_max_pages": 1,
    },
]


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


class MarketExpansionPlanner:
    """
    Coverage-driven historical AGMARKNET partition planner and resumable execution engine.
    Targets missing crop-month-mandi longitudinal gaps cleanly without blindly re-downloading
    already covered slices.
    """

    def __init__(
        self,
        repository: Optional[MarketRepository] = None,
        *,
        crops: CropRegistry = crop_registry,
    ):
        self.repository = repository or MarketRepository()
        self.crops = crops

    def analyze_coverage_gaps(self) -> dict:
        """Inspect current SQLite coverage by crop, month, state, and multi-date mandi pairs."""
        crop_months: Dict[str, set[str]] = {}
        crop_obs: Dict[str, int] = {}
        crop_dates: Dict[str, set[str]] = {}
        crop_states: Dict[str, set[str]] = {}
        pair_dates: Dict[Tuple[str, str, str], set[str]] = {}

        with self.repository._connect() as conn:
            rows = conn.execute(
                """
                SELECT arrival_date, state, district, market, canonical_crop_id
                FROM market_observations
                WHERE verification_status = 'verified_official'
                  AND canonical_crop_id IS NOT NULL
                """
            ).fetchall()

        for r in rows:
            cid = str(r["canonical_crop_id"])
            dt = str(r["arrival_date"])
            st = str(r["state"])
            mkt = str(r["market"])
            crop_obs[cid] = crop_obs.get(cid, 0) + 1
            crop_months.setdefault(cid, set()).add(dt[:7])
            crop_dates.setdefault(cid, set()).add(dt)
            crop_states.setdefault(cid, set()).add(st)
            pair_dates.setdefault((cid, st, mkt), set()).add(dt)

        pair_depth_by_crop: Dict[str, int] = {}
        for (cid, _st, _mkt), dates_set in pair_dates.items():
            if len(dates_set) >= 5:
                pair_depth_by_crop[cid] = pair_depth_by_crop.get(cid, 0) + 1

        gap_summary: List[dict] = []
        for spec in PRIORITY_CROP_SPECIFICATIONS:
            cid = spec["crop_id"]
            covered_m = crop_months.get(cid, set())
            missing_m = [m for m in spec["target_months"] if m not in covered_m]
            gap_summary.append(
                {
                    "priority": spec["priority"],
                    "tier_label": spec["tier_label"],
                    "crop_id": cid,
                    "commodity": spec["commodity"],
                    "current_observations": crop_obs.get(cid, 0),
                    "current_distinct_dates": len(crop_dates.get(cid, set())),
                    "current_months": sorted(covered_m),
                    "missing_target_months": missing_m,
                    "current_states": sorted(crop_states.get(cid, set())),
                    "longitudinal_pairs_ge5_dates": pair_depth_by_crop.get(cid, 0),
                }
            )

        return {
            "total_verified_crop_rows": sum(crop_obs.values()),
            "distinct_crops_with_data": len(crop_obs),
            "priority_gaps": gap_summary,
        }

    def build_plan(
        self,
        *,
        resource_id: str = DATA_GOV_RESOURCE_HISTORICAL,
        max_partitions: int = 120,
        reference_date: Optional[date] = None,
        priorities: Optional[Sequence[int]] = None,
        include_resumable: bool = True,
        min_existing_rows_skip: int = 5,
        default_priority2_cap: int = 8,
        default_priority3_cap: int = 3,
    ) -> dict:
        """
        Build a deterministic, gap-driven collection plan honoring existing completed/partial partitions.
        """
        ref_d = reference_date or datetime.now(timezone.utc).date()
        bounded_max_parts = max(1, min(int(max_partitions), HARD_MAX_PARTITIONS_PER_PLAN))
        allowed_priorities = set(priorities) if priorities else {1, 2, 3}

        gaps = self.analyze_coverage_gaps()
        crop_months_map = {
            g["crop_id"]: set(g["current_months"]) for g in gaps["priority_gaps"]
        }
        existing_partitions = {
            p["partition_key"]: p for p in self.repository.list_partitions(source_dataset_id=resource_id)
        }
        existing_observed = self.repository.get_existing_partition_keys_observed()

        planned: List[PlannedPartition] = []
        planned_keys: set[str] = set()
        skipped_completed: List[str] = []
        skipped_already_covered: List[str] = []

        # 1. Queue resumable partial/failed exact-date filtered partitions first
        if include_resumable:
            for pkey, part in existing_partitions.items():
                if len(planned) >= bounded_max_parts:
                    break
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
                next_off = int(part.get("next_offset") or 0)
                if next_off <= 0:
                    continue
                planned_keys.add(pkey)
                planned.append(
                    PlannedPartition(
                        priority=1 if c_obj.crop_id == "wheat" else 2,
                        tier_label="resume_incomplete",
                        canonical_crop_id=c_obj.crop_id,
                        commodity=cm_f,
                        state=st_f,
                        arrival_date=d_from,
                        partition_key=pkey,
                        reason=f"Resume previously {part.get('status')} partition from offset={next_off}",
                        resume_offset=next_off,
                        per_partition_max_records=150 if c_obj.crop_id == "wheat" else 100,
                        per_partition_max_pages=2 if c_obj.crop_id == "wheat" else 1,
                    )
                )

        # 2. Generate prioritized missing-month & longitudinal gap candidates
        sorted_specs = sorted(PRIORITY_CROP_SPECIFICATIONS, key=lambda s: (s["priority"], s["crop_id"]))
        for spec in sorted_specs:
            if spec["priority"] not in allowed_priorities:
                continue
            cid = spec["crop_id"]
            comm = spec["commodity"]
            # Confirm verified mapping via registry rather than collecting unverified names
            reg_res = self.crops.resolve_agmarknet_commodity(comm)
            if reg_res.get("status") != "verified":
                continue

            covered_months = crop_months_map.get(cid, set())
            # Visit missing months first, then months needing multi-mandi depth
            ordered_months = [m for m in spec["target_months"] if m not in covered_months] + [
                m for m in spec["target_months"] if m in covered_months
            ]
            crop_cap = int(
                spec.get(
                    "plan_partition_cap",
                    50 if spec["priority"] == 1 else (default_priority2_cap if spec["priority"] == 2 else default_priority3_cap),
                )
            )
            crop_added = 0

            for day_num in spec["sample_days"]:
                for ym in ordered_months:
                    iso_dt = _pick_weekday_iso(ym, day_num, ref_d)
                    if not iso_dt:
                        continue
                    for st in spec["states"]:
                        if len(planned) >= bounded_max_parts or crop_added >= crop_cap:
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
                        crop_added += 1
                        resume_off = int(prev.get("next_offset") or 0) if (prev and prev.get("status") in {"partial", "failed"}) else 0
                        gap_tag = "missing_month" if ym not in covered_months else "longitudinal_depth"
                        planned.append(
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
                    if len(planned) >= bounded_max_parts or crop_added >= crop_cap:
                        break
                if len(planned) >= bounded_max_parts or crop_added >= crop_cap:
                    break

        return {
            "resource_id": resource_id,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "coverage_gaps": gaps,
            "planned_count": len(planned),
            "skipped_completed_count": len(skipped_completed),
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
        page_size: int = MAX_PAGE_LIMIT,
        inter_request_delay_seconds: float = 1.25,
        priorities: Optional[Sequence[int]] = None,
        client: Optional[httpx.AsyncClient] = None,
        reference_date: Optional[date] = None,
    ) -> dict:
        """
        Execute a bounded, checkpointed coverage-driven expansion run.
        Enforces max_new_inserts (<= 5000), max_partitions (<= 200), pacing, and fail-safe interruption.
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

        started_at = datetime.now(timezone.utc).isoformat()
        results: List[dict] = []
        total_fetched = 0
        total_inserted = 0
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
                if len(results) >= bounded_parts:
                    stopped_reason = "max_partitions_reached"
                    break
                if total_inserted >= bounded_inserts:
                    stopped_reason = "max_new_inserts_reached"
                    break

                if idx > 0 and inter_request_delay_seconds > 0:
                    await svc._sleep(inter_request_delay_seconds)

                remaining_inserts = bounded_inserts - total_inserted
                part_rec_cap = min(int(item["per_partition_max_records"]), remaining_inserts)
                p_res = await svc.execute_partition_checkpointed(
                    resource_id=resource_id,
                    date_str=item["arrival_date"],
                    state=item["state"],
                    commodity=item["commodity"],
                    page_size=bounded_page_size,
                    max_records=part_rec_cap,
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
                p_res["canonical_crop_id"] = item["canonical_crop_id"]
                p_res["plan_reason"] = item["reason"]
                results.append(p_res)

                total_fetched += int(p_res.get("fetched") or 0)
                total_inserted += int(p_res.get("inserted") or 0)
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

                f_stat = p_res.get("fetch_status")
                if f_stat in {"auth_failed", "rate_limited", "unavailable"}:
                    stopped_reason = f"halted_on_{f_stat}"
                    break
        finally:
            if owns_client:
                await async_client.aclose()

        final_stats = self.repository.get_stats()
        dates_touched = sorted({r["date"] for r in results if not r.get("skipped") and r.get("date")})
        self.repository.record_ingestion_run(
            source_dataset_id=resource_id,
            source_name=f"data.gov.in AGMARKNET Expansion ({resource_id})",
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
                        "status": r["status"],
                        "api_total": r["api_total"],
                        "fetched": r["fetched"],
                        "inserted": r["inserted"],
                    }
                    for r in results
                ]
            ),
            ordering_mode="coverage_driven_planner",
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
                "page_size": bounded_page_size,
                "inter_request_delay_seconds": inter_request_delay_seconds,
            },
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
