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


class ExperienceTests(unittest.TestCase):
    def test_reading_and_matching(self):
        import experience
        n = experience.read_criterion("at least 2 GIS projects of Rs 5 Cr each for Govt in the last 7 years")
        self.assertEqual((n["count"], n["value_cr"], n["years"]), (2, 5.0, 7))
        self.assertIn("gis", n["domains"])
        projects = [{"name": "GIS city", "client": "Ahmedabad Municipal Corporation", "value_cr": 10, "status": "Completed", "fy": "FY 2022-23", "tags": ["GIS"]},
                    {"name": "GIS ERP", "client": "Pimpri Chinchwad Smart City", "value_cr": 60, "status": "Ongoing", "role": "Consortium Member", "tags": ["GIS", "ERP"]}]
        self.assertEqual(experience.match("one GIS project of Rs 5 crore", projects=projects)["status"], "Met")
        self.assertEqual(experience.match("one ERP project of Rs 50 crore", projects=projects)["status"], "Conditional")
        self.assertEqual(experience.match("one drone survey project of 100 sq km", projects=projects)["status"], "Not Met")
        self.assertTrue(experience.same_project({"client": "PCMC", "value_cr": 72.2}, {"client": "Pimpri-Chinchwad Smart City", "value_cr": 61.19}))

    def test_focus_text_cuts_long_rfp(self):
        from ai_analyzer import focus_text
        txt = "intro " * 5000 + "Pre-Qualification Criteria: turnover 5 Cr. " + "filler " * 40000 + "Technical Evaluation marks 70. " + "end " * 20000
        out = focus_text(txt, ["pq", "tq"], 40000)
        self.assertLessEqual(len(out), 40000)
        self.assertIn("Pre-Qualification Criteria", out)
        self.assertIn("Technical Evaluation", out)


class ExperienceStrictTests(unittest.TestCase):
    P = [{"name": "GIS city", "client": "Ahmedabad Municipal Corporation", "value_cr": 10, "status": "Completed", "tags": ["GIS"]},
         {"name": "Mobile GIS app", "client": "KVIC", "value_cr": 5, "status": "Completed", "fy": "FY 2023-24", "tags": ["GIS", "Mobile App"]}]

    def test_all_named_kinds_required(self):
        import experience
        self.assertNotEqual(experience.match("one mobile GIS project of Rs 8 crore", projects=self.P)["status"], "Met")
        self.assertEqual(experience.match("one mobile GIS project of Rs 2 crore", projects=self.P)["status"], "Met")

    def test_undated_project_not_met_for_recency(self):
        import experience
        self.assertNotEqual(experience.match("one GIS project of Rs 8 crore in the last 5 years", projects=self.P)["status"], "Met")


class ExperienceAlternativesTests(unittest.TestCase):
    def test_or_accepts_either(self):
        import experience
        P = [{"name": "GIS city", "client": "Ahmedabad Municipal Corporation", "value_cr": 10, "status": "Completed", "tags": ["GIS"]}]
        self.assertEqual(experience.match("one project of GIS or ERP of Rs 5 crore", projects=P)["status"], "Met")
        self.assertEqual(experience.match("one project of ERP / GIS of Rs 5 crore", projects=P)["status"], "Met")
        self.assertNotEqual(experience.match("one mobile GIS project of Rs 5 crore for Govt / ULB", projects=P)["status"], "Met")


class ScreeningTests(unittest.TestCase):
    def tier(self, title, cost_cr=2.0, **kw):
        import screening
        return screening.screen({"brief": title, "estimated_cost_cr": cost_cr, **kw})["tier"]

    def test_rules(self):
        self.assertEqual(self.tier("Construction of road from ring road to village as per master plan"), "Exclude")
        self.assertEqual(self.tier("Annual maintenance contract for GIS portal"), "Exclude")
        self.assertEqual(self.tier("Supply of GIS software licences"), "Exclude")
        self.assertEqual(self.tier("Development of web GIS portal for municipal corporation", cost_cr=0.1), "Exclude")
        self.assertEqual(self.tier("Drone survey and GIS mapping of village abadi", cost_cr=2), "JV")
        self.assertEqual(self.tier("Design, development and implementation of web GIS portal for municipal corporation", cost_cr=2), "Solo")
        self.assertEqual(self.tier("Procurement of 132kV mobile GIS substation"), "Exclude")

    def test_value_from_emd(self):
        import screening
        v, basis = screening.tender_value_cr({"emd": 200000.0})
        self.assertEqual((v, basis), (1.0, "from EMD ÷ 2 %"))


