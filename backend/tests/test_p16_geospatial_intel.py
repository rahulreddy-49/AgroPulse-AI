"""P1.6 Verified Market Geospatial Intelligence comprehensive test suite."""

from __future__ import annotations

import io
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
from services.geospatial_intel_service import (
    GeospatialIntelligenceService,
    normalize_market_identity_name,
    validate_wgs84_coordinate,
)


class P16GeospatialIntelTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.app_db_path = Path(self.tmp_dir.name) / "p16_app.db"
        self.app_db = AppDatabase(db_path=self.app_db_path)
        self.auth_svc = AuthService(app_db=self.app_db)

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def _login(self, client: TestClient, email: str, password: str) -> tuple[dict, dict]:
        res = client.post("/auth/login", json={"email": email, "password": password})
        self.assertEqual(res.status_code, 200)
        body = res.json()
        return body["user"], {"Authorization": f"Bearer {body['access_token']}"}

    def test_coordinate_and_identity_validation_helpers(self) -> None:
        # Null island and invalid WGS84 bounds rejected strictly
        with self.assertRaises(ValueError):
            validate_wgs84_coordinate(0.0, 0.0)
        with self.assertRaises(ValueError):
            validate_wgs84_coordinate(95.0, 78.0)
        with self.assertRaises(ValueError):
            validate_wgs84_coordinate(18.5, -190.0)
        with self.assertRaises(ValueError):
            validate_wgs84_coordinate(float("nan"), 78.0)
        self.assertEqual(validate_wgs84_coordinate("18.6725123", "78.0941234"), (18.672512, 78.094123))

        # Market name normalization strips suffixes without collapsing distinct cities
        self.assertEqual(normalize_market_identity_name("APMC Bagasara"), normalize_market_identity_name("Bagasara"))
        self.assertEqual(normalize_market_identity_name("Babra APMC"), normalize_market_identity_name("Babra"))
        self.assertNotEqual(normalize_market_identity_name("Gultekdi Market Yard"), normalize_market_identity_name("Nizamabad Yard"))

    def test_audit_dry_run_conflict_approve_rollback_distance_and_rbac(self) -> None:
        admin = self.auth_svc.bootstrap_admin(
            email="geo_admin@example.com",
            password="StrongPassword!123",
        )
        self.auth_svc.create_user_by_admin(
            email="geo_farmer@example.com",
            password="StrongPassword!123",
            display_name="Farmer Geo",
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

            # 1. Coverage baseline: exact curated production counts locally, exact fixture counts in CI
            from services.market_repository import get_market_db_path
            from tests.ci_market_fixture import has_curated_market_db

            is_curated = has_curated_market_db(get_market_db_path())
            cov_res = client.get("/geo/markets/coverage")
            self.assertEqual(cov_res.status_code, 200)
            cov = cov_res.json()
            if is_curated:
                self.assertEqual(cov["total_markets"], 2361)
                self.assertEqual(cov["verified_point_count"], 0)
                self.assertEqual(cov["newly_verified_coordinates_count"], 0)
                self.assertEqual(cov["unverified_centroid_count"], 133)
                self.assertEqual(cov["unlocated_count"], 2228)
                self.assertGreater(cov["quality_issues_summary"]["same_district_duplicate_groups"], 0)
                self.assertGreater(cov["quality_issues_summary"]["state_only_admin_links"], 0)
            else:
                self.assertEqual(cov["total_markets"], 13)
                self.assertEqual(cov["verified_point_count"], 0)
                self.assertEqual(cov["unverified_centroid_count"], 5)
                self.assertEqual(cov["unlocated_count"], 8)
                self.assertGreater(cov["quality_issues_summary"]["same_district_duplicate_groups"], 0)

            # verified_only=true returns 0 pins on baseline (never returns district centroids as verified pins!)
            ver_base = client.get("/geo/markets/verified?verified_only=true").json()
            self.assertEqual(ver_base["total"], 0)
            self.assertEqual(ver_base["items"], [])

            # Quality issues pagination & filtering work cleanly
            qi = client.get("/geo/markets/quality-issues?issue_type=DUPLICATE_NORMALIZED_NAME&limit=10").json()
            if is_curated:
                self.assertGreater(qi["total"], 10)
                self.assertEqual(len(qi["items"]), 10)
            else:
                self.assertGreater(qi["total"], 0)
                self.assertEqual(len(qi["items"]), qi["total"])

            # Pairwise distance is withheld cleanly when markets are only centroid/unlocated
            m1 = "india_telangana_nizamabad_nizamabad-turmeric-yard"
            m2 = "india_telangana_warangal_enumamula-grain-market"
            dist_before = client.get(f"/geo/markets/compare-distance?origin_market_id={m1}&destination_market_id={m2}")
            self.assertEqual(dist_before.status_code, 200)
            self.assertFalse(dist_before.json()["eligible"])
            self.assertIsNone(dist_before.json()["distance_km"])
            self.assertFalse(dist_before.json()["logistics_cost_inferred"])

            # 2. Enrichment endpoints reject unauthenticated (401) and non-admin FARMER (403)
            self.assertEqual(client.get("/geo/enrichment/batches").status_code, 401)
            _, hdr_farmer = self._login(client, "geo_farmer@example.com", "StrongPassword!123")
            self.assertEqual(client.get("/geo/enrichment/batches", headers=hdr_farmer).status_code, 403)
            self.assertEqual(
                client.post(
                    "/geo/enrichment/dry-run",
                    json={"source_name": "Unauthorized", "rows": [{"market_id": m1, "lat": 18.67, "lng": 78.09}]},
                    headers=hdr_farmer,
                ).status_code,
                403,
            )

            _, hdr_admin = self._login(client, "geo_admin@example.com", "StrongPassword!123")

            # Formula injection blocked with 422
            self.assertEqual(
                client.post(
                    "/geo/enrichment/dry-run",
                    json={
                        "source_name": "=CMD()",
                        "rows": [{"market_id": m1, "lat": 18.6725, "lng": 78.0941}],
                    },
                    headers=hdr_admin,
                ).status_code,
                422,
            )

            # Dry-run with:
            # - Row 1: m1 valid VERIFIED market_point inside Telangana
            # - Row 2: m2 valid VERIFIED market_point inside Telangana
            # - Row 3: centroid claiming VERIFIED -> automatically downgraded to UNVERIFIED
            # - Row 4: out-of-region coords (London lng=-0.12 for India market) -> CONFLICT_HOLD
            # - Row 5: duplicate m1 in same batch -> DUPLICATE_IN_BATCH
            # - Row 6: candidate without promotion -> PROPOSED_CANDIDATE
            m3 = "IN_AGMARKNET_gujarat_amreli_babra"
            m4 = "IN_AGMARKNET_assam_tinsukia_tinsukia_market"
            m5 = "IN_AGMARKNET_gujarat_amreli_dhari"
            dry_res = client.post(
                "/geo/enrichment/dry-run",
                json={
                    "source_name": "Gazetted Mandi Survey Test",
                    "source_reference": "https://example.gov.in/mandi-gis",
                    "verification_method": "AUTHORITATIVE_SURVEY_MATCH",
                    "rows": [
                        {
                            "market_id": m1,
                            "lat": 18.6725,
                            "lng": 78.0941,
                            "coordinate_granularity": "market_point",
                            "proposed_status": "VERIFIED",
                            "source_reference": "https://example.gov.in/nizamabad",
                        },
                        {
                            "market_id": m2,
                            "lat": 17.9689,
                            "lng": 79.5941,
                            "coordinate_granularity": "market_point",
                            "proposed_status": "VERIFIED",
                            "source_reference": "https://example.gov.in/warangal",
                        },
                        {
                            "market_id": m3,
                            "lat": 21.845,
                            "lng": 71.305,
                            "coordinate_granularity": "district_centroid",
                            "proposed_status": "VERIFIED",
                            "source_reference": "centroid-source",
                        },
                        {
                            "market_id": m4,
                            "lat": 51.5074,
                            "lng": -0.1278,
                            "coordinate_granularity": "market_point",
                            "proposed_status": "VERIFIED",
                            "source_reference": "bad-coord",
                        },
                        {
                            "market_id": m1,
                            "lat": 18.6725,
                            "lng": 78.0941,
                            "coordinate_granularity": "market_point",
                            "proposed_status": "VERIFIED",
                        },
                        {
                            "market_id": m5,
                            "lat": 21.33,
                            "lng": 71.02,
                            "coordinate_granularity": "market_point",
                            "proposed_status": "CANDIDATE",
                        },
                    ],
                },
                headers=hdr_admin,
            )
            self.assertEqual(dry_res.status_code, 201)
            batch = dry_res.json()
            self.assertEqual(batch["status"], "DRY_RUN")
            disps = {it["row_number"]: it["stage_disposition"] for it in batch["items"]}
            self.assertEqual(disps[1], "PROPOSED_VERIFIED")
            self.assertEqual(disps[2], "PROPOSED_VERIFIED")
            self.assertEqual(disps[3], "PROPOSED_UNVERIFIED")
            self.assertEqual(disps[4], "CONFLICT_HOLD")
            self.assertEqual(disps[5], "DUPLICATE_IN_BATCH")
            self.assertEqual(disps[6], "PROPOSED_CANDIDATE")

            # Dry-run must NOT alter live verified count before explicit approval
            self.assertEqual(client.get("/geo/markets/coverage").json()["newly_verified_coordinates_count"], 0)

            # 3. Approve batch explicitly
            app_res = client.post(
                f"/geo/enrichment/batches/{batch['id']}/approve",
                json={"notes": "Approved test points"},
                headers=hdr_admin,
            )
            self.assertEqual(app_res.status_code, 200)
            self.assertEqual(app_res.json()["status"], "APPROVED")

            # Now m1 and m2 are VERIFIED (count=2), m5 stays CANDIDATE (never promoted!), m4 is CONFLICTED
            cov_after = client.get("/geo/markets/coverage").json()
            self.assertEqual(cov_after["newly_verified_coordinates_count"], 2)
            self.assertEqual(cov_after["verified_point_count"], 2)
            self.assertEqual(cov_after["candidate_count"], 1)
            self.assertEqual(cov_after["conflicted_count"], 1)

            # Pairwise Haversine succeeds strictly between the two VERIFIED points
            dist_after = client.get(f"/geo/markets/compare-distance?origin_market_id={m1}&destination_market_id={m2}").json()
            self.assertTrue(dist_after["eligible"])
            self.assertGreater(dist_after["distance_km"], 100.0)
            self.assertFalse(dist_after["logistics_cost_inferred"])

            # Provenance detail includes verified metadata + comparable market + recent observations
            prov = client.get(f"/geo/markets/{m1}/provenance").json()
            self.assertEqual(prov["market"]["coord_verification_status"], "VERIFIED")
            self.assertTrue(prov["distance_eligibility"]["eligible"])
            self.assertEqual(len(prov["geographically_comparable_markets"]), 1)

            # Guard: weaker CANDIDATE submission cannot overwrite stronger VERIFIED m1
            weaker_dry = client.post(
                "/geo/enrichment/dry-run",
                json={
                    "source_name": "Weaker Source",
                    "rows": [
                        {
                            "market_id": m1,
                            "lat": 18.6725,
                            "lng": 78.0941,
                            "coordinate_granularity": "market_point",
                            "proposed_status": "CANDIDATE",
                        }
                    ],
                },
                headers=hdr_admin,
            ).json()
            self.assertEqual(weaker_dry["items"][0]["stage_disposition"], "SKIPPED_WEAKER_THAN_EXISTING")

            # Guard: divergent coordinate >5km on m1 triggers CONFLICT_HOLD instead of blind overwrite
            conflict_dry = client.post(
                "/geo/enrichment/dry-run",
                json={
                    "source_name": "Conflicting Source",
                    "rows": [
                        {
                            "market_id": m1,
                            "lat": 17.50,
                            "lng": 78.50,
                            "coordinate_granularity": "market_point",
                            "proposed_status": "VERIFIED",
                            "source_reference": "conflict-ref",
                        }
                    ],
                },
                headers=hdr_admin,
            ).json()
            self.assertEqual(conflict_dry["items"][0]["stage_disposition"], "CONFLICT_HOLD")

            # CSV dry-run import endpoint
            csv_body = "market_id,lat,lng,coordinate_granularity,proposed_status,source_reference\n"
            csv_body += f"{m3},21.8451,71.3052,market_point,CANDIDATE,csv-ref\n"
            csv_res = client.post(
                "/geo/enrichment/dry-run-csv?source_name=CSV_Test",
                files={"file": ("test.csv", io.BytesIO(csv_body.encode("utf-8")), "text/csv")},
                headers=hdr_admin,
            )
            self.assertEqual(csv_res.status_code, 201)
            self.assertEqual(csv_res.json()["items"][0]["stage_disposition"], "PROPOSED_CANDIDATE")

            # 4. Rollback approved batch restores exact previous state (verified back to 0!)
            rb_res = client.post(
                f"/geo/enrichment/batches/{batch['id']}/rollback",
                json={"notes": "Rollback verification"},
                headers=hdr_admin,
            )
            self.assertEqual(rb_res.status_code, 200)
            self.assertEqual(rb_res.json()["status"], "ROLLED_BACK")
            self.assertEqual(client.get("/geo/markets/coverage").json()["verified_point_count"], 0)
            self.assertEqual(client.get("/geo/markets/coverage").json()["newly_verified_coordinates_count"], 0)

            # Audit log records DRY_RUN, APPROVE, and ROLLBACK events
            with self.app_db.connect(write=False) as conn:
                actions = [
                    r[0]
                    for r in conn.execute(
                        "SELECT action FROM audit_logs WHERE action LIKE 'GEO_ENRICHMENT_%' ORDER BY id ASC"
                    ).fetchall()
                ]
            self.assertIn("GEO_ENRICHMENT_DRY_RUN", actions)
            self.assertIn("GEO_ENRICHMENT_APPROVE", actions)
            self.assertIn("GEO_ENRICHMENT_ROLLBACK", actions)

    def test_v5_migration_and_rollback_preserve_v1_to_v4_and_market_db(self) -> None:
        self.assertEqual(self.app_db.get_schema_version(), 7)
        reverted = self.app_db.rollback_migration(target_version=4)
        self.assertEqual(reverted, [7, 6, 5])
        self.assertEqual(self.app_db.get_schema_version(), 4)
        reapplied = self.app_db.ensure_migrated()
        self.assertEqual(reapplied, [5, 6, 7])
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
