"""Version 1.5: 3-minute booking hold, deal chat for everyone in the deal, customer analytics."""
from datetime import datetime, timedelta, timezone

from backend import common
from backend.database import connect
from tests.helpers import BaseCase


class V15Base(BaseCase):
    def hire_driver(self, buyer, driver, tx, wage=2000):
        job = buyer.post(f"/api/transactions/{tx}/job", {"wage_rwf": wage, "contact_method": "app"}).get_json()["job"]["id"]
        self.assertEqual(driver.post(f"/api/jobs/{job}/apply", {"proposed_wage_rwf": wage}).status_code, 201)
        app_id = self.tx(buyer, tx)["job"]["applications"][0]["application_id"]
        self.assertEqual(buyer.post(f"/api/jobs/{job}/select", {"application_id": app_id}).status_code, 200)
        self.assertEqual(driver.post(f"/api/jobs/{job}/accept").status_code, 200)
        return job

    def complete_deal(self, farmer, buyer, litres=40, price=350, accept=None):
        """Book, confirm, carry (seller), check at pickup and arrival, accept, report and confirm payment."""
        tx = self.agreed_deal(farmer, buyer, litres=litres, price_per_litre=price)
        self.assertEqual(farmer.post(f"/api/transactions/{tx}/transport/self").status_code, 200)
        ev = self.photo(farmer, tx)
        r = farmer.post(f"/api/transactions/{tx}/quality", {"stage": "PICKUP", "evidence_id": ev, "reading_sg": 1.030})
        self.assertEqual(r.status_code, 201, r.get_json())
        self.assertEqual(farmer.post(f"/api/transactions/{tx}/arrived", {"no_code_reason": "Buyer has no phone today"}).status_code, 200)
        ev = self.photo(buyer, tx)
        self.assertEqual(buyer.post(f"/api/transactions/{tx}/quality", {"stage": "ARRIVAL", "evidence_id": ev, "reading_sg": 1.030}).status_code, 201)
        got = accept if accept is not None else litres
        r = buyer.post(f"/api/transactions/{tx}/decision", {"decision": "accept", "accepted_litres": got})
        self.assertEqual(r.status_code, 200, r.get_json())
        milk = next(p for p in r.get_json()["payments"] if p["purpose"] == "MILK")
        r = buyer.post(f"/api/payments/{milk['id']}/report", {"method_type": "momo_phone", "reference": "MP1", "amount_rwf": round(got * price)})
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(farmer.post(f"/api/payments/{milk['id']}/confirm").status_code, 200)
        self.assertEqual(self.tx(buyer, tx)["status"], "COMPLETED")
        return tx


class HoldTests(V15Base):
    def test_hold_is_three_minutes_and_shown_everywhere(self):
        self.assertEqual(self.app.config["BOOKING_HOLD_SECONDS"], 180)
        api = self.user("buyer")
        self.assertEqual(api.get("/api/public/config").get_json()["booking_hold_seconds"], 180)
        self.assertEqual(api.get("/api/health").get_json()["booking_hold_seconds"], 180)
        farmer, buyer = self.user("farmer"), self.user("buyer")
        lst = self.sell_listing(farmer)
        t0 = datetime.now(timezone.utc)
        tx = buyer.post(f"/api/listings/{lst['id']}/book", {"litres": 10}).get_json()
        left = (datetime.fromisoformat(tx["hold_expires_at"].replace("Z", "+00:00")) - t0).total_seconds()
        self.assertTrue(178 <= left <= 181, left)
        note = farmer.get("/api/notifications").get_json()[0]["message"]
        self.assertIn("Confirm within 3 minutes", note)
        # still confirmable at 2 min 59 s
        common.set_clock(lambda: t0 + timedelta(seconds=178))
        self.assertEqual(farmer.post(f"/api/transactions/{tx['id']}/confirm").status_code, 200)

    def test_hold_text(self):
        from backend.services.transactions import hold_text
        self.assertEqual([hold_text(x) for x in (180, 60, 90, 45, 61)],
                         ["3 minutes", "1 minute", "1 minute 30 seconds", "45 seconds", "1 minute 1 second"])


