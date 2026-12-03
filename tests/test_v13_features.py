"""Version 1.3: automatic email (outbox, retries, providers), staff-trained help assistant (EN/RW), alerts polling,
documents at registration, payment method + document before posting/booking, login with email, Google sign-in."""
import time
from unittest import mock

from backend.database import connect
from backend.services import mailer

from .helpers import Api, BaseCase


class EmailTests(BaseCase):
    def _cfg(self, **kw):
        cfg = dict(self.app.config)
        cfg.update({"TESTING": False, "MAIL_FROM": "noreply@example.com", **kw})
        return cfg

    def _queue_raw(self, to="a@example.com", body="Hello", sensitive=0):
        con = connect(str(self.tmp / "t.db"))
        con.execute("INSERT INTO email_outbox (to_addr, subject, body, sensitive, status, attempts, next_try_at, created_at) "
                    "VALUES (?, 'S', ?, ?, 'PENDING', 0, '2000-01-01T00:00:00+00:00', '2026-11-29T00:00:00+00:00')", (to, body, sensitive))
        con.close()

    def _rows(self):
        con = connect(str(self.tmp / "t.db"))
        r = [dict(x) for x in con.execute("SELECT * FROM email_outbox ORDER BY id")]
        con.close()
        return r

    def test_provider_choice(self):
        self.assertEqual(mailer.provider({"BREVO_API_KEY": "k", "SMTP_HOST": "smtp"}), "brevo")
        self.assertEqual(mailer.provider({"RESEND_API_KEY": "k"}), "resend")
        self.assertEqual(mailer.provider({"SMTP_HOST": "smtp.gmail.com"}), "smtp")
        self.assertEqual(mailer.provider({"EMAIL_PROVIDER": "smtp", "BREVO_API_KEY": "k"}), "smtp")
        self.assertIsNone(mailer.provider({}))
        self.assertFalse(mailer.ready({"BREVO_API_KEY": "k"}))            # needs MAIL_FROM too
        self.assertTrue(mailer.ready({"BREVO_API_KEY": "k", "MAIL_FROM": "x@y.z"}))

    def test_sender_sends_erases_body_and_retries_then_fails(self):
        self._queue_raw(body="Your code is 123456", sensitive=1)
        self._queue_raw(to="b@example.com", body="Deal update")
        calls = []

        def ok(cfg, to, subject, body, link):
            calls.append(to)
            if to == "b@example.com":
                raise RuntimeError("provider down")
            return "brevo"
        out = mailer.process_due(self._cfg(BREVO_API_KEY="k"), send=ok)
        self.assertEqual(out, {"sent": 1, "failed": 1})
        a, b = self._rows()
        self.assertEqual((a["status"], a["body"], a["provider"]), ("SENT", "", "brevo"))   # code erased after sending
        self.assertEqual((b["status"], b["attempts"]), ("PENDING", 1))
        self.assertIn("provider down", b["last_error"])
        con = connect(str(self.tmp / "t.db"))
        for _ in range(4):                                           # retries are due later; force them due now
            con.execute("UPDATE email_outbox SET next_try_at='2000-01-01T00:00:00+00:00' WHERE status='PENDING'")
            mailer.process_due(self._cfg(BREVO_API_KEY="k"), send=ok)
        con.close()
        b = self._rows()[1]
        self.assertEqual((b["status"], b["attempts"]), ("FAILED", 5))
        self.assertEqual(b["body"], "Deal update")                     # not sensitive: kept so staff can retry

    def test_brevo_request_shape(self):
        self._queue_raw(body="Milk booked", to="farmer@example.com")
        resp = mock.Mock(status_code=201, text="{}")
        with mock.patch("backend.services.mailer.requests.post", return_value=resp) as post:
            mailer.process_due(self._cfg(BREVO_API_KEY="secret-key", PUBLIC_URL="https://nizikamwe.onrender.com"))
        url, kw = post.call_args[0][0], post.call_args[1]
        self.assertEqual(url, "https://api.brevo.com/v3/smtp/email")
        self.assertEqual(kw["headers"]["api-key"], "secret-key")
        self.assertEqual(kw["json"]["to"], [{"email": "farmer@example.com"}])
        self.assertEqual(kw["json"]["sender"]["email"], "noreply@example.com")
        self.assertIn("Milk booked", kw["json"]["htmlContent"])

    def test_email_is_not_sent_when_request_fails(self):
        farmer = self.user("farmer")
        before = len(self.app.config.get("OUTBOX", []))
        farmer.post("/api/users/me/email/send-code", {"email": "bad-address"})   # 422: nothing committed
        self.assertEqual(len(self.app.config.get("OUTBOX", [])), before)

    def test_notifications_email_with_link_and_staff_email_page(self):
        farmer, buyer = self.user("farmer"), self.user("buyer")
        r = farmer.post("/api/users/me/email/send-code", {"email": "alice@example.com"})
        code = self.app.config["OUTBOX"][-1]["body"].split("code is ")[1][:6]
        self.assertEqual(farmer.post("/api/users/me/email/verify", {"code": code}).status_code, 200)
        self.agreed_deal(farmer, buyer)       # booking notifies the farmer
        mails = [m for m in self.app.config["OUTBOX"] if m["to"] == "alice@example.com"]
        self.assertTrue(any(m["subject"].startswith("AmataShield:") for m in mails), mails)
        owner = self.make_admin("owner")
        d = owner.get("/api/staff/email").get_json()
        self.assertTrue(d["ready"])
        self.assertGreaterEqual(d["counts"]["SENT"], 2)
        self.assertTrue(all(m["status"] == "SENT" for m in d["recent"]))
        self.assertEqual(owner.post("/api/staff/email/test", {"to": "owner@example.com"}).status_code, 200)
        self.assertEqual(self.app.config["OUTBOX"][-1]["subject"], "AmataShield test email")
        ops = self.make_admin("operations", "ops1")
        self.assertEqual(ops.get("/api/staff/email").status_code, 403)       # email settings: owner / IT only

    def test_html_email_escapes_text(self):
        h = mailer.render_html({"PUBLIC_URL": "https://x.example"}, "Hi", "<script>alert(1)</script>", "#/deals")
        self.assertNotIn("<script>", h)
        self.assertIn("https://x.example/app.html#/deals", h)


