"""Login + v2 API tests (run with: python -m unittest discover -s tests)."""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class AuthTokenTests(unittest.TestCase):
    def test_token_roundtrip_and_tamper(self):
        os.environ["TEAM_PASSWORD"] = "pw-test"
        import auth
        tok = auth.make_token("Parthav")
        self.assertEqual(auth.read_token(tok), "Parthav")
        self.assertIsNone(auth.read_token(tok[:-3] + "AAA"))
        self.assertTrue(auth.check_password("pw-test"))
        self.assertFalse(auth.check_password("nope"))
        os.environ.pop("TEAM_PASSWORD")


class V2FlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["TEAM_PASSWORD"] = "pw-test"
        from fastapi.testclient import TestClient
        import main
        cls.main = main
        cls.c = TestClient(main.app)
        db = main.load_db()
        cls.tid = "TEST-V2-1"
        db["tenders"][cls.tid] = {"t247_id": cls.tid, "ref_no": "T/1", "brief": "GIS survey test", "org_name": "Test ULB",
                                  "deadline": "31-12-2099", "verdict": "BID", "status": "Identified"}
        main.save_db(db)

    @classmethod
    def tearDownClass(cls):
        db = cls.main.load_db()
        db["tenders"].pop(cls.tid, None)
        cls.main.save_db(db)
        os.environ.pop("TEAM_PASSWORD", None)

    def test_flow(self):
        c = self.c
        self.assertEqual(c.get("/api/v2/today").status_code, 401)
        self.assertEqual(c.get("/", headers={"Accept": "text/html"}, follow_redirects=False).status_code, 303)
        self.assertEqual(c.get("/healthz").status_code, 200)
        self.assertEqual(c.post("/api/v2/login", json={"name": "T", "password": "bad"}).status_code, 401)
        self.assertEqual(c.post("/api/v2/login", json={"name": "Tester", "password": "pw-test"}).status_code, 200)
        today = c.get("/api/v2/today").json()
        self.assertIn(self.tid, [r["id"] for r in today["to_decide"]])
        lst = c.get("/api/v2/tenders", params={"q": "gis survey test"}).json()
        self.assertEqual(lst["items"][0]["id"], self.tid)
        self.assertNotIn("raw_text", c.get(f"/api/v2/tender/{self.tid}").json()["tender"])
        r = c.post(f"/api/v2/tender/{self.tid}", json={"status": "Analysed", "assigned_to": "Tester"}).json()
        self.assertEqual(r["summary"]["status"], "Analysed")
        board = {col["stage"]: [x["id"] for x in col["items"]] for col in c.get("/api/v2/tracker").json()["columns"]}
        self.assertIn(self.tid, board["Analysed"])
        acts = c.get("/api/v2/activity", params={"tid": self.tid}).json()["items"]
        self.assertEqual(acts[0]["user"], "Tester")
        c.post(f"/api/v2/tender/{self.tid}", json={"status": "Won"})
        self.assertGreaterEqual(c.get("/api/v2/results").json()["won"], 1)
        s = c.get("/api/v2/settings").json()
        self.assertTrue(s["login"])
        self.assertNotIn("AIza", str(s))
        self.assertEqual(c.get("/classic").status_code, 200)


if __name__ == "__main__":
    unittest.main()


class OpenModeTests(unittest.TestCase):
    """No TEAM_PASSWORD: app is open, name is optional, secrets never leak."""

    def test_open_mode(self):
        os.environ.pop("TEAM_PASSWORD", None)
        from fastapi.testclient import TestClient
        import main
        c = TestClient(main.app)
        self.assertEqual(c.get("/api/v2/today").status_code, 200)
        self.assertFalse(c.get("/api/v2/me").json()["login_required"])
        c.post("/api/v2/login", json={"name": "Parthav"})
        self.assertEqual(c.get("/api/v2/me").json()["name"], "Parthav")
        # a name cookie is not an admin credential
        if main.ADMIN_TOKEN:
            self.assertEqual(c.get("/config-full").status_code, 403)


class OutcomeTests(unittest.TestCase):
    def test_outcome_cleared_and_award_value(self):
        os.environ.pop("TEAM_PASSWORD", None)
        from fastapi.testclient import TestClient
        import main
        c = TestClient(main.app)
        db = main.load_db()
        tid = "TEST-V2-OUT"
        db["tenders"][tid] = {"t247_id": tid, "brief": "x", "deadline": "31-12-2099", "estimated_cost_cr": "5", "status": "Submitted"}
        main.save_db(db)
        try:
            c.post(f"/api/v2/tender/{tid}", json={"status": "Won", "outcome": "Won", "outcome_value": "7.5"})
            r = c.get("/api/v2/results").json()
            self.assertEqual(r["won"], 1)
            self.assertEqual(r["won_value_cr"], 7.5)
            c.post(f"/api/v2/tender/{tid}", json={"status": "Under Evaluation"})
            self.assertEqual(c.get("/api/v2/results").json()["won"], 0)
        finally:
            db = main.load_db()
            db["tenders"].pop(tid, None)
            main.save_db(db)
