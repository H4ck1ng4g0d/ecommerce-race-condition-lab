"""Integration tests use real HTTP semantics through FastAPI's TestClient."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lab"))
from http_api import create_app


class HttpRaceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = TemporaryDirectory()
        self.client = TestClient(create_app(str(Path(self.temp_dir.name) / "test.sqlite3")))

    def tearDown(self):
        self.client.close()
        self.temp_dir.cleanup()

    def test_vulnerable_two_concurrent_requests_breach_limit(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(self.client.post, "/basket/increment/vulnerable", json={"delta": 10}) for _ in range(2)]
            responses = [future.result(timeout=10) for future in futures]
        self.assertEqual(sorted(r.status_code for r in responses), [200, 200])
        oracle = self.client.get("/basket")
        self.assertEqual(oracle.status_code, 200)
        self.assertEqual(oracle.json()["quantity"], 110)
        self.assertEqual(oracle.json()["invariant"], "VIOLATED")

    def test_safe_concurrent_requests_respect_limit(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(self.client.post, "/basket/increment/safe", json={"delta": 10}) for _ in range(2)]
            responses = [future.result(timeout=10) for future in futures]
        self.assertEqual(sorted(r.status_code for r in responses), [200, 409])
        oracle = self.client.get("/basket")
        self.assertEqual(oracle.status_code, 200)
        self.assertEqual(oracle.json()["quantity"], 100)
        self.assertEqual(oracle.json()["invariant"], "RESPECTED")


if __name__ == "__main__":
    unittest.main()
