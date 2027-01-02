"""
P1.9 Backend Test Suite — Atomic Human Market Identity Resolution, Failure-Injection,
6 Policy Outcomes, Duplicate Relationships, Polygon Inspection, RBAC/CSRF & v7 Migration.
"""

from __future__ import annotations

import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import main as app_main  # noqa: E402
from services.app_db import AppDatabase  # noqa: E402
from services.auth_service import AuthService  # noqa: E402
from services.geospatial_intel_service import GeospatialIntelligenceService  # noqa: E402
from services.market_acquisition_service import (  # noqa: E402
    MarketAcquisitionService,
    ReviewResolutionRequest,
)
from services.rbac import Role  # noqa: E402

SAMPLE_GPKG = BACKEND_DIR / "data" / "geo" / "bhuvan_mandis_2026_12.gpkg.zip"


class P19IdentityResolutionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "p19_app.db"
        self.app_db = AppDatabase(db_path=self.db_path)
        self.auth_svc = AuthService(app_db=self.app_db)
        self.geo_svc = GeospatialIntelligenceService(app_db=self.app_db)
        self.acq_svc = MarketAcquisitionService(app_db=self.app_db)
        self.acq_svc.ensure_default_sources()

        self.admin = self.auth_svc.bootstrap_admin(
            email="p19_admin@agropulse.local",
            password="AdminPassword#1234",
            display_name="P19 Lead Reviewer",
        )
        self.farmer = self.auth_svc.create_user_by_admin(
            email="p19_farmer@agropulse.local",
            password="FarmerPassword#1234",
            display_name="P19 Farmer User",
            role=Role.FARMER,
            actor_id=self.admin["id"],
            actor_role=self.admin["role"],
        )
        self.reviewer_2 = self.auth_svc.create_user_by_admin(
            email="p19_reviewer2@agropulse.local",
            password="AdminPassword#1234",
            display_name="P19 Second Reviewer",
            role=Role.PLATFORM_ADMIN,
            actor_id=self.admin["id"],
            actor_role=self.admin["role"],
        )

        from services.market_repository import get_market_db_path
        from tests.ci_market_fixture import has_curated_market_db

        self._is_curated = has_curated_market_db(get_market_db_path())
        # Seed pilot items in isolated test DB using Gujarat (contains AMBIGUOUS_TWIN + GEOMETRY_REJECTED)
        records = self.acq_svc.load_bhuvan_gpkg_records(SAMPLE_GPKG)
        self.pilot_summary = self.acq_svc.run_pilot_reconciliation(
            actor_user_id=self.admin["id"],
            source_id="isro_bhuvan_mandis_iom",
            pilot_states=["Gujarat"],
            external_records=records,
            stage_exact_matches=True,
        )
        self.geo_svc.approve_batch(
            self.pilot_summary["staged_batch_id"],
            admin_user_id=self.admin["id"],
            notes="Approve baseline Gujarat 1:1 points for P1.9 test isolation",
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _login(self, client: TestClient, email: str, password: str) -> dict:
        res = client.post("/auth/login", json={"email": email, "password": password})
        self.assertEqual(res.status_code, 200)
        return {"Authorization": f"Bearer {res.json()['access_token']}"}

    def test_atomic_failure_injection_leaves_zero_partial_mutations(self) -> None:
        q = self.acq_svc.list_review_queue(match_classification="AMBIGUOUS_TWIN", limit=5)
        self.assertGreater(len(q["items"]), 0)
        item = q["items"][0]
        chosen_id = item["candidate_market_ids"][0]
        baseline_verified = self.geo_svc.get_coverage_summary()["verified_point_count"]

        for fail_point in (
            "AFTER_OP_START",
            "AFTER_BATCH_STAGE",
            "AFTER_BATCH_APPROVE",
            "AFTER_RESOLUTION_INSERT",
        ):
            req = ReviewResolutionRequest(
                resolution_status="CONFIRMED_DISTINCT",
                matched_market_id=chosen_id,
                notes=f"Failure injection boundary test at {fail_point}",
                expected_version=item["version"],
            )
            with self.assertRaises(RuntimeError):
                self.acq_svc.resolve_review_item(
                    item["id"],
                    admin_user_id=self.admin["id"],
                    req=req,
                    _fail_after_step=fail_point,
                )

            # Confirm queue, verifications, duplicate links, batches & history rolled back 100%
            ctx = self.acq_svc.get_review_item_context(item["id"])
            self.assertEqual(ctx["review_item"]["resolution_status"], "PENDING")
            self.assertEqual(ctx["review_item"]["version"], item["version"])
            self.assertEqual(len(ctx["resolution_history"]), 0)
            self.assertEqual(self.geo_svc.get_coverage_summary()["verified_point_count"], baseline_verified)

            with self.app_db.connect(write=False) as conn:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM market_identity_review_operations").fetchone()[0], 0)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM market_identity_review_resolutions").fetchone()[0], 0)

    def test_duplicate_link_failure_injection_and_recovery_scan(self) -> None:
        q = self.acq_svc.list_review_queue(match_classification="AMBIGUOUS_TWIN", limit=5)
        item = q["items"][0]
        cands = item["candidate_market_ids"]
        self.assertGreaterEqual(len(cands), 2)

        req_dup = ReviewResolutionRequest(
            resolution_status="CONFIRMED_DUPLICATE",
            matched_market_id=cands[0],
            duplicate_market_ids=[cands[1]],
            notes="Verified both names map to single physical Babra APMC compound",
        )
        with self.assertRaises(RuntimeError):
            self.acq_svc.resolve_review_item(
                item["id"],
                admin_user_id=self.admin["id"],
                req=req_dup,
                _fail_after_step="AFTER_DUP_LINK",
            )
        with self.app_db.connect(write=False) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM market_identity_duplicate_links").fetchone()[0], 0)

        # Simulate interrupted operation journal row and verify reconcile_interrupted_operations recovers safely
        with self.app_db._write_lock, self.app_db.connect(write=True) as conn:
            conn.execute(
                """
                INSERT INTO market_identity_review_operations (
                    op_id, review_id, actor_user_id, operation_type, idempotency_key,
                    status, payload_json, linked_batch_id, error_detail, created_at, updated_at
                ) VALUES ('revop_stuck_1', ?, ?, 'RESOLVE', NULL, 'BATCH_STAGED', '{}', '', '', '2026-12-29T00:00:00+00:00', '2026-12-29T00:00:00+00:00')
                """,
                (item["id"], self.admin["id"]),
            )
        rec = self.acq_svc.reconcile_interrupted_operations()
        self.assertEqual(rec["inspected_incomplete"], 1)
        self.assertEqual(rec["reconciled"], 1)

    def test_all_six_outcomes_validation_concurrency_idempotency_and_rollback(self) -> None:
        with (
            patch.object(app_main, "app_database", self.app_db),
            patch.object(app_main, "auth_service", self.auth_svc),
            patch.dict(os.environ, {"ADMIN_API_KEY": "test_admin_key_p19_secure"}),
        ):
            app = app_main.create_app()
            client = TestClient(app)
            hdr_admin = self._login(client, "p19_admin@agropulse.local", "AdminPassword#1234")
            hdr_farmer = self._login(client, "p19_farmer@agropulse.local", "FarmerPassword#1234")
            hdr_rev2 = self._login(client, "p19_reviewer2@agropulse.local", "AdminPassword#1234")

            # 1. RBAC & Untrusted Origin CSRF protection checks
            self.assertEqual(client.get("/geo/reconciliation/review-queue", headers=hdr_farmer).status_code, 403)
            twins = client.get(
                "/geo/reconciliation/review-queue?match_classification=AMBIGUOUS_TWIN&sort_by=candidates_desc&limit=10",
                headers=hdr_admin,
            ).json()
            self.assertGreaterEqual(len(twins["items"]), 4 if self._is_curated else 1)
            t0 = twins["items"][0]

            bad_origin = client.post(
                f"/geo/reconciliation/review-queue/{t0['id']}/assign",
                json={"assigned_to_user_id": self.admin["id"], "priority_tier": "HIGH"},
                headers={**hdr_admin, "Origin": "https://evil.example.com"},
            )
            self.assertEqual(bad_origin.status_code, 403)

            # 2. Evidence & Geometry investigation context endpoint
            ctx = client.get(f"/geo/reconciliation/review-queue/{t0['id']}/context", headers=hdr_admin)
            self.assertEqual(ctx.status_code, 200)
            ctx_body = ctx.json()
            self.assertEqual(len(ctx_body["candidates"]), len(t0["candidate_market_ids"]))
            self.assertIn("geometry_investigation", ctx_body)
            self.assertIn("duplicate_investigation", ctx_body)
            self.assertIn("resolution_history", ctx_body)

            # 3. Assign reviewer & priority
            assign_res = client.post(
                f"/geo/reconciliation/review-queue/{t0['id']}/assign",
                json={"assigned_to_user_id": self.admin["id"], "priority_tier": "HIGH", "expected_version": t0["version"]},
                headers=hdr_admin,
            )
            self.assertEqual(assign_res.status_code, 200)
            self.assertEqual(assign_res.json()["version"], t0["version"] + 1)

            # 4. Reject invalid canonical ID, non-candidate ID, placeholder note
            c0 = t0["candidate_market_ids"][0]
            self.assertEqual(
                client.post(
                    f"/geo/reconciliation/review-queue/{t0['id']}/resolve",
                    json={"resolution_status": "CONFIRMED_DISTINCT", "matched_market_id": "nonexistent_id", "notes": "Valid descriptive rationale here"},
                    headers=hdr_admin,
                ).status_code,
                422,
            )
            # Pick another Gujarat canonical market NOT in t0's candidate list
            if self._is_curated:
                other_id = [cid for cid in twins["items"][1]["candidate_market_ids"] if cid not in t0["candidate_market_ids"]][0]
            else:
                other_id = "IN_AGMARKNET_gujarat_amreli_dhari"
            self.assertEqual(
                client.post(
                    f"/geo/reconciliation/review-queue/{t0['id']}/resolve",
                    json={"resolution_status": "CONFIRMED_DISTINCT", "matched_market_id": other_id, "notes": "Valid descriptive rationale here"},
                    headers=hdr_admin,
                ).status_code,
                422,
            )
            for bad_note in ("", "   ", "test", "OK", "Admin confirmed review action: APPROVED_MATCH"):
                self.assertEqual(
                    client.post(
                        f"/geo/reconciliation/review-queue/{t0['id']}/resolve",
                        json={"resolution_status": "CONFIRMED_DISTINCT", "matched_market_id": c0, "notes": bad_note},
                        headers=hdr_admin,
                    ).status_code,
                    422,
                )

            # 5. Resolve CONFIRMED_DISTINCT with idempotency_key + verify concurrency conflict
            ver_before = assign_res.json()["version"]
            cov_before = client.get("/geo/markets/coverage").json()["verified_point_count"]
            ok_res = client.post(
                f"/geo/reconciliation/review-queue/{t0['id']}/resolve",
                json={
                    "resolution_status": "CONFIRMED_DISTINCT",
                    "matched_market_id": c0,
                    "notes": "Confirmed distinct APMC main yard via district mandi directory and Bhuvan coordinates",
                    "evidence_refs": ["bhuvan_mandis_2026_12"],
                    "expected_version": ver_before,
                    "idempotency_key": "idem_distinct_t0",
                },
                headers=hdr_admin,
            )
            self.assertEqual(ok_res.status_code, 200)
            ok_data = ok_res.json()
            self.assertEqual(ok_data["resolution_status"], "CONFIRMED_DISTINCT")
            self.assertTrue(bool(ok_data["applied_batch_id"]))
            self.assertEqual(client.get("/geo/markets/coverage").json()["verified_point_count"], cov_before + 1)

            # Idempotent retry returns exact completed state without double commit
            replay = client.post(
                f"/geo/reconciliation/review-queue/{t0['id']}/resolve",
                json={
                    "resolution_status": "CONFIRMED_DISTINCT",
                    "matched_market_id": c0,
                    "notes": "Confirmed distinct APMC main yard via district mandi directory and Bhuvan coordinates",
                    "expected_version": ver_before,
                    "idempotency_key": "idem_distinct_t0",
                },
                headers=hdr_admin,
            )
            self.assertEqual(replay.status_code, 200)
            self.assertTrue(replay.json()["idempotent_replay"])
            self.assertEqual(client.get("/geo/markets/coverage").json()["verified_point_count"], cov_before + 1)

            # Concurrent second reviewer hitting stale expected_version or settled status -> 409 Conflict
            stale = client.post(
                f"/geo/reconciliation/review-queue/{t0['id']}/resolve",
                json={
                    "resolution_status": "NEEDS_MORE_EVIDENCE",
                    "notes": "Competing reviewer attempt with stale version",
                    "expected_version": ver_before,
                },
                headers=hdr_rev2,
            )
            self.assertEqual(stale.status_code, 409)

            # 6. Atomic Rollback of CONFIRMED_DISTINCT reverses batch verification + queue status cleanly
            rb = client.post(
                f"/geo/reconciliation/review-queue/{t0['id']}/rollback",
                json={"notes": "Reversing resolution to re-check adjacent sub-yard evidence", "expected_version": ok_data["version"]},
                headers=hdr_admin,
            )
            self.assertEqual(rb.status_code, 200)
            self.assertEqual(rb.json()["resolution_status"], "PENDING")
            self.assertEqual(client.get("/geo/markets/coverage").json()["verified_point_count"], cov_before)

            # 7. CONFIRMED_DUPLICATE stores explicit duplicate link without touching market DB
            if not self._is_curated:
                # Re-fetch twin after rollback in step 6 so optimistic-lock expected_version matches current DB state
                t_dup = client.get(
                    "/geo/reconciliation/review-queue?match_classification=AMBIGUOUS_TWIN&limit=10",
                    headers=hdr_admin,
                ).json()["items"][0]
                c_prim, c_dup = t_dup["candidate_market_ids"][0], t_dup["candidate_market_ids"][1]
                dup_res = client.post(
                    f"/geo/reconciliation/review-queue/{t_dup['id']}/resolve",
                    json={
                        "resolution_status": "CONFIRMED_DUPLICATE",
                        "matched_market_id": c_prim,
                        "duplicate_market_ids": [c_dup],
                        "notes": "Confirmed alias twin on compact CI fixture",
                        "expected_version": t_dup["version"],
                    },
                    headers=hdr_admin,
                )
                self.assertEqual(dup_res.status_code, 200)
                self.assertEqual(dup_res.json()["resolution_status"], "CONFIRMED_DUPLICATE")
                self.assertEqual(client.get("/geo/markets/coverage").json()["verified_point_count"], cov_before)
                rb_dup = client.post(
                    f"/geo/reconciliation/review-queue/{t_dup['id']}/rollback",
                    json={"notes": "Rollback duplicate link on CI fixture", "expected_version": dup_res.json()["version"]},
                    headers=hdr_admin,
                )
                self.assertEqual(rb_dup.status_code, 200)
                self.assertEqual(client.get("/geo/reconciliation/review-history?limit=20", headers=hdr_admin).status_code, 200)
                return

            t1 = twins["items"][1]
            c_prim, c_dup = t1["candidate_market_ids"][0], t1["candidate_market_ids"][1]
            dup_res = client.post(
                f"/geo/reconciliation/review-queue/{t1['id']}/resolve",
                json={
                    "resolution_status": "CONFIRMED_DUPLICATE",
                    "matched_market_id": c_prim,
                    "duplicate_market_ids": [c_dup],
                    "notes": "Confirmed alias twin: same physical APMC committee registered under two spellings",
                    "expected_version": t1["version"],
                },
                headers=hdr_admin,
            )
            self.assertEqual(dup_res.status_code, 200)
            self.assertEqual(dup_res.json()["resolution_status"], "CONFIRMED_DUPLICATE")
            self.assertEqual(client.get("/geo/markets/coverage").json()["verified_point_count"], cov_before)

            # Rollback duplicate link cleanly
            rb_dup = client.post(
                f"/geo/reconciliation/review-queue/{t1['id']}/rollback",
                json={"notes": "Undoing duplicate alias assignment for secondary verification", "expected_version": dup_res.json()["version"]},
                headers=hdr_admin,
            )
            self.assertEqual(rb_dup.status_code, 200)
            with self.app_db.connect(write=False) as conn:
                active_dups = conn.execute(
                    "SELECT COUNT(*) FROM market_identity_duplicate_links WHERE review_id = ? AND active = 1",
                    (t1["id"],),
                ).fetchone()[0]
                self.assertEqual(active_dups, 0)

            # 8. Remaining open-backlog outcomes: NEEDS_MORE_EVIDENCE, GEOMETRY_RECHECK, SOURCE_CONFLICT, UNRESOLVED
            for idx_o, outcome in enumerate(["NEEDS_MORE_EVIDENCE", "GEOMETRY_RECHECK", "SOURCE_CONFLICT", "UNRESOLVED"], start=2):
                ti = twins["items"][idx_o]
                r_o = client.post(
                    f"/geo/reconciliation/review-queue/{ti['id']}/resolve",
                    json={
                        "resolution_status": outcome,
                        "notes": f"Policy classification verified during audit as {outcome}",
                        "expected_version": ti["version"],
                    },
                    headers=hdr_admin,
                )
                self.assertEqual(r_o.status_code, 200)
                self.assertEqual(r_o.json()["resolution_status"], outcome)

            # 9. Review history & queue analytics telemetry
            hist = client.get("/geo/reconciliation/review-history?limit=20", headers=hdr_admin)
            self.assertEqual(hist.status_code, 200)
            self.assertGreaterEqual(hist.json()["total"], 8)

            ana = client.get("/geo/markets/analytics")
            self.assertEqual(ana.status_code, 200)
            qa = ana.json()["review_queue_analytics"]
            self.assertGreaterEqual(qa["total_resolutions"], 6)
            self.assertGreaterEqual(qa["total_rollbacks"], 2)

            # 10. agropulse_market.db preserved untouched
            from services.market_repository import get_market_db_path

            market_db = get_market_db_path()
            mconn = sqlite3.connect(f"file:{market_db.as_posix()}?mode=ro", uri=True)
            try:
                self.assertEqual(mconn.execute("PRAGMA journal_mode").fetchone()[0].lower(), "delete")
                if self._is_curated:
                    self.assertEqual(mconn.execute("SELECT COUNT(*) FROM agricultural_markets").fetchone()[0], 2361)
                    self.assertEqual(mconn.execute("SELECT COUNT(*) FROM market_observations").fetchone()[0], 12427)
                else:
                    self.assertEqual(mconn.execute("SELECT COUNT(*) FROM agricultural_markets").fetchone()[0], 13)
                    self.assertEqual(mconn.execute("SELECT COUNT(*) FROM market_observations").fetchone()[0], 4)
            finally:
                mconn.close()

    def test_v7_migration_and_rollback_preserve_v6_review_queue_and_market_db(self) -> None:
        pre_count = self.acq_svc.list_review_queue(limit=5)["total"]
        self.assertGreater(pre_count, 0)
        self.assertEqual(self.app_db.get_schema_version(), 7)
        reverted = self.app_db.rollback_migration(target_version=6)
        self.assertEqual(reverted, [7])
        self.assertEqual(self.app_db.get_schema_version(), 6)
        reapplied = self.app_db.ensure_migrated()
        self.assertEqual(reapplied, [7])
        self.assertEqual(self.app_db.get_schema_version(), 7)
        self.assertEqual(self.acq_svc.list_review_queue(limit=5)["total"], pre_count)
        rel = self.app_db.get_reliability_status()
        self.assertEqual(rel["integrity"], "ok")
        self.assertEqual(rel["foreign_key_issues"], 0)


if __name__ == "__main__":
    unittest.main()
