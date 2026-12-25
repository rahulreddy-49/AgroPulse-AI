import asyncio
import os
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
import httpx

import main as app_main
from services.ml_service import CropPriceModel


def make_valid_csv(rows: int = 30) -> bytes:
    rng = random.Random(123)
    lines = ["rainfall,temperature,demand,region_id,price"]
    for _ in range(rows):
        rain = round(rng.uniform(400, 1800), 1)
        temp = round(rng.uniform(15, 38), 1)
        dem = round(rng.uniform(2.0, 9.5), 2)
        reg = rng.randint(0, 5)
        price = round(2350 + dem * 235 - 0.0012 * ((rain - 1050) ** 2) - 4.5 * ((temp - 25) ** 2) + reg * 110, 2)
        lines.append(f"{rain},{temp},{dem},{reg},{price}")
    return "\n".join(lines).encode("utf-8")


class UploadSecurityTests(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.test_model_dir = Path(self.tmp_dir.name)
        self.isolated_model = CropPriceModel(model_dir=self.test_model_dir, auto_init=True)
        self.orig_model = app_main.crop_model
        app_main.crop_model = self.isolated_model

        self.env_patch = patch.dict(
            os.environ,
            {
                "ADMIN_API_KEY": "test-admin-secret-key",
                "MAX_UPLOAD_BYTES": "65536",
            },
            clear=False,
        )
        self.env_patch.start()
        app_main.app.state.rate_limiter.reset()
        self.client = TestClient(app_main.app)

    def tearDown(self):
        self.env_patch.stop()
        app_main.crop_model = self.orig_model
        self.tmp_dir.cleanup()

    def test_upload_fails_closed_when_admin_key_not_configured(self):
        with patch.dict(os.environ, {"ADMIN_API_KEY": ""}, clear=False):
            resp = self.client.post(
                "/upload",
                headers={"X-Admin-API-Key": "anything"},
                files={"file": ("data.csv", make_valid_csv(), "text/csv")},
            )
            self.assertEqual(resp.status_code, 503)

    def test_upload_requires_auth_header(self):
        resp = self.client.post(
            "/upload",
            files={"file": ("data.csv", make_valid_csv(), "text/csv")},
        )
        self.assertEqual(resp.status_code, 401)

    def test_upload_rejects_invalid_admin_key(self):
        resp = self.client.post(
            "/upload",
            headers={"X-Admin-API-Key": "wrong-key"},
            files={"file": ("data.csv", make_valid_csv(), "text/csv")},
        )
        self.assertEqual(resp.status_code, 403)

    def test_upload_accepts_bearer_auth_and_retrains(self):
        resp = self.client.post(
            "/upload",
            headers={"Authorization": "Bearer test-admin-secret-key"},
            files={"file": ("data.csv", make_valid_csv(35), "text/csv")},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["status"], "success")
        self.assertEqual(body["model_version"], "2.1.0")
        self.assertEqual(body["accuracy_metrics"]["samples"], 35.0)

        pred = self.client.post(
            "/predict",
            json={"crop_name": "Wheat", "rainfall": 1000, "temperature": 25, "demand": 7.5, "region_id": 2},
        )
        self.assertEqual(pred.status_code, 200)
        self.assertEqual(pred.json()["model_version"], "2.1.0")

    def test_rejects_non_csv_extension_and_content_type(self):
        resp_ext = self.client.post(
            "/upload",
            headers={"X-Admin-API-Key": "test-admin-secret-key"},
            files={"file": ("data.txt", make_valid_csv(), "text/plain")},
        )
        self.assertEqual(resp_ext.status_code, 400)

        resp_ct = self.client.post(
            "/upload",
            headers={"X-Admin-API-Key": "test-admin-secret-key"},
            files={"file": ("data.csv", make_valid_csv(), "image/png")},
        )
        self.assertEqual(resp_ct.status_code, 400)

    def test_rejects_empty_and_binary_csv(self):
        resp_empty = self.client.post(
            "/upload",
            headers={"X-Admin-API-Key": "test-admin-secret-key"},
            files={"file": ("empty.csv", b"", "text/csv")},
        )
        self.assertEqual(resp_empty.status_code, 400)

        resp_bin = self.client.post(
            "/upload",
            headers={"X-Admin-API-Key": "test-admin-secret-key"},
            files={"file": ("bin.csv", b"a,b\x00,c\n1,2,3\n", "text/csv")},
        )
        self.assertEqual(resp_bin.status_code, 422)

    def test_rejects_missing_columns_insufficient_rows_and_out_of_range(self):
        missing_cols = b"rainfall,temperature\n100,25\n"
        r1 = self.client.post(
            "/upload",
            headers={"X-Admin-API-Key": "test-admin-secret-key"},
            files={"file": ("bad_cols.csv", missing_cols, "text/csv")},
        )
        self.assertEqual(r1.status_code, 422)

        too_few = make_valid_csv(10)
        r2 = self.client.post(
            "/upload",
            headers={"X-Admin-API-Key": "test-admin-secret-key"},
            files={"file": ("few.csv", too_few, "text/csv")},
        )
        self.assertEqual(r2.status_code, 422)

        bad_range_lines = ["rainfall,temperature,demand,region_id,price"] + [
            f"-50,25,5.0,1,{2500 + i * 10}" for i in range(25)
        ]
        r3 = self.client.post(
            "/upload",
            headers={"X-Admin-API-Key": "test-admin-secret-key"},
            files={"file": ("bad_range.csv", "\n".join(bad_range_lines).encode(), "text/csv")},
        )
        self.assertEqual(r3.status_code, 422)
        self.assertEqual(self.isolated_model.version, "2.0.0")

    def test_rejects_oversized_upload_streaming(self):
        # Exceed MAX_UPLOAD_BYTES=65536 without triggering missing-key auth failure
        oversized = make_valid_csv(2500)
        self.assertGreater(len(oversized), 65536)
        resp = self.client.post(
            "/upload",
            headers={"X-Admin-API-Key": "test-admin-secret-key"},
            files={"file": ("big.csv", oversized, "text/csv")},
        )
        self.assertEqual(resp.status_code, 413)
        self.assertEqual(self.isolated_model.version, "2.0.0")

    def test_failed_training_preserves_existing_model(self):
        orig_model_bytes = self.isolated_model.model_path.read_bytes()
        orig_version = self.isolated_model.version

        with patch.object(self.isolated_model, "_fit_and_persist", side_effect=RuntimeError("Simulated disk failure")):
            resp = self.client.post(
                "/upload",
                headers={"X-Admin-API-Key": "test-admin-secret-key"},
                files={"file": ("valid.csv", make_valid_csv(30), "text/csv")},
            )
            self.assertEqual(resp.status_code, 422)

        self.assertEqual(self.isolated_model.version, orig_version)
        self.assertEqual(self.isolated_model.model_path.read_bytes(), orig_model_bytes)
        pred = self.client.post(
            "/predict",
            json={"crop_name": "Rice", "rainfall": 1000, "temperature": 26, "demand": 8.0, "region_id": 1},
        )
        self.assertEqual(pred.status_code, 200)

    def test_concurrent_retraining_is_serialized_without_corruption(self):
        payload = make_valid_csv(30)

        async def run_concurrent():
            transport = httpx.ASGITransport(app=app_main.app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
                tasks = [
                    ac.post(
                        "/upload",
                        headers={"X-Admin-API-Key": "test-admin-secret-key"},
                        files={"file": ("concurrent.csv", payload, "text/csv")},
                    )
                    for _ in range(3)
                ]
                return await asyncio.gather(*tasks)

        results = asyncio.run(run_concurrent())
        statuses = [r.status_code for r in results]
        self.assertEqual(statuses, [200, 200, 200])
        versions = sorted([r.json()["model_version"] for r in results])
        self.assertEqual(versions, ["2.1.0", "2.2.0", "2.3.0"])
        self.assertEqual(self.isolated_model.version, "2.3.0")


if __name__ == "__main__":
    unittest.main()

