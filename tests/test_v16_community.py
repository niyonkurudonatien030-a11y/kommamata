"""Version 1.6: Inka corner (public community posts), homepage hot deals, daily "Did you know?" tips."""
import io
from datetime import date

from PIL import Image

from backend.database import connect
from tests.helpers import BaseCase


def photo_with_gps():
    """A real JPEG carrying EXIF GPS data, as a phone camera would save it."""
    im = Image.new("RGB", (2400, 1800), (40, 120, 60))
    exif = Image.Exif()
    exif[0x010F] = "PhoneMaker"                                   # camera make
    exif[0x8825] = {1: "S", 2: (1.0, 39.0, 0.0), 3: "E", 4: (29.0, 30.0, 0.0)}   # GPSInfo near Nyabihu
    buf = io.BytesIO()
    im.save(buf, "JPEG", exif=exif)
    return buf.getvalue()


class PostTests(BaseCase):
    def post(self, api, kind="feeling", body="Good milk today", photo=None, **extra):
        form = {"kind": kind, "body": body, **extra}
        if photo is not None:
            form["photo"] = (io.BytesIO(photo), "cow.jpg")
        return api.c.post("/api/posts", data=form, headers=api.h, content_type="multipart/form-data")

    def db(self):
        return connect(str(self.tmp / "t.db"))

    def test_post_is_public_without_full_name(self):
        farmer = self.user("farmer", name="Alice Mukamana")
        r = self.post(farmer, "amazina", "Rugira rwa Gihanga ...", title="Rugira")
        self.assertEqual(r.status_code, 201, r.get_json())
        pid = r.get_json()["id"]
        visitor = self.app.test_client()
        feed = visitor.get("/api/public/posts").get_json()
        p = feed["posts"][0]
        self.assertEqual(p["id"], pid)
        self.assertEqual(p["author"]["name"], "Alice")                  # first name only
        self.assertNotIn("id", p["author"])                              # no profile link for visitors
        self.assertNotIn("Mukamana", str(feed))
        self.assertIn("tip", feed)
        self.assertEqual(visitor.get(f"/api/posts/{pid}").get_json()["author"]["name"], "Alice")
        # members see the full name and can open the profile
        member = self.user("buyer")
        mp = member.get("/api/posts").get_json()["posts"][0]
        self.assertEqual(mp["author"]["name"], "Alice Mukamana")
        self.assertIn("id", mp["author"])
        self.assertFalse(mp["mine"])

    def test_photo_is_cleaned_of_location_and_resized(self):
        farmer = self.user("farmer")
        r = self.post(farmer, "cow_photo", "", photo=photo_with_gps())
        self.assertEqual(r.status_code, 201, r.get_json())
        pid = r.get_json()["id"]
        got = self.app.test_client().get(f"/api/posts/{pid}/photo")      # public, like the post
        self.assertEqual(got.status_code, 200)
        self.assertEqual(got.mimetype, "image/jpeg")
        im = Image.open(io.BytesIO(got.data))
        self.assertLessEqual(max(im.size), 1600)
        exif = im.getexif()
        self.assertNotIn(0x8825, exif)                                    # no GPS
        self.assertNotIn(0x010F, exif)                                    # no camera make
        self.assertNotIn(b"PhoneMaker", got.data)

    def test_rules(self):
        farmer = self.user("farmer")
        self.assertEqual(self.post(farmer, "cow_photo", "no photo").status_code, 422)
        self.assertEqual(self.post(farmer, "feeling", "").status_code, 422)
        self.assertEqual(self.post(farmer, "poster", "x").status_code, 422)
        self.assertEqual(self.post(farmer, "feeling", "x", photo=b"not a picture at all").status_code, 415)
        self.assertEqual(self.app.test_client().post("/api/posts", data={"kind": "feeling", "body": "x"},
                                                     headers={"X-Requested-With": "x"}).status_code in (401, 403), True)
        admin = self.make_admin()
        self.assertEqual(self.post(admin, "feeling", "staff").status_code, 409)

    def test_ten_posts_a_day(self):
        farmer = self.user("farmer")
        for i in range(10):
            self.assertEqual(self.post(farmer, "saying", f"saying {i}").status_code, 201)
        self.assertEqual(self.post(farmer, "saying", "one more").status_code, 429)

    def test_like_delete_and_paging(self):
        farmer, buyer = self.user("farmer"), self.user("buyer")
        ids = [self.post(farmer, "vocabulary", f"word {i}").get_json()["id"] for i in range(10)]
        ids += [self.post(buyer, "feeling", f"buyer {i}").get_json()["id"] for i in range(10)]
        ids.append(self.post(self.user("driver"), "feeling", "last").get_json()["id"])
        page1 = buyer.get("/api/posts").get_json()
        self.assertEqual(len(page1["posts"]), 20)
        page2 = buyer.get(f"/api/posts?before={page1['next']}").get_json()
        self.assertEqual([p["id"] for p in page2["posts"]], [ids[0]])
        self.assertEqual(len(buyer.get("/api/posts?kind=vocabulary").get_json()["posts"]), 10)
        r = buyer.post(f"/api/posts/{ids[0]}/like").get_json()
        self.assertEqual((r["liked"], r["likes"]), (True, 1))
        self.assertEqual(buyer.post(f"/api/posts/{ids[0]}/like").get_json(), {"liked": False, "likes": 0})
        self.assertEqual(buyer.delete(f"/api/posts/{ids[0]}").status_code, 403)       # not the author
        self.assertEqual(farmer.delete(f"/api/posts/{ids[0]}").status_code, 200)
        self.assertEqual(self.app.test_client().get(f"/api/posts/{ids[0]}").status_code, 404)

    def test_report_and_staff_hide(self):
        farmer, buyer = self.user("farmer"), self.user("buyer")
        admin = self.make_admin()
        pid = self.post(farmer, "feeling", "bad words").get_json()["id"]
        self.assertEqual(farmer.post(f"/api/posts/{pid}/report", {"category": "other", "description": "x"}).status_code, 409)
        r = buyer.post(f"/api/posts/{pid}/report", {"category": "harassment", "description": "Insults"})
        self.assertEqual(r.status_code, 201, r.get_json())
        con = self.db()
        rep = con.execute("SELECT * FROM reports WHERE post_id IS NOT NULL").fetchone()
        con.close()
        self.assertEqual(rep["category"], "harassment")
        self.assertTrue(any(n["message"].startswith("URGENT") for n in admin.get("/api/notifications").get_json()))
        ops = self.make_admin("legal_adviser", "legal1")                   # cannot hide
        self.assertEqual(ops.post(f"/api/posts/{pid}/hide", {"reason": "x"}).status_code, 403)
        self.assertEqual(admin.post(f"/api/posts/{pid}/hide", {"reason": "Insults (Code of Conduct)"}).status_code, 200)
        self.assertEqual(self.app.test_client().get("/api/public/posts").get_json()["posts"], [])
        self.assertTrue(any("hidden" in n["message"] for n in farmer.get("/api/notifications").get_json()))