class MoneyFlowTests(unittest.TestCase):
    def test_stage_entries_and_totals(self):
        os.environ.pop("TEAM_PASSWORD", None)
        from fastapi.testclient import TestClient
        import main
        c = TestClient(main.app)
        db = main.load_db()
        tid = "TEST-MONEY"
        db["tenders"][tid] = {"t247_id": tid, "brief": "GIS portal", "deadline": "31-12-2099", "emd": 100000.0, "doc_fee": "5900",
                              "msme_exemption": "-", "status": "Identified"}
        main.save_db(db)
        try:
            c.post(f"/api/v2/tender/{tid}", json={"status": "Submitted"})
            t = main.load_db()["tenders"][tid]
            self.assertEqual(sorted(e["type"] for e in t["money"]), ["EMD", "Tender fee"])
            self.assertGreaterEqual(c.get("/api/v2/money").json()["totals"]["blocked"], 100000)
            c.post(f"/api/v2/tender/{tid}", json={"status": "Lost"})
            emd = next(e for e in main.load_db()["tenders"][tid]["money"] if e["type"] == "EMD")
            self.assertEqual(emd["status"], "Refund due")
            r = c.post(f"/api/v2/tender/{tid}/money", json={"id": emd["id"], "status": "Refunded", "refund_on": "10-12-2026"})
            self.assertEqual(r.json()["entry"]["status"], "Refunded")
            self.assertEqual(c.get("/api/v2/money.xlsx").status_code, 200)
        finally:
            db = main.load_db()
            db["tenders"].pop(tid, None)
            main.save_db(db)


class ScreeningReviewFixTests(unittest.TestCase):
    def test_locks_unknown_value_and_combined_scope(self):
        import screening
        t = {"brief": "Development of web GIS portal", "estimated_cost_cr": 2, "manual_verdict": "NO-BID", "verdict": "NO-BID"}
        screening.apply(t)
        self.assertEqual(t["verdict"], "NO-BID")
        self.assertEqual(screening.screen({"brief": "Development of web GIS portal"})["tier"], "Review")
        P = [{"name": "GIS city", "client": "Ahmedabad Municipal Corporation", "value_cr": 10, "status": "Completed", "tags": ["GIS"]}]
        import experience
        orig = experience.company.projects
        experience.company.projects = lambda: P
        try:
            self.assertEqual(screening.screen({"brief": "GIS based mobile app for asset survey", "estimated_cost_cr": 2})["tier"], "JV")
        finally:
            experience.company.projects = orig


class RealImportTests(unittest.TestCase):
    def test_header_prebid_merge(self):
        """Tender247-style sheet with a title row: header found, pre-bid read, second import updates instead of adding."""
        import io, time
        import openpyxl
        os.environ.pop("TEAM_PASSWORD", None)
        from fastapi.testclient import TestClient
        import main
        wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Non-GeM Tenders"
        ws.append(["Tender247 export"])
        ws.append(["SR. NO.", "T247 ID", "REFERENCE NO", "TENDER BRIEF", "ESTIMATED COST", "Deadline", "Pre bid Meeting Date",
                   "LOCATION", "Organization", "Document fees", "EMD", "MSME Exemption"])
        ws.append([1, "RIT-1", "R/1", "Design, development and implementation of web GIS portal", 20000000, "31-12-2099", "15-12-2099",
                   "Ahmedabad, Gujarat, India", "AMC", "5900", 400000, "Yes"])
        b = io.BytesIO(); wb.save(b)
        c = TestClient(main.app)
        try:
            for n in (1, 2):
                j = c.post("/api/v2/import", files={"file": ("t.xlsx", b.getvalue())}).json()
                for _ in range(40):
                    s = c.get("/analyse-status/" + j["job_id"]).json()
                    if s.get("status") in ("done", "error"):
                        break
                    time.sleep(0.2)
                self.assertEqual(s.get("status"), "done", str(s)[:500])
                self.assertEqual((s["result"]["added"], s["result"]["updated"]), (1, 0) if n == 1 else (0, 1))
            t = main.load_db()["tenders"]["RIT-1"]
            self.assertEqual(t["prebid_meeting"], "15-12-2099")
            self.assertEqual(t["screen"]["tier"], "Solo")
        finally:
            db = main.load_db(); db["tenders"].pop("RIT-1", None); main.save_db(db)
