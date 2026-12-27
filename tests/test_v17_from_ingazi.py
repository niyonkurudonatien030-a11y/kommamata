"""Version 1.7: devices and protection, phone alerts, handover code, milk alerts, comments, blocking, reliability,
second signature for bans, independent appeals, data download."""
import json
import sqlite3
from datetime import datetime, timedelta, timezone

from cryptography.hazmat.primitives.asymmetric import ec

from backend import common
from backend.services import push
from tests.helpers import Api, BaseCase


class V17(BaseCase):
    def db(self):
        con = sqlite3.connect(str(self.tmp / "t.db"))
        con.row_factory = sqlite3.Row
        return con

    def login(self, who, ua="", password="Secret123"):
        a = Api(self.app)
        a.h = {**a.h, "User-Agent": ua}
        r = a.post("/api/auth/login", {"login": who.phone, "password": password})
        self.assertEqual(r.status_code, 200, r.get_json())
        return a

    def notes(self, a):
        return [n["message"] for n in a.get("/api/notifications").get_json()["items"]] if isinstance(a.get("/api/notifications").get_json(), dict) \
            else [n["message"] for n in a.get("/api/notifications").get_json()]

    def on_the_way(self, farmer, buyer, carrier="farmer"):
        tx = self.agreed_deal(farmer, buyer)
        who = farmer if carrier == "farmer" else buyer
        self.assertEqual(who.post(f"/api/transactions/{tx}/transport/self").status_code, 200)
        ev = self.photo(who, tx)
        r = who.post(f"/api/transactions/{tx}/quality", {"stage": "PICKUP", "evidence_id": ev, "reading_sg": 1.03})
        self.assertEqual(r.get_json()["transaction_status"], "IN_TRANSIT", r.get_json())
        return tx

    # ---------- devices ----------
    def test_devices_sign_out_and_password_change(self):
        f = self.user("farmer")
        phone = self.login(f, "Mozilla/5.0 (Linux; Android 14) Chrome/120")
        self.assertTrue(any("New login" in m and "Chrome on Android" in m for m in self.notes(f)))
        devs = f.get("/api/users/me/devices").get_json()["devices"]
        self.assertEqual(len(devs), 2)
        other = next(d for d in devs if not d["this_one"])
        stranger = self.user("buyer")
        self.assertEqual(stranger.post("/api/users/me/devices/sign-out", {"id": other["id"]}).status_code, 404)
        self.assertEqual(f.post("/api/users/me/devices/sign-out", {"id": other["id"]}).status_code, 200)
        self.assertEqual(phone.get("/api/auth/me").status_code, 401)
        phone = self.login(f)
        self.assertEqual(f.post("/api/users/me/password", {"current_password": "Secret123", "new_password": "Another123"}).status_code, 200)
        self.assertEqual(phone.get("/api/auth/me").status_code, 401)
        self.assertEqual(f.get("/api/auth/me").status_code, 200)

    def test_a_copied_cookie_dies_at_logout(self):
        f = self.user("farmer")
        cookie = f.c.get_cookie("session").value
        thief = Api(self.app)
        thief.c.set_cookie("session", cookie)
        self.assertEqual(thief.get("/api/auth/me").status_code, 200)
        f.post("/api/auth/logout")
        thief.c.set_cookie("session", cookie)
        self.assertEqual(thief.get("/api/auth/me").status_code, 401)

    def test_logins_made_before_the_update_keep_working_until_signed_out(self):
        f = self.user("farmer")
        old = Api(self.app)
        uid = self.db().execute("SELECT id FROM users WHERE public_id=?", (f.me["id"],)).fetchone()[0]
        with old.c.session_transaction() as s:
            s["uid"] = uid
        self.assertEqual(old.get("/api/auth/me").status_code, 200)
        f.post("/api/users/me/devices/sign-out")
        self.assertEqual(old.get("/api/auth/me").status_code, 401)
        self.assertEqual(f.get("/api/auth/me").status_code, 200)

    def test_protect_account(self):
        f = self.user("farmer")
        t0 = datetime(2027, 1, 10, 8, tzinfo=timezone.utc)
        self.db_exec("UPDATE payment_methods SET created_at='2027-01-01T00:00:00Z'")
        common.set_clock(lambda: t0)
        thief = self.login(f)
        self.assertEqual(thief.post("/api/users/me/payment-methods", {"method_type": "momo_phone", "label": "New", "account_value": "0799999999"}).status_code, 201)
        self.assertTrue(any("payment method was added" in m for m in self.notes(f)))
        self.sell_listing(thief)
        common.set_clock(lambda: t0 + timedelta(hours=2))
        self.assertEqual(f.post("/api/users/me/protect", {"password": "bad", "new_password": "Brand1new", "hours": 24}).status_code, 403)
        r = f.post("/api/users/me/protect", {"password": "Secret123", "new_password": "Brand1new", "hours": 24}).get_json()
        self.assertEqual((r["signed_out"], r["payment_methods_removed"], r["listings_cancelled"]), (1, 1, 1))
        self.assertEqual(thief.get("/api/auth/me").status_code, 401)
        self.assertEqual(len(f.get("/api/users/me/payment-methods").get_json()), 1)      # the person's own method stays
        for call in (lambda: f.post("/api/users/me/payment-methods", {"method_type": "bank", "label": "x", "account_value": "1"}),
                     lambda: f.post("/api/users/me/phone/request", {"new_phone": "0788999999", "password": "Brand1new"}),
                     lambda: f.patch("/api/users/me", {"email": "thief@example.com"}),
                     lambda: f.post("/api/users/me/delete", {"password": "Brand1new", "confirm": "DELETE"})):
            self.assertEqual(call().get_json()["code"], "PROTECTED")
        self.assertEqual(f.patch("/api/users/me", {"sector": "Mukamira"}).status_code, 200)
        common.set_clock(lambda: t0 + timedelta(hours=27))
        self.assertEqual(f.post("/api/users/me/payment-methods", {"method_type": "bank", "label": "x", "account_value": "1"}).status_code, 201)

    def db_exec(self, sql, args=()):
        con = self.db()
        con.execute(sql, args)
        con.commit()
        con.close()

    # ---------- phone alerts ----------
    def subscribe(self, a, name):
        key = ec.generate_private_key(ec.SECP256R1())
        auth = push.b64(b"0123456789abcdef")
        ep = f"https://fcm.googleapis.com/fcm/send/{name}"
        r = a.post("/api/push/on", {"endpoint": ep, "p256dh": push.b64(push.raw_public(key)), "auth": auth})
        self.assertEqual(r.status_code, 200, r.get_json())
        return key, auth, ep

    def test_booking_reaches_a_closed_phone_and_only_the_phone_can_read_it(self):
        sent = []
        self.app.config["PUSH_SEND"] = sent.extend
        f, b = self.user("farmer"), self.user("buyer")
        key, auth, ep = self.subscribe(f, "one")
        lst = self.sell_listing(f)
        b.post(f"/api/listings/{lst['id']}/book", {"litres": 10})
        self.assertEqual(len(sent), 1)
        sub, body, ttl = sent[0]
        self.assertEqual((sub["endpoint"], ttl), (ep, 180))                       # useless after the 3 minutes: it expires
        self.assertIn("New booking", json.loads(body)["body"])
        sealed = push.encrypt(body, sub["p256dh"], sub["auth"])
        self.assertNotIn(b"booking", sealed)
        self.assertEqual(push.decrypt(sealed, key, auth), body)
        sent.clear()
        b.post(f"/api/listings/{lst['id']}/book", {"litres": 9999})               # refused: nothing is sent
        self.assertEqual(sent, [])
        f.post("/api/auth/logout")                                                # logging out stops the alerts
        b.post(f"/api/listings/{lst['id']}/book", {"litres": 5})
        self.assertEqual(sent, [])

    def test_push_refuses_other_addresses_and_broken_keys(self):
        f = self.user("farmer")
        k = push.b64(push.raw_public(ec.generate_private_key(ec.SECP256R1())))
        for ep in ("http://fcm.googleapis.com/x", "https://localhost/x", "https://169.254.169.254/x", "https://fcm.googleapis.com.evil.com/x"):
            self.assertEqual(f.post("/api/push/on", {"endpoint": ep, "p256dh": k, "auth": "MDEyMzQ1Njc4OWFiY2RlZg"}).status_code, 422, ep)
        self.assertEqual(f.post("/api/push/on", {"endpoint": "https://fcm.googleapis.com/x", "p256dh": "abc", "auth": "abc"}).status_code, 422)
        a, b = f.post("/api/push/key").get_json()["key"], self.user("buyer").post("/api/push/key").get_json()["key"]
        self.assertEqual(a, b)

    # ---------- handover code ----------
    def test_handover_code(self):
        f, b = self.user("farmer"), self.user("buyer")
        tx = self.on_the_way(f, b)
        code = self.tx(b, tx)["handover"]["code"]
        self.assertRegex(code, r"^\d{4}$")
        self.assertIsNone(self.tx(f, tx)["handover"]["code"])
        self.assertIsNone(self.tx(self.make_admin(), tx)["handover"]["code"])
        self.assertNotIn(code, " ".join(self.notes(b)))
        self.assertEqual(f.post(f"/api/transactions/{tx}/arrived").status_code, 422)
        wrong = f"{(int(code) + 1) % 10000:04d}"
        self.assertEqual(f.post(f"/api/transactions/{tx}/arrived", {"code": wrong}).status_code, 422)
        r = f.post(f"/api/transactions/{tx}/arrived", {"code": code})
        self.assertEqual((r.status_code, r.get_json()["status"]), (200, "DELIVERED"))
        self.assertTrue(r.get_json()["handover"]["confirmed_at"])
        self.assertIsNone(self.tx(b, tx)["handover"]["code"])
        self.assertIn("HANDOVER_BY_CODE", [e["action"] for e in self.tx(b, tx)["timeline"]])
        self.assertEqual(b.get(f"/api/users/{f.me['id']}/profile").get_json()["reliability"],
                         {"requests": 1, "answered": 1, "delivered": 1, "delivered_by_code": 1})

    def test_handover_code_cannot_be_guessed(self):
        f, b = self.user("farmer"), self.user("buyer")
        tx = self.on_the_way(f, b)
        code = self.tx(b, tx)["handover"]["code"]
        got = [f.post(f"/api/transactions/{tx}/arrived", {"code": f"{(int(code) + i) % 10000:04d}"}).status_code for i in range(1, 7)]
        self.assertEqual(got, [422] * 5 + [429])

    def test_handover_without_code_tells_the_buyer_and_buyer_as_carrier_needs_none(self):
        f, b = self.user("farmer"), self.user("buyer")
        tx = self.on_the_way(f, b)
        self.assertEqual(f.post(f"/api/transactions/{tx}/arrived", {"no_code_reason": "Phone battery is empty"}).status_code, 200)
        self.assertTrue(any("WITHOUT your code" in m and "battery" in m for m in self.notes(b)))
        tx = self.on_the_way(f, b, carrier="buyer")
        self.assertFalse(self.tx(b, tx)["handover"]["needed"])
        self.assertEqual(b.post(f"/api/transactions/{tx}/arrived").status_code, 200)

    # ---------- milk alerts, saved, for you ----------
    def test_milk_alerts(self):
        f, b, c = self.user("farmer"), self.user("buyer"), self.user("buyer")
        b.post("/api/milk-alerts", {"listing_type": "SELL", "district": "Nyabihu", "price_limit": 360, "min_litres": 50})
        c.post("/api/milk-alerts", {"listing_type": "SELL", "price_limit": 300})
        self.assertEqual(f.post("/api/milk-alerts", {"listing_type": "SELL"}).status_code, 403)
        self.sell_listing(f)
        self.assertEqual(sum("Milk alert" in m for m in self.notes(b)), 1)
        self.assertEqual(sum("Milk alert" in m for m in self.notes(c)), 0)
        b.post(f"/api/users/{f.me['id']}/follow")
        self.sell_listing(f)                                                       # follower + alert: one message, not two
        self.assertEqual(len([m for m in self.notes(b) if "Milk alert" in m or "posted milk" in m]), 2)
        for _ in range(4):
            self.assertEqual(b.post("/api/milk-alerts", {"listing_type": "SELL"}).status_code, 201)
        self.assertEqual(b.post("/api/milk-alerts", {"listing_type": "SELL"}).status_code, 409)
        aid = b.get("/api/milk-alerts").get_json()[0]["id"]
        self.assertEqual(c.delete(f"/api/milk-alerts/{aid}").status_code, 404)
        self.assertEqual(b.delete(f"/api/milk-alerts/{aid}").status_code, 200)

    def test_saved_and_for_you(self):
        f, far, b = self.user("farmer"), self.user("farmer", district="Rusizi"), self.user("buyer")
        near, other = self.sell_listing(f), self.sell_listing(far, district="Rusizi")
        got = b.get("/api/listings/for-you").get_json()
        self.assertEqual([(x["id"], x["why"]) for x in got], [(near["id"], ["in your district"])])
        self.assertEqual(f.get("/api/listings/for-you").get_json(), [])
        self.assertTrue(b.post(f"/api/listings/{other['id']}/save").get_json()["saved"])
        self.assertEqual([x["id"] for x in b.get("/api/listings?saved=1").get_json()], [other["id"]])
        self.assertFalse(b.post(f"/api/listings/{other['id']}/save").get_json()["saved"])

    # ---------- comments ----------
    def test_comments(self):
        f, b, x = self.user("farmer", "Anne Uwase"), self.user("buyer", "Ben Mugabo"), self.user("buyer")
        pid = f.c.post("/api/posts", data={"kind": "feeling", "body": "Good morning"}, headers=f.h).get_json()["id"]
        cid = b.post(f"/api/posts/{pid}/comments", {"body": "Mwaramutse"}).get_json()["id"]
        self.assertTrue(any("commented on your post" in m for m in self.notes(f)))
        f.post(f"/api/posts/{pid}/comments", {"body": "Murakoze", "answer_to": cid})
        self.assertTrue(any("answered your comment" in m for m in self.notes(b)))
        tree = x.get(f"/api/posts/{pid}/comments").get_json()
        self.assertEqual((tree[0]["body"], tree[0]["answers"][0]["body"]), ("Mwaramutse", "Murakoze"))
        v = Api(self.app)
        self.assertEqual(v.get(f"/api/posts/{pid}/comments").status_code, 401)
        self.assertEqual(v.get(f"/api/posts/{pid}").get_json()["comments"], 2)
        self.assertEqual(x.delete(f"/api/comments/{cid}").status_code, 403)
        self.assertEqual(x.post(f"/api/comments/{cid}/report", {"category": "harassment", "description": "rude"}).status_code, 201)
        self.assertEqual(self.make_admin("legal_adviser").post(f"/api/comments/{cid}/hide", {"reason": "x"}).status_code, 403)
        self.assertEqual(f.delete(f"/api/comments/{cid}").status_code, 200)       # the author of the post may remove it
        self.assertEqual(x.get(f"/api/posts/{pid}/comments").get_json(), [])

    # ---------- blocking ----------
    def test_block_works_both_ways_and_keeps_deals(self):
        f, b = self.user("farmer"), self.user("buyer")
        tx = self.agreed_deal(f, b)
        lst = self.sell_listing(f)
        pid = f.c.post("/api/posts", data={"kind": "feeling", "body": "Hello"}, headers=f.h).get_json()["id"]
        b.post(f"/api/users/{f.me['id']}/follow")
        self.assertEqual(f.post(f"/api/users/{b.me['id']}/block").status_code, 200)
        self.assertEqual(b.get("/api/listings").get_json(), [])
        for r in (b.get(f"/api/listings/{lst['id']}"), b.post(f"/api/listings/{lst['id']}/book", {"litres": 5}), b.get(f"/api/users/{f.me['id']}/profile"),
                  b.post(f"/api/users/{f.me['id']}/follow"), b.get(f"/api/posts/{pid}"), b.post(f"/api/posts/{pid}/comments", {"body": "x"})):
            self.assertEqual(r.status_code, 404)
        self.assertEqual(b.get("/api/posts").get_json()["posts"], [])
        self.assertEqual(b.get(f"/api/transactions/{tx}").status_code, 200)
        self.assertEqual(b.post(f"/api/transactions/{tx}/messages", {"body": "On my way"}).status_code, 201)
        self.assertTrue(f.get(f"/api/users/{b.me['id']}/profile").get_json()["i_block"])
        self.assertEqual(len(f.get("/api/users/me/blocked").get_json()), 1)
        self.assertEqual(b.get("/api/users/me/blocked").get_json(), [])            # they are not told
        f.delete(f"/api/users/{b.me['id']}/block")
        self.assertEqual(b.get(f"/api/listings/{lst['id']}").status_code, 200)

    # ---------- fair decisions ----------
    def test_ban_needs_two_and_appeal_needs_another_person(self):
        owner, rev = self.make_admin(), self.make_admin("dispute_reviewer")
        f = self.user("farmer")
        r = owner.post(f"/api/staff/users/{f.me['id']}/moderate", {"action": "BAN", "category": "conduct", "note": "Fraud"}).get_json()
        self.assertTrue(r["waits_second_signature"])
        self.assertEqual(self.login_code(f), "ACCOUNT_SUSPENDED")
        bid = owner.get("/api/staff/bans").get_json()[0]["id"]
        self.assertEqual(owner.post(f"/api/staff/bans/{bid}/sign", {"sign": True, "note": "me again"}).status_code, 403)
        self.assertEqual(self.make_admin("operations").get("/api/staff/bans").status_code, 403)
        self.assertEqual(rev.post(f"/api/staff/bans/{bid}/sign", {"sign": True, "note": "Agreed"}).status_code, 200)
        self.assertEqual(self.login_code(f), "ACCOUNT_BANNED")
        Api(self.app).post("/api/appeals", {"phone": f.phone, "password": "Secret123", "message": "I did not do this, please look again."})
        ap = rev.get("/api/staff/appeals").get_json()[0]["id"]
        third = self.make_admin("dispute_reviewer", "third")
        for who in (owner, rev):
            self.assertEqual(who.post(f"/api/staff/appeals/{ap}/decide", {"accept": True, "note": "x"}).get_json()["code"], "NOT_INDEPENDENT")
        self.assertEqual(third.post(f"/api/staff/appeals/{ap}/decide", {"accept": True, "note": "Not proved"}).status_code, 200)
        self.assertIsNone(self.login_code(f))

    def test_refused_ban_becomes_a_suspension_that_ends(self):
        owner, rev = self.make_admin(), self.make_admin("dispute_reviewer")
        f = self.user("farmer")
        rev.post(f"/api/staff/users/{f.me['id']}/moderate", {"action": "BAN", "category": "conduct", "note": "Fraud"})
        bid = owner.get("/api/staff/bans").get_json()[0]["id"]
        owner.post(f"/api/staff/bans/{bid}/sign", {"sign": False, "note": "Too strong"})
        self.assertEqual(self.login_code(f), "ACCOUNT_SUSPENDED")
        common.set_clock(lambda: datetime.now(timezone.utc) + timedelta(days=8))
        self.assertIsNone(self.login_code(f))

    def login_code(self, who):
        return Api(self.app).post("/api/auth/login", {"login": who.phone, "password": "Secret123"}).get_json().get("code")

    # ---------- data ----------
    def test_download_my_data_has_nothing_about_others(self):
        f, b = self.user("farmer", "Anne Uwase"), self.user("buyer", "Ben Mugabo")
        self.agreed_deal(f, b)
        r = f.get("/api/users/me/export.json")
        text = r.get_data(as_text=True)
        self.assertIn("attachment", r.headers["Content-Disposition"])
        self.assertEqual(json.loads(text)["deals"][0]["my_role"], "seller")
        self.assertNotIn("Mugabo", text)
        self.assertNotIn(b.phone[1:], text)
        self.assertNotIn("password", text)
