"""P1.7 Trusted Market Data Acquisition, Identity Reconciliation & Pilot test suite."""

from __future__ import annotations

import hashlib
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
from services.market_acquisition_service import (
    BHUVAN_GPKG_SHA256,
    MarketAcquisitionService,
    parse_gpkg_point_blob,
)


class P17MarketAcquisitionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.app_db_path = Path(self.tmp_dir.name) / "p17_app.db"
        self.app_db = AppDatabase(db_path=self.app_db_path)
        self.auth_svc = AuthService(app_db=self.app_db)

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def _login(self, client: TestClient, email: str, password: str) -> tuple[dict, dict]:
        res = client.post("/auth/login", json={"email": email, "password": password})
        self.assertEqual(res.status_code, 200)
        body = res.json()
        return body["user"], {"Authorization": f"Bearer {body['access_token']}"}

    def test_bhuvan_gpkg_archive_checksum_and_parser(self) -> None:
        gpkg_zip = BACKEND_DIR / "data" / "geo" / "bhuvan_mandis_2026_12.gpkg.zip"
        self.assertTrue(gpkg_zip.exists(), "Verified Bhuvan GeoPackage zip missing.")
        digest = hashlib.sha256(gpkg_zip.read_bytes()).hexdigest().upper()
        self.assertEqual(digest, BHUVAN_GPKG_SHA256)

        acq = MarketAcquisitionService(app_db=self.app_db)
        rows = acq.load_bhuvan_gpkg_records(gpkg_zip)
        self.assertEqual(len(rows), 3327)
        self.assertEqual(parse_gpkg_point_blob(b"invalid"), (None, None))

    def test_sources_pilot_reconciliation_review_queue_analytics_and_rbac(self) -> None:
        admin = self.auth_svc.bootstrap_admin(
            email="p17_admin@example.com",
            password="StrongPassword!123",
        )
        self.auth_svc.create_user_by_admin(
            email="p17_farmer@example.com",
            password="StrongPassword!123",
            display_name="Farmer P17",
            role="FARMER",
            actor_id=admin["id"],
            actor_role=admin["role"],
        )

        with (
            patch.object(app_main, "app_database", self.app_db),
            patch.object(app_main, "auth_service", self.auth_svc),
        ):
            app = app_main.create_app()
            client = TestClient(app)

            # 1. Public source catalog & baseline analytics
            src_res = client.get("/geo/sources/catalog")
            self.assertEqual(src_res.status_code, 200)
            sources = src_res.json()["sources"]
            src_ids = {s["source_id"] for s in sources}
            self.assertIn("isro_bhuvan_mandis_iom", src_ids)
            self.assertIn("agmarknet_datagov_prices", src_ids)
            self.assertIn("enam_portal_directory", src_ids)

            an_base = client.get("/geo/markets/analytics")
            self.assertEqual(an_base.status_code, 200)
            self.assertEqual(an_base.json()["coverage_summary"]["verified_point_count"], 0)

            # 2. Admin-only RBAC boundaries on pilot-run and review queue
            self.assertEqual(client.get("/geo/reconciliation/review-queue").status_code, 401)
            _, hdr_farmer = self._login(client, "p17_farmer@example.com", "StrongPassword!123")
            self.assertEqual(client.get("/geo/reconciliation/review-queue", headers=hdr_farmer).status_code, 403)
            self.assertEqual(
                client.post(
                    "/geo/acquisition/pilot-run",
                    json={"pilot_states": ["Telangana"]},
                    headers=hdr_farmer,
                ).status_code,
                403,
            )

            _, hdr_admin = self._login(client, "p17_admin@example.com", "StrongPassword!123")

            # 3. Execute controlled Telangana + Gujarat pilot (stages dry-run, never auto-verifies!)
            from services.market_repository import get_market_db_path
            from tests.ci_market_fixture import has_curated_market_db

            is_curated = has_curated_market_db(get_market_db_path())
            pilot_res = client.post(
                "/geo/acquisition/pilot-run",
                json={
                    "source_id": "isro_bhuvan_mandis_iom",
                    "pilot_states": ["Telangana", "Gujarat"],
                    "stage_exact_matches": True,
                },
                headers=hdr_admin,
            )
            self.assertEqual(pilot_res.status_code, 201)
            pilot = pilot_res.json()
            expected_exact = 24 if is_curated else 4
            self.assertEqual(pilot["totals"]["exact_1to1_staged"], expected_exact)
            self.assertGreater(pilot["totals"]["ambiguous_held_for_review"], 0)
            if is_curated:
                self.assertGreater(pilot["totals"]["geometry_rejected"], 0)
            self.assertEqual(pilot["staged_batch_status"], "DRY_RUN")

            # Dry-run alone still keeps verified_point_count == 0
            self.assertEqual(client.get("/geo/markets/coverage").json()["verified_point_count"], 0)

            # Review queue contains AMBIGUOUS_TWIN items (never auto-merged!)
            rq = client.get("/geo/reconciliation/review-queue?match_classification=AMBIGUOUS_TWIN&limit=10", headers=hdr_admin).json()
            self.assertGreater(rq["total"], 0)
            amb_item = rq["items"][0]
            self.assertGreater(len(amb_item["candidate_market_ids"]), 1)

            # Approve dry-run batch explicitly -> updates verified_point_count to expected_exact
            app_res = client.post(
                f"/geo/enrichment/batches/{pilot['staged_batch_id']}/approve",
                json={"notes": "Explicit pilot approval"},
                headers=hdr_admin,
            )
            self.assertEqual(app_res.status_code, 200)
            self.assertEqual(client.get("/geo/markets/coverage").json()["verified_point_count"], expected_exact)

            # Resolve one AMBIGUOUS_TWIN manually via review queue -> adds +1 verified point cleanly
            chosen_cid = amb_item["candidate_market_ids"][0]
            res_rev = client.post(
                f"/geo/reconciliation/review-queue/{amb_item['id']}/resolve",
                json={"resolution_status": "APPROVED_MATCH", "matched_market_id": chosen_cid, "notes": "Verified manual match"},
                headers=hdr_admin,
            )
            self.assertEqual(res_rev.status_code, 200)
            self.assertEqual(res_rev.json()["resolution_status"], "APPROVED_MATCH")
            self.assertEqual(client.get("/geo/markets/coverage").json()["verified_point_count"], expected_exact + 1)

            # Reject a GEOMETRY_REJECTED item when present -> verified_point_count stays unchanged
            rej_q = client.get("/geo/reconciliation/review-queue?match_classification=GEOMETRY_REJECTED&limit=5", headers=hdr_admin).json()
            if is_curated or rej_q["items"]:
                rej_item = rej_q["items"][0]
                res_rej = client.post(
                    f"/geo/reconciliation/review-queue/{rej_item['id']}/resolve",
                    json={"resolution_status": "REJECTED", "notes": "Shared duplicate geometry rejected"},
                    headers=hdr_admin,
                )
                self.assertEqual(res_rej.status_code, 200)
                self.assertEqual(client.get("/geo/markets/coverage").json()["verified_point_count"], expected_exact + 1)

            # Analytics reflects updated verified states & review resolutions dynamically
            an_after = client.get("/geo/markets/analytics").json()
            self.assertEqual(an_after["coverage_summary"]["verified_point_count"], expected_exact + 1)
            self.assertGreater(len(an_after["recent_pilot_runs"]), 0)
            self.assertGreater(len(an_after["enrichment_history_series"]), 0)

            # Audit log captures pilot run and review resolution events
            with self.app_db.connect(write=False) as conn:
                actions = [r[0] for r in conn.execute("SELECT action FROM audit_logs").fetchall()]
            self.assertIn("GEO_ACQUISITION_PILOT_RUN", actions)
            self.assertIn("GEO_IDENTITY_REVIEW_RESOLVE", actions)

    def test_v6_migration_and_rollback_preserve_v5_and_market_db(self) -> None:
        self.assertEqual(self.app_db.get_schema_version(), 7)
        reverted = self.app_db.rollback_migration(target_version=5)
        self.assertEqual(reverted, [7, 6])
        self.assertEqual(self.app_db.get_schema_version(), 5)
        reapplied = self.app_db.ensure_migrated()
        self.assertEqual(reapplied, [6, 7])
        self.assertEqual(self.app_db.get_schema_version(), 7)

        from services.market_repository import get_market_db_path
        from tests.ci_market_fixture import has_curated_market_db

        market_db = get_market_db_path()
        conn = sqlite3.connect(f"file:{market_db}?mode=ro", uri=True)
        try:
            self.assertEqual(conn.execute("PRAGMA journal_mode").fetchone()[0].lower(), "delete")
            cnt = conn.execute("SELECT COUNT(*) FROM market_observations").fetchone()[0]
            if has_curated_market_db(market_db):
                self.assertEqual(cnt, 12427)
            else:
                self.assertGreaterEqual(cnt, 3)
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