class AssistantTrainingTests(BaseCase):
    def ask(self, q, lang="en"):
        return Api(self.app).post("/api/assistant", {"message": q, "lang": lang}).get_json()

    def test_staff_train_answer_in_both_languages_and_it_is_used(self):
        q = "Is goat cheese allowed here?"
        self.assertEqual(self.ask(q)["source"], "fallback")
        ops = self.make_admin("operations", "ops1")
        unanswered = ops.get("/api/staff/kb").get_json()["unanswered"]
        self.assertEqual(unanswered[0]["question"], q)
        r = ops.post("/api/staff/kb", {"question_en": q, "answer_en": "Only cow milk during the pilot.",
                                       "question_rw": "Nshobora kugurisha amata y'ihene?", "answer_rw": "Amata y'inka gusa mu gihe cy'igerageza.",
                                       "keywords": "goat, ihene", "unanswered_id": unanswered[0]["id"]})
        self.assertEqual(r.status_code, 201, r.get_json())
        kid = r.get_json()["id"]
        a = self.ask("is GOAT cheese allowed here")
        self.assertEqual((a["source"], a["answer"]), ("trained", "Only cow milk during the pilot."))
        self.assertEqual(self.ask("Nshobora kugurisha amata y'ihene?", "rw")["answer"], "Amata y'inka gusa mu gihe cy'igerageza.")
        self.assertEqual(ops.get("/api/staff/kb").get_json()["unanswered"], [])
        # test box does not log, edit / hide / delete work and are audited
        self.assertEqual(ops.post("/api/staff/kb/test", {"message": "ihene", "lang": "rw"}).get_json()["source"], "trained")
        ops.post(f"/api/staff/kb/{kid}", {"question_en": q, "answer_en": "Cow milk only.", "keywords": "goat"})
        self.assertEqual(self.ask(q)["answer"], "Cow milk only.")
        ops.post(f"/api/staff/kb/{kid}/toggle")
        self.assertNotEqual(self.ask(q)["source"], "trained")
        self.assertEqual(ops.delete(f"/api/staff/kb/{kid}").status_code, 200)
        con = connect(str(self.tmp / "t.db"))
        acts = {r[0] for r in con.execute("SELECT action FROM audit_log")}
        con.close()
        self.assertTrue({"KB_ENTRY_ADDED", "KB_ENTRY_EDITED", "KB_ENTRY_HIDDEN", "KB_ENTRY_DELETED"} <= acts)

    def test_trained_answer_wins_over_builtin_and_only_one_language_falls_back(self):
        ops = self.make_admin("operations", "ops1")
        ops.post("/api/staff/kb", {"question_en": "How do I get paid?", "answer_en": "Trained payment answer."})
        self.assertEqual(self.ask("How do I get paid?")["answer"], "Trained payment answer.")
        self.assertEqual(self.ask("How do I get paid?", "rw")["answer"], "Trained payment answer.")   # no RW answer yet

    def test_validation_permissions_and_privacy(self):
        ops = self.make_admin("operations", "ops1")
        self.assertEqual(ops.post("/api/staff/kb", {"question_en": "Q only"}).status_code, 422)
        self.assertEqual(ops.post("/api/staff/kb", {"answer_en": "A without question"}).status_code, 422)
        legal = self.make_admin("legal_adviser", "law1")
        self.assertEqual(legal.get("/api/staff/kb").status_code, 403)
        self.assertEqual(self.user("farmer").get("/api/staff/kb").status_code, 403)
        self.ask("zzqx 0788123456 blorp bob@example.com")
        q = ops.get("/api/staff/kb").get_json()["unanswered"][0]["question"]
        self.assertNotIn("0788123456", q)
        self.assertNotIn("bob@example.com", q)