class HomeTests(BaseCase):
    def test_hot_deals_show_no_names_or_phones(self):
        farmer = self.user("farmer", name="Alice Mukamana")
        r = farmer.post("/api/listings", {"listing_type": "SELL", "litres": 80, "price_per_litre": 400,
                                          "location_name": "Behind Alice's house, Mukamira", "district": "Nyabihu",
                                          "available_from": "2026-01-01T05:00:00Z", "min_lactometer": 1.026,
                                          "max_lactometer": 1.032})
        self.assertEqual(r.status_code, 201, r.get_json())
        home = self.app.test_client().get("/api/public/home").get_json()
        self.assertEqual(len(home["hot_deals"]), 1)
        d = home["hot_deals"][0]
        self.assertEqual((d["litres"], d["price_per_litre"], d["district"], d["role"]), (80, 400, "Nyabihu", "farmer"))
        text = str(home)
        for secret in ("Alice", "Mukamana", "Behind", farmer.phone):
            self.assertNotIn(secret, text)
        self.assertEqual(home["stats"]["open_offers"], 1)
        self.assertEqual(home["stats"]["lowest_price"], 400)
        self.assertIn("text", home["tip"])


class TipTests(BaseCase):
    def tips(self, api):
        return [n for n in api.get("/api/notifications").get_json() if n["message"].startswith(("Did you know?", "Wari uzi ko?"))]

    def test_one_tip_a_day_in_app_and_switch_off(self):
        from backend.services import tips
        farmer = self.user("farmer")
        farmer.get("/api/auth/me")
        farmer.get("/api/auth/me")
        got = self.tips(farmer)
        self.assertEqual(len(got), 1)
        self.assertIn(tips.tip_of_day()[2], got[0]["message"])
        # switched off: no tip for another user
        buyer = self.user("buyer")
        self.assertEqual(buyer.patch("/api/users/me/settings", {"daily_tips": False}).get_json()["daily_tips"], False)
        buyer.get("/api/auth/me")
        self.assertEqual(self.tips(buyer), [])
        # Kinyarwanda users get the Kinyarwanda text
        rw = self.user("farmer")
        rw.patch("/api/users/me/settings", {"language": "rw"})
        rw.get("/api/auth/me")
        self.assertTrue(self.tips(rw)[0]["message"].startswith("Wari uzi ko?"))
        # staff get no tips
        admin = self.make_admin()
        admin.get("/api/auth/me")
        self.assertEqual(self.tips(admin), [])

    def test_tip_rotation_and_texts(self):
        from backend.services import tips
        self.assertGreaterEqual(len(tips.TIPS), 20)
        kinds = {t[1] for t in tips.TIPS}
        self.assertEqual(kinds, {"safety", "app"})
        for t in tips.TIPS:
            self.assertTrue(t[2] and t[3], t[0])
        d = date(2026, 12, 4)
        self.assertNotEqual(tips.tip_of_day(d)[0], tips.tip_of_day(date(2026, 12, 5))[0])
        self.assertEqual(len({t[0] for t in tips.TIPS}), len(tips.TIPS))
