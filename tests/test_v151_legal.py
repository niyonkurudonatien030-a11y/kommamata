"""Version 1.5.1: business and legal details for the Privacy Policy page, staff chat reads recorded,
Privacy Policy 1.1 and the 'How to report a problem' section."""
from pathlib import Path

from backend.database import connect
from tests.helpers import BaseCase

ROOT = Path(__file__).resolve().parent.parent


class SiteInfoTests(BaseCase):
    def test_public_details_start_empty(self):
        info = self.user("buyer").get("/api/public/site-info").get_json()
        self.assertIn("dpo_email", info)
        self.assertTrue(all(v == "" for v in info.values()))

    def test_owner_saves_details_and_page_api_shows_them(self):
        owner = self.make_admin("owner")
        r = owner.post("/api/staff/site-info", {"operator_name": "  AmataShield   Ltd ", "dpo_email": "dpo@example.rw",
                                                "hosting_region": "Frankfurt, Germany (EU)"})
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(sorted(r.get_json()["changed"]), ["dpo_email", "hosting_region", "operator_name"])
        info = self.user("farmer").get("/api/public/site-info").get_json()
        self.assertEqual(info["operator_name"], "AmataShield Ltd")          # spaces tidied
        self.assertEqual(info["dpo_email"], "dpo@example.rw")
        # saving the same again changes nothing; an empty value clears the field
        self.assertEqual(owner.post("/api/staff/site-info", {"dpo_email": "dpo@example.rw"}).get_json()["changed"], [])
        owner.post("/api/staff/site-info", {"dpo_email": ""})
        self.assertEqual(self.user("buyer").get("/api/public/site-info").get_json()["dpo_email"], "")
        con = connect(str(self.tmp / "t.db"))
        n = con.execute("SELECT COUNT(*) FROM audit_log WHERE action='SITE_INFO_UPDATED'").fetchone()[0]
        con.close()
        self.assertEqual(n, 2)

    def test_only_owner_and_only_known_fields(self):
        ops = self.make_admin("operations", "ops1")
        self.assertEqual(ops.post("/api/staff/site-info", {"phone": "0788"}).status_code, 403)
        self.assertEqual(ops.get("/api/staff/site-info").status_code, 403)
        self.assertEqual(self.user("buyer").post("/api/staff/site-info", {"phone": "0788"}).status_code, 403)
        owner = self.make_admin("owner")
        self.assertEqual(owner.post("/api/staff/site-info", {"api_key": "x"}).status_code, 422)
        self.assertEqual(owner.post("/api/staff/site-info", {"phone": "9" * 41}).status_code, 422)
        self.assertEqual(owner.post("/api/staff/site-info", {"phone": True}).status_code, 422)
        form = owner.get("/api/staff/site-info").get_json()["fields"]
        self.assertIn("ncsa_certificate", [f["key"] for f in form])

    def test_owner_permission_listed(self):
        owner = self.make_admin("owner")
        self.assertIn("site.manage", owner.get("/api/auth/me").get_json()["user"]["permissions"])


class StaffChatReadTests(BaseCase):
    def test_staff_opening_a_chat_is_recorded_once_per_open(self):
        farmer, buyer = self.user("farmer"), self.user("buyer")
        tx = self.agreed_deal(farmer, buyer)
        buyer.post(f"/api/transactions/{tx}/messages", {"body": "hello"})
        buyer.get(f"/api/transactions/{tx}/messages")                       # a party reading is not recorded
        admin = self.make_admin()
        admin.get(f"/api/transactions/{tx}/messages")
        admin.get(f"/api/transactions/{tx}/messages?after=1")              # automatic refresh: not recorded again
        con = connect(str(self.tmp / "t.db"))
        rows = con.execute("SELECT actor_id FROM audit_log WHERE action='DEAL_CHAT_VIEWED_BY_STAFF'").fetchall()
        con.close()
        self.assertEqual(len(rows), 1)


class LegalPageTests(BaseCase):
    def test_policy_11_and_authorities(self):
        page = (ROOT / "frontend" / "legal.html").read_text(encoding="utf-8")
        self.assertIn('id="report"', page)
        self.assertNotIn("#authorities", page)
        for text in ("Tell us immediately", "reports it to the responsible public body itself", "112",
                     "acknowledge every report within 72 hours"):
            self.assertIn(text, page)
        for number in ("9899", "9009", "9080", "complaint@dpo.gov.rw", "Call <span class=\"tel\">166"):
            self.assertNotIn(number, page)                    # users report to AmataShield, not straight to offices
        for key in ("operator_name", "dpo_email", "hosting_region", "ncsa_certificate", "complaint_officer_name"):
            self.assertTrue(f'data-site="{key}"' in page or f'data-site-show="{key}"' in page, key)
        self.assertIn("within 48 hours", page)
        self.assertIn("We answer within 30 days", page)
        # Terms, conduct, staff agreement and enforcement updated too
        for text in ("acknowledge a complaint within 72 hours", "at least 30 days before", "Law n° 011/2026",
                     "Report problems to us first, immediately", "every opening is recorded", "People decide, not machines",
                     "Complaint officer", "Keep the market neutral", "Be safe online", "Ministerial Order of 10/02/2016"):
            self.assertIn(text, page)
        self.assertEqual(self.user("buyer").get("/api/public/config").get_json()["policy_version"], "1.1")


class ReportHandlingTests(BaseCase):
    def test_scam_report_is_urgent_for_staff_and_user_is_told_what_happens(self):
        admin = self.make_admin()
        farmer, buyer = self.user("farmer"), self.user("buyer")
        target = farmer.me["id"]
        r = buyer.post("/api/reports", {"category": "scam", "user": target, "description": "He asked me to pay outside the deal."})
        self.assertEqual(r.status_code, 201, r.get_json())
        self.assertIn("reports it to the authorities", r.get_json()["message"])
        msgs = [n["message"] for n in admin.get("/api/notifications").get_json()]
        self.assertTrue(any(m.startswith("URGENT - review today") for m in msgs), msgs)
