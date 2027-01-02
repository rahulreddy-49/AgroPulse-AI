"""P1.8 Expanded Verified Market Coverage, Preservation & Freshness test suite."""

from __future__ import annotations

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

import main as app_main
from services.app_db import AppDatabase
from services.auth_service import AuthService
from services.market_acquisition_service import MarketAcquisitionService


COHORT_A_STATES = [
    "Rajasthan",
    "West Bengal",
    "Odisha",
    "Kerala",
    "Tamil Nadu",
    "Haryana",
    "Andhra Pradesh",
    "Assam",
    "Tripura",
    "Delhi",
]


class P18ExpandedCoverageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.app_db_path = Path(self.tmp_dir.name) / "p18_app.db"
        self.app_db = AppDatabase(db_path=self.app_db_path)
        self.auth_svc = AuthService(app_db=self.app_db)

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def _login(self, client: TestClient, email: str, password: str) -> tuple[dict, dict]:
        res = client.post("/auth/login", json={"email": email, "password": password})
        self.assertEqual(res.status_code, 200)
        body = res.json()
        return body["user"], {"Authorization": f"Bearer {body['access_token']}"}

    def test_cohort_a_preserves_92_baseline_idempotency_conflict_guard_and_analytics(self) -> None:
        admin = self.auth_svc.bootstrap_admin(
            email="p18_admin@example.com",
            password="StrongPassword!123",
        )
        with (
            patch.object(app_main, "app_database", self.app_db),
            patch.object(app_main, "auth_service", self.auth_svc),
        ):
            app = app_main.create_app()
            client = TestClient(app)
            _, hdr_admin = self._login(client, "p18_admin@example.com", "StrongPassword!123")

            # 1. Stage & approve P1.7 4-state baseline (must yield exact 92 verified points on curated DB)
            from services.market_repository import get_market_db_path
            from tests.ci_market_fixture import has_curated_market_db

            is_curated = has_curated_market_db(get_market_db_path())
            p17_res = client.post(
                "/geo/acquisition/pilot-run",
                json={
                    "source_id": "isro_bhuvan_mandis_iom",
                    "pilot_states": ["Telangana", "Karnataka", "Gujarat", "Punjab"],
                    "stage_exact_matches": True,
                },
                headers=hdr_admin,
            )
            self.assertEqual(p17_res.status_code, 201)
            p17_data = p17_res.json()
            if not is_curated:
                # Verify idempotency, conflict preservation, and rollback flow against compact CI fixture
                self.assertGreater(p17_data["totals"]["exact_1to1_staged"], 0)
                ci_batch = p17_data["staged_batch_id"]
                self.assertEqual(client.post(f"/geo/enrichment/batches/{ci_batch}/approve", headers=hdr_admin).status_code, 200)
                base_cnt = client.get("/geo/markets/coverage").json()["verified_point_count"]
                self.assertEqual(base_cnt, p17_data["totals"]["exact_1to1_staged"])
                rerun_ci = client.post(
                    "/geo/acquisition/pilot-run",
                    json={"source_id": "isro_bhuvan_mandis_iom", "pilot_states": ["Telangana", "Gujarat"], "stage_exact_matches": True},
                    headers=hdr_admin,
                )
                self.assertEqual(rerun_ci.status_code, 201)
                self.assertEqual(rerun_ci.json()["totals"]["exact_1to1_staged"], 0)
                self.assertEqual(rerun_ci.json()["totals"]["already_verified_preserved"], base_cnt)
                self.assertEqual(client.post(f"/geo/enrichment/batches/{ci_batch}/rollback", headers=hdr_admin).status_code, 200)
                self.assertEqual(client.get("/geo/markets/coverage").json()["verified_point_count"], 0)
                return

            self.assertEqual(p17_data["totals"]["exact_1to1_staged"], 92)
            p17_batch_id = p17_data["staged_batch_id"]

            self.assertEqual(
                client.post(f"/geo/enrichment/batches/{p17_batch_id}/approve", headers=hdr_admin).status_code,
                200,
            )
            with self.app_db.connect(write=False) as conn:
                baseline_92 = {
                    str(r["market_id"]): (float(r["lat"]), float(r["lng"]), str(r["batch_id"]), str(r["verification_status"]))
                    for r in conn.execute(
                        "SELECT market_id, lat, lng, batch_id, verification_status FROM market_coordinate_verifications"
                    ).fetchall()
                }
            self.assertEqual(len(baseline_92), 92)

            # 2. Idempotent re-run on Punjab & Telangana must preserve all 92 points & avoid duplicate queue spam
            rerun = client.post(
                "/geo/acquisition/pilot-run",
                json={
                    "source_id": "isro_bhuvan_mandis_iom",
                    "pilot_states": ["Telangana", "Punjab"],
                    "stage_exact_matches": True,
                },
                headers=hdr_admin,
            )
            self.assertEqual(rerun.status_code, 201)
            self.assertEqual(rerun.json()["totals"]["exact_1to1_staged"], 0)
            self.assertGreaterEqual(rerun.json()["totals"]["already_verified_preserved"], 55)
            self.assertEqual(rerun.json()["review_items_created"], 0)

            # 3. Conflict submission against a verified baseline point never downgrades its VERIFIED status
            sample_mid, (s_lat, s_lng, s_batch, _) = next(iter(baseline_92.items()))
            bad_dry = client.post(
                "/geo/enrichment/dry-run",
                json={
                    "source_name": "Conflicting QA Probe",
                    "source_reference": "qa://conflict-probe",
                    "verification_method": "QA_CONFLICT_TEST",
                    "rows": [
                        {
                            "market_id": sample_mid,
                            "country_iso2": "IN",
                            "lat": round(s_lat + 0.25, 6),
                            "lng": round(s_lng + 0.25, 6),
                            "coordinate_granularity": "market_point",
                            "proposed_status": "VERIFIED",
                        }
                    ],
                },
                headers=hdr_admin,
            )
            self.assertEqual(bad_dry.status_code, 201)
            bad_batch_id = bad_dry.json()["id"]
            self.assertEqual(
                client.post(f"/geo/enrichment/batches/{bad_batch_id}/approve", headers=hdr_admin).status_code,
                200,
            )
            with self.app_db.connect(write=False) as conn:
                row_chk = conn.execute(
                    "SELECT lat, lng, batch_id, verification_status, candidate_coords_json FROM market_coordinate_verifications WHERE market_id = ?",
                    (sample_mid,),
                ).fetchone()
                self.assertEqual(str(row_chk["verification_status"]), "VERIFIED")
                self.assertEqual(float(row_chk["lat"]), s_lat)
                self.assertEqual(float(row_chk["lng"]), s_lng)
                self.assertEqual(str(row_chk["batch_id"]), s_batch)
                self.assertIn("qa", str(row_chk["candidate_coords_json"]).lower())

            # 4. Controlled Cohort A dry-run -> explicit approval -> 174 total verified points
            coha_res = client.post(
                "/geo/acquisition/pilot-run",
                json={
                    "source_id": "isro_bhuvan_mandis_iom",
                    "pilot_states": COHORT_A_STATES,
                    "stage_exact_matches": True,
                },
                headers=hdr_admin,
            )
            self.assertEqual(coha_res.status_code, 201)
            coha = coha_res.json()
            self.assertEqual(coha["totals"]["exact_1to1_staged"], 82)
            self.assertEqual(coha["staged_batch_status"], "DRY_RUN")
            # Still 92 before approval
            self.assertEqual(client.get("/geo/markets/coverage").json()["verified_point_count"], 92)

            coha_batch_id = coha["staged_batch_id"]
            self.assertEqual(
                client.post(f"/geo/enrichment/batches/{coha_batch_id}/approve", headers=hdr_admin).status_code,
                200,
            )
            cov_after = client.get("/geo/markets/coverage").json()
            self.assertEqual(cov_after["verified_point_count"], 174)
            self.assertEqual(cov_after["india_agmarknet_coverage"]["verified_point_count"], 174)
            self.assertAlmostEqual(cov_after["verified_india_coverage_pct"], round((174 / 2327) * 100.0, 2), places=2)
            self.assertAlmostEqual(cov_after["verified_point_pct"], round((174 / 2361) * 100.0, 2), places=2)

            # Assert all 92 original P1.7 verified points remain intact with original coordinates & batch
            with self.app_db.connect(write=False) as conn:
                for mid, (lat0, lng0, b0, st0) in baseline_92.items():
                    cur = conn.execute(
                        "SELECT lat, lng, batch_id, verification_status FROM market_coordinate_verifications WHERE market_id = ?",
                        (mid,),
                    ).fetchone()
                    self.assertEqual((float(cur["lat"]), float(cur["lng"]), str(cur["batch_id"]), str(cur["verification_status"])), (lat0, lng0, b0, st0))

            # 5. Analytics, Source Freshness & Review Queue search/district/rejection filtering
            an = client.get("/geo/markets/analytics").json()
            self.assertGreaterEqual(len(an["source_freshness_series"]), 7)
            self.assertGreater(len(an["rejection_breakdown_series"]), 0)
            self.assertGreaterEqual(len(an["milestone_coverage_progression"]), 3)
            bhuvan_src = next(s for s in an["source_freshness_series"] if s["source_id"] == "isro_bhuvan_mandis_iom")
            self.assertEqual(bhuvan_src["verified_market_count"], 174)
            self.assertEqual(bhuvan_src["publication_date"], "2026-12-17")
            self.assertEqual(bhuvan_src["freshness_status"], "CURRENT")
            self.assertIsNotNone(bhuvan_src["last_acquisition_at"])
            self.assertIsNotNone(bhuvan_src["last_successful_verification_at"])
            tn_src = next(s for s in an["source_freshness_series"] if s["source_id"] == "tn_agrimarketing_dir")
            self.assertEqual(tn_src["freshness_status"], "UNAVAILABLE")

            rq_filtered = client.get(
                "/geo/reconciliation/review-queue?match_classification=GEOMETRY_REJECTED&rejection_category=OUTSIDE_STORED_DISTRICT_POLYGON&pilot_state=Telangana",
                headers=hdr_admin,
            )
            self.assertEqual(rq_filtered.status_code, 200)
            self.assertGreater(rq_filtered.json()["total"], 0)
            self.assertIn("Telangana", rq_filtered.json()["available_states"])
            self.assertEqual(
                rq_filtered.json()["items"][0]["rejection_category"],
                "OUTSIDE_STORED_DISTRICT_POLYGON",
            )

            # 6. Execute Cohort B dry-run & approval on top of Cohort A -> 174 -> 297 verified points
            cohb_res = client.post(
                "/geo/acquisition/pilot-run",
                json={
                    "source_id": "isro_bhuvan_mandis_iom",
                    "pilot_states": ["Maharashtra", "Madhya Pradesh", "Uttar Pradesh"],
                    "stage_exact_matches": True,
                },
                headers=hdr_admin,
            )
            self.assertEqual(cohb_res.status_code, 201)
            cohb = cohb_res.json()
            self.assertEqual(cohb["totals"]["exact_1to1_staged"], 123)
            self.assertEqual(cohb["totals"]["ambiguous_held_for_review"], 645)
            self.assertEqual(cohb["staged_batch_status"], "DRY_RUN")
            self.assertEqual(client.get("/geo/markets/coverage").json()["verified_point_count"], 174)

            cohb_batch_id = cohb["staged_batch_id"]
            self.assertEqual(
                client.post(f"/geo/enrichment/batches/{cohb_batch_id}/approve", headers=hdr_admin).status_code,
                200,
            )
            cov_b = client.get("/geo/markets/coverage").json()
            self.assertEqual(cov_b["verified_point_count"], 297)
            self.assertAlmostEqual(cov_b["verified_india_coverage_pct"], round((297 / 2327) * 100.0, 2), places=2)
            self.assertAlmostEqual(cov_b["verified_point_pct"], round((297 / 2361) * 100.0, 2), places=2)

            # Assert all 92 P1.7 baseline points still remain byte-for-byte intact after Cohort B
            with self.app_db.connect(write=False) as conn:
                for mid, (lat0, lng0, b0, st0) in baseline_92.items():
                    cur = conn.execute(
                        "SELECT lat, lng, batch_id, verification_status FROM market_coordinate_verifications WHERE market_id = ?",
                        (mid,),
                    ).fetchone()
                    self.assertEqual((float(cur["lat"]), float(cur["lng"]), str(cur["batch_id"]), str(cur["verification_status"])), (lat0, lng0, b0, st0))

            # 7. Sequential rollbacks of Cohort B (297 -> 174) and Cohort A (174 -> 92) restore exact baseline
            self.assertEqual(client.post(f"/geo/enrichment/batches/{cohb_batch_id}/rollback", headers=hdr_admin).status_code, 200)
            self.assertEqual(client.get("/geo/markets/coverage").json()["verified_point_count"], 174)
            rb = client.post(f"/geo/enrichment/batches/{coha_batch_id}/rollback", headers=hdr_admin)
            self.assertEqual(rb.status_code, 200)
            self.assertEqual(client.get("/geo/markets/coverage").json()["verified_point_count"], 92)


if __name__ == "__main__":
    unittest.main()