class AlertsTests(BaseCase):
    def test_poll_returns_new_notifications_after_id(self):
        farmer, buyer = self.user("farmer"), self.user("buyer")
        first = farmer.get("/api/notifications/poll").get_json()
        self.assertEqual(first["new"], [])                     # first poll only sets the starting point
        self.agreed_deal(farmer, buyer)
        d = farmer.get(f"/api/notifications/poll?after={first['latest_id']}").get_json()
        self.assertGreaterEqual(d["unread"], 1)
        self.assertTrue(d["new"] and d["new"][0]["message"])
        self.assertEqual(Api(self.app).get("/api/notifications/poll").status_code, 401)

    def test_service_worker_and_sound_are_served(self):
        c = self.app.test_client()
        sw = c.get("/sw.js")
        self.assertEqual(sw.status_code, 200)
        self.assertIn("javascript", sw.mimetype)
        self.assertEqual(sw.headers["Service-Worker-Allowed"], "/")
        wav = c.get("/assets/alert.wav")
        self.assertEqual(wav.status_code, 200)
        self.assertEqual(wav.data[:4], b"RIFF")
        sw.close(); wav.close()


class AccountRulesTests(BaseCase):
    def test_document_required_at_registration_by_account_type(self):
        api = Api(self.app)
        base = {"full_name": "Coop", "phone": "0788222333", "password": "Secret123", "role": "coop_admin", "consent": True,
                "cooperative_name": "Gishwati Coop"}
        r = api.register(base, doc=False)
        self.assertEqual((r.status_code, r.get_json()["code"]), (422, "DOC_REQUIRED"))
        self.assertEqual(api.register(base, doc_type="national_id").status_code, 422)          # cooperatives: legal documents
        r = api.register(base)                                                                 # cooperative_certificate
        self.assertEqual(r.status_code, 201, r.get_json())
        self.assertEqual(Api(self.app).register({**base, "phone": "0788222334", "role": "farmer", "full_name": "Farmer"},
                                                doc_type="company_registration").status_code, 422)   # farmers: identity documents
        owner = self.make_admin("owner")
        docs = owner.get("/api/staff/docs").get_json()
        self.assertEqual(docs[0]["doc_type"], "cooperative_certificate")

    def test_payment_method_and_document_needed_before_posting_or_booking(self):
        farmer = self.user("farmer", setup=False)
        body = {"listing_type": "SELL", "litres": 50, "price_per_litre": 350, "location_name": "Road", "district": "Nyabihu"}
        r = farmer.post("/api/listings", body)
        self.assertEqual((r.status_code, r.get_json()["code"]), (409, "SETUP_NEEDED"))
        self.assertEqual(r.get_json()["missing"], ["payment_method"])
        self.assertEqual(farmer.get("/api/auth/me").get_json()["user"]["setup_missing"], ["payment_method"])
        farmer.post("/api/users/me/payment-methods", {"method_type": "other", "label": "Cash", "account_value": "-"})
        self.assertEqual(farmer.post("/api/listings", body).status_code, 409)             # "other" does not count
        farmer.post("/api/users/me/payment-methods", {"method_type": "momo_code", "label": "MoMo Pay", "account_value": "100200"})
        r = farmer.post("/api/listings", body)
        self.assertEqual(r.status_code, 201)
        lst = r.get_json()["id"]
        buyer = self.user("buyer", setup=False)
        r = buyer.post(f"/api/listings/{lst}/book", {"litres": 10})
        self.assertEqual(r.status_code, 409)
        buyer.post("/api/users/me/payment-methods", {"method_type": "bank", "label": "Bank", "account_value": "ACC-1"})
        self.assertEqual(buyer.post(f"/api/listings/{lst}/book", {"litres": 10}).status_code, 201)

    def test_refused_document_blocks_trading_again(self):
        farmer = self.user("farmer")
        owner = self.make_admin("owner")
        doc = owner.get("/api/staff/docs").get_json()[0]
        owner.post(f"/api/staff/docs/{doc['id']}/review", {"approve": False, "note": "Blurred"})
        self.assertEqual(farmer.get("/api/auth/me").get_json()["user"]["setup_missing"], ["identity_document"])
        r = farmer.post("/api/listings", {"listing_type": "SELL", "litres": 5, "price_per_litre": 300, "location_name": "x", "district": "Nyabihu"})
        self.assertEqual(r.status_code, 409)

    def test_login_with_confirmed_email_only(self):
        farmer = self.user("farmer")
        farmer.patch("/api/users/me", {"email": "Alice@Example.com"})
        r = Api(self.app).post("/api/auth/login", {"login": "alice@example.com", "password": "Secret123"})
        self.assertEqual((r.status_code, r.get_json()["code"]), (401, "EMAIL_NOT_CONFIRMED"))
        farmer.post("/api/users/me/email/send-code", {"email": "alice@example.com"})
        code = self.app.config["OUTBOX"][-1]["body"].split("code is ")[1][:6]
        farmer.post("/api/users/me/email/verify", {"code": code})
        r = Api(self.app).post("/api/auth/login", {"login": "ALICE@example.com", "password": "Secret123"})
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(Api(self.app).post("/api/auth/login", {"login": "alice@example.com", "password": "wrong1234"}).status_code, 401)
        other = self.user("buyer")                                   # another account cannot take the same login email
        other.post("/api/users/me/email/send-code", {"email": "alice@example.com"})
        code = self.app.config["OUTBOX"][-1]["body"].split("code is ")[1][:6]
        self.assertEqual(other.post("/api/users/me/email/verify", {"code": code}).status_code, 409)