class ChatTests(V15Base):
    def test_everyone_in_the_deal_can_chat_and_outsiders_cannot(self):
        farmer, buyer, driver = self.user("farmer"), self.user("buyer"), self.user("driver", vehicle_type="motorcycle")
        outsider, other_driver = self.user("buyer"), self.user("driver", vehicle_type="car")
        tx = self.agreed_deal(farmer, buyer)
        r = buyer.post(f"/api/transactions/{tx}/messages", {"body": "  Hello,   can you bring it at 7?  "})
        self.assertEqual(r.status_code, 201, r.get_json())
        self.assertEqual(r.get_json()["body"], "Hello, can you bring it at 7?")
        self.assertEqual(r.get_json()["sender_role"], "buyer")
        self.assertTrue(r.get_json()["mine"])
        # the farmer sees it as unread, in the list, the deal and the dashboard, and gets ONE alert
        self.assertEqual(farmer.get("/api/transactions").get_json()[0]["unread_messages"], 1)
        self.assertEqual(self.tx(farmer, tx)["chat"]["unread"], 1)
        buyer.post(f"/api/transactions/{tx}/messages", {"body": "Second message"})
        alerts = [n for n in farmer.get("/api/notifications").get_json() if n["link"] == f"#/transaction/{tx}/chat"]
        self.assertEqual(len(alerts), 1)
        self.assertIn("2 unread message", " ".join(t["text"] for t in farmer.get("/api/dashboard").get_json()["todo"]))
        m = farmer.get(f"/api/transactions/{tx}/messages").get_json()
        self.assertEqual([x["body"] for x in m["messages"]], ["Hello, can you bring it at 7?", "Second message"])
        self.assertFalse(m["messages"][0]["mine"])
        self.assertTrue(m["can_post"])
        self.assertEqual(self.tx(farmer, tx)["chat"]["unread"], 0)        # reading marks it read
        chat_alerts = [n for n in farmer.get("/api/notifications").get_json() if n["link"] == f"#/transaction/{tx}/chat"]
        self.assertTrue(all(n["is_read"] for n in chat_alerts))         # ... and clears its alert
        # polling with ?after= only returns newer messages
        last = m["messages"][-1]["id"]
        farmer.post(f"/api/transactions/{tx}/messages", {"body": "Yes, 7 o'clock"})
        newer = buyer.get(f"/api/transactions/{tx}/messages?after={last}").get_json()["messages"]
        self.assertEqual([x["body"] for x in newer], ["Yes, 7 o'clock"])
        # outsiders and drivers not hired for this deal see nothing
        for api in (outsider, driver, other_driver):
            self.assertEqual(api.get(f"/api/transactions/{tx}/messages").status_code, 404)
            self.assertEqual(api.post(f"/api/transactions/{tx}/messages", {"body": "hi"}).status_code, 404)
        # once hired and accepted, the driver joins the conversation
        self.hire_driver(buyer, driver, tx)
        r = driver.post(f"/api/transactions/{tx}/messages", {"body": "I am on my way"})
        self.assertEqual(r.status_code, 201, r.get_json())
        self.assertEqual(r.get_json()["sender_role"], "driver")
        people = farmer.get(f"/api/transactions/{tx}/messages").get_json()["participants"]
        self.assertEqual(sorted(p["role"] for p in people), ["buyer", "driver", "seller"])
        self.assertEqual(other_driver.get(f"/api/transactions/{tx}/messages").status_code, 404)

    def test_chat_works_while_waiting_for_confirmation_and_closes_when_deal_ends(self):
        farmer, buyer = self.user("farmer"), self.user("buyer")
        lst = self.sell_listing(farmer)
        tx = buyer.post(f"/api/listings/{lst['id']}/book", {"litres": 10}).get_json()["id"]
        self.assertEqual(farmer.post(f"/api/transactions/{tx}/messages", {"body": "Is 10 L enough for you?"}).status_code, 201)
        self.assertEqual(farmer.post(f"/api/transactions/{tx}/decline", {"reason": "sold"}).status_code, 200)
        r = buyer.post(f"/api/transactions/{tx}/messages", {"body": "ok"})
        self.assertEqual(r.status_code, 409)
        m = buyer.get(f"/api/transactions/{tx}/messages").get_json()
        self.assertFalse(m["can_post"])
        self.assertIn("closed", m["closed_reason"])
        self.assertEqual(len(m["messages"]), 1)                       # still readable

    def test_message_rules(self):
        farmer, buyer = self.user("farmer"), self.user("buyer")
        tx = self.agreed_deal(farmer, buyer)
        self.assertEqual(buyer.post(f"/api/transactions/{tx}/messages", {"body": "   "}).status_code, 422)
        self.assertEqual(buyer.post(f"/api/transactions/{tx}/messages", {"body": "x" * 1001}).status_code, 422)
        self.assertEqual(buyer.post(f"/api/transactions/{tx}/messages", {"body": "line 1\n\n\n\nline 2"}).get_json()["body"], "line 1\n\nline 2")
        html = "<script>alert(1)</script>"
        self.assertEqual(buyer.post(f"/api/transactions/{tx}/messages", {"body": html}).get_json()["body"], html)  # stored as text; the page escapes it
        for i in range(18):                                              # 2 + 18 = 20 messages in one minute
            buyer.post(f"/api/transactions/{tx}/messages", {"body": f"m{i}"})
        self.assertEqual(buyer.post(f"/api/transactions/{tx}/messages", {"body": "too many"}).status_code, 429)
        # messages are part of the record: the database refuses edits and deletion
        con = connect(str(self.tmp / "t.db"))
        with self.assertRaises(Exception):
            con.execute("UPDATE deal_messages SET body='changed' WHERE id=1")
        with self.assertRaises(Exception):
            con.execute("DELETE FROM deal_messages WHERE id=1")
        con.execute("UPDATE deal_messages SET body='[removed]' WHERE id=1")      # only the retention script's change is allowed
        con.close()

    def test_staff_can_read_but_not_write_and_coop_cannot_read(self):
        farmer, buyer = self.user("farmer"), self.user("buyer")
        tx = self.agreed_deal(farmer, buyer)
        buyer.post(f"/api/transactions/{tx}/messages", {"body": "hello"})
        admin = self.make_admin()
        m = admin.get(f"/api/transactions/{tx}/messages").get_json()
        self.assertEqual(len(m["messages"]), 1)
        self.assertTrue(m["read_only_staff"])
        self.assertFalse(m["can_post"])
        self.assertEqual(admin.post(f"/api/transactions/{tx}/messages", {"body": "staff"}).status_code, 403)
        self.assertEqual(self.tx(buyer, tx)["chat"]["unread"], 0)           # staff reading does not change the parties' counters


