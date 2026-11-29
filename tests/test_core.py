"""Unit + end-to-end tests. Run: python -m unittest discover -s tests -v
The AI is stubbed — no API key or network needed. Uses a temporary data folder, never the real DB."""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class CheckerTests(unittest.TestCase):
    def setUp(self):
        from nascent_checker import NascentChecker
        self.c = NascentChecker()

    def st(self, text):
        return self.c.check_criteria(text)["status"]

    def test_turnover_with_word_company_is_not_met(self):
        self.assertEqual(self.st("The bidder company should have average annual turnover of Rs. 50 Crore in last 3 financial years"), "Not Met")

    def test_cmmi_level_5_not_met_level_3_met(self):
        self.assertEqual(self.st("Bidder must have CMMI Level 5 certification"), "Not Met")
        self.assertEqual(self.st("Bidder must have CMMI Level 3 certification"), "Met")

    def test_registered_is_not_gis(self):
        r = self.c.check_criteria("The bidder must be a company registered under the Companies Act 2013")
        self.assertNotIn("GIS project", r["remark"])

    def test_emd_exempt_in_rfp_is_met(self):
        self.assertEqual(self.st("EMD of Rs 5 lakh, MSEs are exempted from EMD"), "Met")

    def test_amount_parser_ignores_words(self):
        self.assertIsNone(self.c._extract_amount_cr("experience of 10 large projects meeting 3 criteria"))


class DataTests(unittest.TestCase):
    def test_profile_has_verified_values(self):
        import company
        self.assertNotIn("A-805", company.address())
        self.assertIn("380051", company.address())
        self.assertEqual(company.banker(), "Bank of India")
        self.assertGreaterEqual(company.years_in_operation(), 20)
        self.assertEqual(company.avg_turnover(3), 17.18)

    def test_no_hardcoded_old_address_in_code(self):
        for p in list(ROOT.glob("*.py")) + list((ROOT / "skills").glob("*.py")) + [ROOT / "index.html"]:
            if p.name in ("nascent_scanner.py", "test_core.py"):
                continue
            txt = p.read_text(encoding="utf-8")
            self.assertNotIn("A-805, Shapath", txt, p.name)
            self.assertNotIn("40200400", txt, p.name)

    def test_no_tender247_connection_left(self):
        txt = (ROOT / "main.py").read_text(encoding="utf-8") + (ROOT / "index.html").read_text(encoding="utf-8")
        for needle in ("t247_api.tender247.com", "/t247/connect", "fetch-t247-excel", "documents.tender247.com"):
            self.assertNotIn(needle, txt)


class AITests(unittest.TestCase):
    def test_verdict_normalise(self):
        from ai_analyzer import normalize_verdict
        self.assertEqual(normalize_verdict("BID RECOMMENDED"), "BID")
        self.assertEqual(normalize_verdict({"verdict": "NO-BID RECOMMENDED"}), "NO-BID")
        self.assertEqual(normalize_verdict("CONDITIONAL BID"), "CONDITIONAL")

    def test_signature_matches_main(self):
        import inspect
        from ai_analyzer import analyze_with_gemini
        self.assertEqual(len(inspect.signature(analyze_with_gemini).parameters), 4)

    def test_rule_fallback_keeps_pq_rows(self):
        from rule_analyzer import analyze_with_rules
        txt = "Pre-Qualification Criteria\n\nThe bidder shall have average annual turnover of Rs. 10 Crore in last three financial years.\n\nThe bidder shall have CMMI Level 3 certification valid on date.\n\n"
        r = analyze_with_rules(txt)
        self.assertTrue(any("turnover of Rs. 10 Crore" in p["criteria"] for p in r["pq_criteria"]))
        self.assertIn("prebid_queries", r)


class StyleTests(unittest.TestCase):
    def test_split_items(self):
        from skills.docstyle import split_items
        self.assertEqual(split_items("a; b | c"), ["a", "b", "c"])
        self.assertEqual(split_items("Scope a) survey b) app"), ["Scope", "a) survey", "b) app"])

    def test_prebid_open_rule_turns_nobid_conditional(self):
        from skills.common import final_verdict
        self.assertEqual(final_verdict("NO-BID", {"prebid_query_date": "01-01-2099"}, "turnover"), "CONDITIONAL")
        self.assertEqual(final_verdict("NO-BID", {"prebid_query_date": "01-01-2099"}, "domain mismatch"), "NO-BID")
        self.assertEqual(final_verdict("NO-BID", {"prebid_query_date": "01-01-2001"}, "turnover"), "NO-BID")


class ZipLimitTests(unittest.TestCase):
    def test_zip_bomb_is_capped(self):
        import zipfile
        from skills import finalcheck as fc
        def z(items):
            b = io.BytesIO()
            with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as zz:
                for n, d in items:
                    zz.writestr(n, d)
            return b.getvalue()
        inner = z([(f"f{i}.txt", b"0" * (3 * 1024 * 1024)) for i in range(5)])
        outer = z([("../x.zip", inner), ("ok.pdf", b"%PDF")])
        res = fc.unpack([("pack.zip", outer)], _budget=[5 * 1024 * 1024, 300])
        self.assertLessEqual(sum(len(d) for _, d in res), 5 * 1024 * 1024)
        self.assertTrue(all(".." not in n for n, _ in res))
        deep = outer
        for _ in range(4):
            deep = z([("d.zip", deep)])
        self.assertTrue(all(n.endswith(".zip") or len(d) < 10 for n, d in fc.unpack([("deep.zip", deep)])))


