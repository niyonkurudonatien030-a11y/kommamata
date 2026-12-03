"""Version 1.4: one person (or company) one account, banned people cannot come back with the same ID,
phone number change that keeps the account, and 'Contact the team' for people who cannot log in."""
from .helpers import Api, BaseCase, jpeg


class OneAccountTests(BaseCase):
    def reg(self, phone, number, role="farmer", **kw):
        return Api(self.app).register({"full_name": "Person " + phone[-3:], "phone": phone, "password": "Secret123",
                                       "role": role, "consent": True, "doc_number": number, **kw})

    def test_same_id_number_cannot_open_a_second_account(self):
        self.assertEqual(self.reg("0788300001", "1199780011112222").status_code, 201)
        for written in ("1199780011112222", "1199 7800 1111 2222", "1199-7800-1111-2222"):
            r = self.reg("0788300002", written)
            self.assertEqual((r.status_code, r.get_json()["code"]), (409, "ID_IN_USE"), written)
        self.assertEqual(self.reg("0788300003", "1199780099998888").status_code, 201)

    def test_banned_person_cannot_return_with_same_id_but_can_appeal(self):
        r = self.reg("0788300011", "1199780033334444")
        uid = r.get_json()["user"]["id"]
        owner = self.make_admin("owner")
        self.assertEqual(owner.post(f"/api/staff/users/{uid}/moderate", {"action": "BAN", "category": "conduct", "note": "Fake listings"}).status_code, 200)
        r = self.reg("0788300012", "1199780033334444")                       # new SIM, same ID card
        self.assertEqual((r.status_code, r.get_json()["code"]), (409, "ID_BLOCKED"))
        self.assertIn("appeal", r.get_json()["error"])
        r = Api(self.app).post("/api/appeals", {"phone": "0788300011", "password": "Secret123", "message": "I was innocent, please review."})
        self.assertEqual(r.status_code, 201, r.get_json())

    def test_deleted_account_frees_the_id(self):
        r = self.reg("0788300021", "1199780055556666")
        uid = r.get_json()["user"]["id"]
        from backend.database import connect
        con = connect(str(self.tmp / "t.db"))
        con.execute("UPDATE users SET account_status='closed' WHERE public_id=?", (uid,))
        con.close()
        self.assertEqual(self.reg("0788300022", "1199780055556666").status_code, 201)

    def test_company_registration_number_and_later_uploads_are_checked_too(self):
        self.assertEqual(self.reg("0788300031", "RDB-102030", role="buyer", account_kind="company").status_code, 201)
        r = self.reg("0788300032", "rdb102030", role="buyer", account_kind="company")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(self.reg("0788300033", "", role="coop_admin", cooperative_name="Coop X").status_code, 422)   # number needed
        farmer = self.user("farmer")
        r = farmer.upload("/api/users/me/documents", None, data=jpeg("passport"), doc_type="passport", doc_number="1199780011112222")
        self.assertEqual(r.status_code, 201)                                  # free number
        other = self.user("farmer")
        r = other.upload("/api/users/me/documents", None, data=jpeg("passport2"), doc_type="passport", doc_number="1199780011112222")
        self.assertEqual(r.status_code, 409)

    def test_same_document_file_cannot_be_reused(self):
        a = self.user("farmer")
        a.upload("/api/users/me/documents", None, data=jpeg("same-photo"), doc_type="other_id")
        b = self.user("farmer")
        r = b.upload("/api/users/me/documents", None, data=jpeg("same-photo"), doc_type="other_id")
        self.assertEqual((r.status_code, r.get_json()["code"]), (409, "ID_IN_USE"))


class PhoneChangeTests(BaseCase):
    def test_change_phone_keeps_account_and_history(self):
        farmer, buyer = self.user("farmer"), self.user("buyer")
        tx = self.agreed_deal(farmer, buyer)
        old_id = farmer.me["id"]
        self.assertEqual(farmer.post("/api/users/me/phone/request", {"new_phone": "0788999111", "password": "wrong123"}).status_code, 403)
        self.assertEqual(farmer.post("/api/users/me/phone/request", {"new_phone": buyer.phone, "password": "Secret123"}).status_code, 409)
        r = farmer.post("/api/users/me/phone/request", {"new_phone": "0788999111", "password": "Secret123"})
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(farmer.post("/api/users/me/phone/confirm", {"code": "123456"}).status_code, 409)   # no code sent yet
        ops = self.make_admin("operations", "ops1")
        req = ops.get("/api/staff/phone-changes").get_json()[0]
        self.assertEqual(req["new_phone"], "+250788999111")
        code = ops.post(f"/api/staff/phone-changes/{req['id']}/code").get_json()
        self.assertIn("wa.me/250788999111", code["whatsapp_url"])
        r = farmer.post("/api/users/me/phone/confirm", {"code": code["code"]})
        self.assertEqual(r.status_code, 200, r.get_json())
        # same account: same id, deals still there; login works with the new number only
        new = Api(self.app)
        r = new.post("/api/auth/login", {"login": "0788999111", "password": "Secret123"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["user"]["id"], old_id)
        self.assertEqual(new.get(f"/api/transactions/{tx}").status_code, 200)
        self.assertEqual(Api(self.app).post("/api/auth/login", {"login": farmer.phone, "password": "Secret123"}).status_code, 401)
        self.assertEqual(ops.get("/api/staff/phone-changes").get_json(), [])
        self.assertEqual(self.user("buyer").get("/api/staff/phone-changes").status_code, 403)


class ContactFormTests(BaseCase):
    def test_banned_person_can_contact_team_without_login(self):
        farmer = self.user("farmer")
        owner = self.make_admin("owner")
        owner.post(f"/api/staff/users/{farmer.me['id']}/moderate", {"action": "BAN", "category": "conduct", "note": "x"})
        api = Api(self.app)
        r = api.post("/api/public/contact", {"kind": "claim", "full_name": "Alice", "phone": farmer.phone,
                                             "message": "Someone else used my phone to post fake milk."})
        self.assertEqual(r.status_code, 201, r.get_json())
        item = owner.get("/api/staff/feedback").get_json()["items"][0]
        self.assertEqual((item["kind"], item["contact_name"], item["account_status"]), ("claim", "Alice", "banned"))
        self.assertEqual(api.post("/api/public/contact", {"kind": "claim", "full_name": "A", "phone": "0788000000", "message": "short"}).status_code, 422)
        self.assertEqual(api.post("/api/public/contact", {"kind": "claim", "full_name": "Bot", "phone": "0788000000",
                                                          "message": "buy cheap things now", "website": "spam"}).status_code, 201)
        self.assertEqual(len(owner.get("/api/staff/feedback").get_json()["items"]), 1)      # robot message dropped
        api.post("/api/public/contact", {"kind": "other", "full_name": "Alice", "phone": "0788000001", "message": "Second message here."})
        api.post("/api/public/contact", {"kind": "other", "full_name": "Alice", "phone": "0788000001", "message": "Third message here."})
        r = api.post("/api/public/contact", {"kind": "other", "full_name": "Alice", "phone": "0788000001", "message": "Fourth message here."})
        self.assertEqual(r.status_code, 429)