class AnalyticsTests(V15Base):
    def test_seller_and_buyer_analytics(self):
        farmer, buyer, buyer2 = self.user("farmer"), self.user("buyer", "Kigali Dairy"), self.user("buyer", "Musanze Shop")
        self.complete_deal(farmer, buyer, litres=40, price=350, accept=38)   # 13,300
        self.complete_deal(farmer, buyer, litres=20, price=400)              # 8,000
        self.complete_deal(farmer, buyer2, litres=10, price=300)             # 3,000
        lst = self.sell_listing(farmer)
        open_tx = buyer.post(f"/api/listings/{lst['id']}/book", {"litres": 5}).get_json()["id"]
        farmer.post(f"/api/transactions/{open_tx}/decline", {"reason": "no"})

        a = farmer.get("/api/analytics?period=30").get_json()
        self.assertEqual(a["kind"], "trader")
        self.assertEqual(a["sold"], {"deals": 3, "litres": 68.0, "value_rwf": 24300, "avg_price_per_litre": 357})
        self.assertEqual(a["bought"]["deals"], 0)
        self.assertEqual(a["money"]["earned_confirmed_rwf"], 24300)
        self.assertEqual(a["money"]["earned_milk_rwf"], 24300)
        self.assertEqual(a["money"]["waiting_to_receive_rwf"], 0)
        self.assertEqual(a["outcomes"]["completed"], 3)
        self.assertEqual(a["outcomes"]["ended_without_deal"], 1)
        self.assertEqual(a["completion_rate"], 0.75)
        self.assertEqual(a["quality"], {"pickup_checks": 3, "within_terms": 3})
        top = a["top_partners"]
        self.assertEqual((top[0]["name"], top[0]["deals"], top[0]["value_rwf"]), ("Kigali Dairy", 2, 21300))
        self.assertEqual((top[1]["name"], top[1]["deals"]), ("Musanze Shop", 1))
        self.assertEqual(len(a["recent"]), 4)
        self.assertEqual(a["recent"][0]["status"], "DECLINED")
        self.assertEqual(len(a["chart"]["points"]), 30)
        self.assertEqual(sum(p["sold_rwf"] for p in a["chart"]["points"]), 24300)

        b = buyer.get("/api/analytics?period=all").get_json()
        self.assertEqual((b["bought"]["deals"], b["bought"]["value_rwf"]), (2, 21300))
        self.assertEqual(b["money"]["paid_confirmed_rwf"], 21300)
        self.assertEqual(b["top_partners"][0]["bought_from"], 2)
        self.assertEqual(len(b["chart"]["points"]), 24)
        self.assertEqual(len(buyer.get("/api/analytics?period=90").get_json()["chart"]["points"]), 13)
        self.assertEqual(len(buyer.get("/api/analytics?period=365").get_json()["chart"]["points"]), 12)
        self.assertEqual(buyer.get("/api/analytics?period=7").status_code, 422)

    def test_period_filter_and_csv(self):
        farmer, buyer = self.user("farmer", "=HYPERLINK(1)"), self.user("buyer")
        self.complete_deal(farmer, buyer, litres=10, price=300)
        future = datetime.now(timezone.utc) + timedelta(days=45)
        common.set_clock(lambda: future)
        self.assertEqual(farmer.get("/api/analytics?period=30").get_json()["sold"]["deals"], 0)
        self.assertEqual(farmer.get("/api/analytics?period=90").get_json()["sold"]["deals"], 1)
        common.set_clock(None)
        r = buyer.get("/api/analytics/export.csv?period=all")
        self.assertEqual(r.status_code, 200)
        text = r.get_data(as_text=True)
        self.assertIn("deal_id", text)
        self.assertIn("'=HYPERLINK(1)", text)                          # spreadsheet formulas are neutralised
        self.assertIn("COMPLETED", text)

    def test_driver_analytics_and_access(self):
        farmer, buyer, driver = self.user("farmer"), self.user("buyer"), self.user("driver", vehicle_type="motorcycle")
        tx = self.agreed_deal(farmer, buyer)
        self.hire_driver(buyer, driver, tx, wage=2500)
        d = driver.get("/api/analytics").get_json()
        self.assertEqual(d["kind"], "driver")
        self.assertEqual(d["jobs"]["taken"], 1)
        self.assertEqual(d["top_partners"][0]["wages_rwf"], 2500)
        self.assertEqual(driver.get("/api/analytics/export.csv").status_code, 403)
        admin = self.make_admin()
        self.assertEqual(admin.get("/api/analytics").status_code, 403)
        from tests.helpers import Api
        self.assertEqual(Api(self.app).get("/api/analytics").status_code, 401)