SAMPLE_BNB = {"tender_no": "ABC/GIS/2026/01", "short_name": "GIS Survey", "org_short": "ABCMC",
              "client": {"name": "ABC Municipal Corporation"},
              "snapshot": [{"label": "Bid Submission End Date", "value": "20-12-2099", "key": True}],
              "decision": {"verdict": "BID", "verdict_line": "All PQ met", "due": "20-12-2099"},
              "pq": {"headers": ["Sl. No.", "Criteria"], "rows": [{"cells": ["1", "Turnover Rs 10 Cr"], "status": "Met", "remarks": [{"k": "ok", "t": "17.18 Cr"}]}]},
              "tq": {"headers": [], "rows": []}, "pbq": [], "tracker_remarks": "BID — all PQ met"}
SAMPLE_PBQ = {"tender": {"tender_no": "ABC/GIS/2026/01"}, "queries": [{"topic": "Turnover", "ref": "4.1", "content": "Rs 10 Cr", "clarify": ["Please confirm."]}]}
SAMPLE_FORMS = {"annexures": [{"annex": "A-1", "title": "Bidder Details", "prefill": "bidder"}]}
SAMPLE_TP = {"marks_map": [{"id": "TQ-1", "max": 10, "nascent_now": 8}], "sections": [{"title": "Approach", "body": ["We survey."]}]}
SAMPLE_FC_A = {"requirements": [{"item": "Bidder details", "status": "Present", "mandatory": True}]}
SAMPLE_FC_B = {"findings": []}


class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.work = cls.tmp / "app"
        shutil.copytree(ROOT, cls.work, ignore=shutil.ignore_patterns(".git", "data", "__pycache__", "tests"))
        (cls.work / "data").mkdir()
        (cls.work / "data" / "tenders_db.json").write_text(json.dumps({"tenders": {"1": {"t247_id": "1", "brief": "x"}}}))
        os.environ.pop("GEMINI_API_KEY", None)
        sys.path.insert(0, str(cls.work))
        for m in [m for m in list(sys.modules) if m in ("main", "company", "ai_analyzer", "nascent_checker", "extractor", "rule_analyzer", "tracker", "chatbot", "excel_processor", "prebid_generator", "pdf_merger") or m.startswith("skills")]:
            del sys.modules[m]
        os.chdir(cls.work)
        import main  # noqa
        from fastapi.testclient import TestClient
        cls.main = main
        cls.client = TestClient(main.app)

    @classmethod
    def tearDownClass(cls):
        os.chdir(ROOT)
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _pdf(self):
        from reportlab.pdfgen import canvas
        buf = io.BytesIO(); c = canvas.Canvas(buf)
        y = 800
        for ln in ["Request for Proposal for GIS based Property Tax Survey", "Tender No: ABC/GIS/2026/01",
                   "Pre-bid query date: 05-12-2099", "EMD: Rs. 5,00,000", "Pre-Qualification Criteria",
                   "1. Average annual turnover of Rs. 10 Crore in last 3 financial years", "2. CMMI Level 3 certification"] * 20:
            c.drawString(40, y, ln); y -= 14
            if y < 40:
                c.showPage(); y = 800
        c.save(); return buf.getvalue()

    def test_full_flow(self):
        cl = self.client
        r = cl.post("/process-files", files=[("files", ("rfp.pdf", self._pdf(), "application/pdf"))], data={"no_ai": "true"})
        self.assertEqual(r.status_code, 200, r.text)
        job = cl.get(f"/analyse-status/{r.json()['job_id']}").json()
        self.assertEqual(job["status"], "done", job.get("error"))
        tid = job["result"]["t247_id"]
        self.assertTrue(job["result"]["doc_b64"])
        t = cl.get(f"/tender/{tid}").json()
        self.assertIn(t["verdict"], ("BID", "CONDITIONAL", "NO-BID", "REVIEW"))
        self.assertEqual(cl.post("/process", files={"file": ("rfp.pdf", self._pdf(), "application/pdf")}).status_code, 200)

        answers = {"bnb": SAMPLE_BNB, "prebid": SAMPLE_PBQ, "forms": SAMPLE_FORMS, "proposal": SAMPLE_TP}
        for name, sample in answers.items():
            with mock.patch("skills.common.ask", return_value=json.loads(json.dumps(sample))):
                r = cl.post(f"/skills/{name}/{tid}")
                self.assertEqual(r.status_code, 200, r.text)
                st = cl.get(f"/skills/status/{r.json()['job_id']}").json()
                self.assertEqual(st["status"], "done", st.get("error"))
                f = cl.get(f"/skills/file/{r.json()['job_id']}/0")
                self.assertEqual(f.status_code, 200)
                self.assertTrue(f.content[:2] == b"PK")
        self.assertTrue(cl.get(f"/tender/{tid}").json().get("bnb_form"))

        with mock.patch("skills.common.ask", side_effect=[SAMPLE_FC_A, SAMPLE_FC_B]):
            r = cl.post(f"/skills/final-check/{tid}", files=[("files", ("pack.pdf", self._pdf(), "application/pdf"))])
            st = cl.get(f"/skills/status/{r.json()['job_id']}").json()
            self.assertEqual(st["status"], "done", st.get("error"))
        self.assertEqual(cl.get("/skills/excel/register").status_code, 200)
        self.assertEqual(cl.get("/skills/excel/bnb-tracker").status_code, 200)
        self.assertEqual(cl.get("/tender/DOES-NOT-EXIST").status_code, 404)
        for path in ("/healthz", "/health", "/dashboard", "/profile", "/diagnose", "/skills/tenders", "/compliance/alerts", "/portals/sync-status"):
            self.assertEqual(cl.get(path).status_code, 200, path)
        self.assertEqual(cl.get("/t247/connection-status").status_code, 404)


if __name__ == "__main__":
    unittest.main()