class GoogleTests(BaseCase):
    def setUp(self):
        super().setUp()
        self.app.config["GOOGLE_CLIENT_ID"] = "client-123.apps.googleusercontent.com"
        self.tokens = {}
        self.app.config["GOOGLE_VERIFY"] = lambda t: self.tokens[t]

    def token(self, name, sub, email, **kw):
        self.tokens[name] = {"aud": "client-123.apps.googleusercontent.com", "iss": "https://accounts.google.com",
                             "exp": str(int(time.time()) + 600), "email_verified": "true", "sub": sub, "email": email,
                             "name": "Grace Uwera", **kw}
        return name

    def test_new_google_user_finishes_registration_then_logs_in(self):
        api = Api(self.app)
        r = api.post("/api/auth/google", {"credential": self.token("t1", "g-1", "grace@gmail.com")})
        self.assertEqual(r.get_json(), {"need_registration": True, "email": "grace@gmail.com", "full_name": "Grace Uwera"})
        self.assertTrue(api.get("/api/auth/google/pending").get_json()["pending"])
        r = api.register({"full_name": "Grace Uwera", "phone": "0788555666", "role": "buyer", "consent": True, "use_google": True})
        self.assertEqual(r.status_code, 201, r.get_json())
        u = r.get_json()["user"]
        self.assertEqual((u["email"], u["email_verified"], u["google_linked"]), ("grace@gmail.com", True, True))
        # no password was set: password login fails, Google login works
        self.assertEqual(Api(self.app).post("/api/auth/login", {"login": "0788555666", "password": ""}).status_code, 401)
        r = Api(self.app).post("/api/auth/google", {"credential": self.token("t2", "g-1", "grace@gmail.com")})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["user"]["phone"], "+250788555666")

    def test_existing_account_with_same_email_is_linked(self):
        farmer = self.user("farmer")
        farmer.patch("/api/users/me", {"email": "alice@gmail.com"})          # typed at registration, never confirmed
        r = Api(self.app).post("/api/auth/google", {"credential": self.token("t", "g-9", "alice@gmail.com")})
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertTrue(r.get_json()["user"]["google_linked"])

    def test_bad_tokens_and_staff_refused(self):
        api = Api(self.app)
        for t in (self.token("aud", "x", "a@b.c", aud="someone-else"), self.token("exp", "x", "a@b.c", exp="1"),
                  self.token("unv", "x", "a@b.c", email_verified="false"), self.token("iss", "x", "a@b.c", iss="evil.com")):
            self.assertEqual(api.post("/api/auth/google", {"credential": t}).status_code, 401, t)
        self.app.config["GOOGLE_CLIENT_ID"] = ""
        self.assertEqual(api.post("/api/auth/google", {"credential": "x"}).status_code, 404)
        self.assertEqual(api.register({"full_name": "Xavier", "phone": "0788000111", "role": "buyer", "consent": True, "use_google": True}).status_code, 409)

    def test_public_config_and_csp_allow_google(self):
        c = self.app.test_client()
        self.assertEqual(c.get("/api/public/config").get_json()["google_client_id"], "client-123.apps.googleusercontent.com")
        page = c.get("/login.html")
        csp = page.headers["Content-Security-Policy"]
        page.close()
        self.assertIn("https://accounts.google.com/gsi/client", csp)
        self.assertNotIn("unsafe-inline", csp)
