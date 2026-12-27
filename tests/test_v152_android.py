"""Version 1.5.2: installable app (manifest, icons, offline page, service worker) and the Android link file."""
import json
from pathlib import Path

from backend.app import create_app
from tests.helpers import BaseCase

ROOT = Path(__file__).resolve().parent.parent
PAGES = ("index", "login", "register", "reset", "app", "legal")


class InstallableAppTests(BaseCase):
    def test_manifest_is_served_and_complete(self):
        r = self.app.test_client().get("/manifest.webmanifest")
        self.assertEqual(r.status_code, 200)
        self.assertIn("manifest+json", r.content_type)
        m = json.loads(r.data)
        self.assertEqual(m["start_url"], "/app.html")
        self.assertEqual(m["display"], "standalone")
        purposes = {(i["sizes"], i["purpose"]) for i in m["icons"]}
        for need in (("192x192", "any"), ("512x512", "any"), ("512x512", "maskable")):
            self.assertIn(need, purposes)
        for icon in m["icons"]:
            self.assertEqual(self.app.test_client().get(icon["src"]).status_code, 200, icon["src"])

    def test_every_user_page_links_the_manifest(self):
        for p in PAGES:
            self.assertIn('rel="manifest" href="/manifest.webmanifest"', (ROOT / "frontend" / f"{p}.html").read_text(encoding="utf-8"), p)
        self.assertNotIn("manifest", (ROOT / "frontend" / "staff.html").read_text(encoding="utf-8"))

    def test_download_button_is_on_the_pages(self):
        for p in ("index", "login", "register", "community"):
            self.assertIn("data-install", (ROOT / "frontend" / f"{p}.html").read_text(encoding="utf-8"), p)
        for js in ("app", "misc"):
            self.assertIn("data-install", (ROOT / "frontend" / "js" / f"{js}.js").read_text(encoding="utf-8"), js)

    def test_offline_page_and_service_worker(self):
        c = self.app.test_client()
        self.assertEqual(c.get("/offline.html").status_code, 200)
        sw = c.get("/sw.js").get_data(as_text=True)
        self.assertIn("addEventListener('fetch'", sw)
        self.assertIn("/offline.html", sw)
        self.assertIn("notificationclick", sw)          # notifications still work

    def test_assetlinks_empty_until_configured(self):
        r = self.app.test_client().get("/.well-known/assetlinks.json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json(), [])
        self.assertEqual(self.app.test_client().get("/api/health").get_json()["android_app"], "not linked")

    def test_assetlinks_when_configured(self):
        fp = "AB:CD:EF:01:23:45:67:89:AB:CD:EF:01:23:45:67:89:AB:CD:EF:01:23:45:67:89:AB:CD:EF:01:23:45:67:89"
        app = create_app({"DATA_DIR": self.tmp / "b", "DATABASE_PATH": str(self.tmp / "b.db"), "SECRET_KEY": "x",
                          "ANDROID_PACKAGE_NAME": "rw.amatashield.app", "ANDROID_SHA256_FINGERPRINTS": [fp]})
        data = app.test_client().get("/.well-known/assetlinks.json").get_json()
        self.assertEqual(data[0]["target"]["package_name"], "rw.amatashield.app")
        self.assertEqual(data[0]["target"]["sha256_cert_fingerprints"], [fp])
        self.assertEqual(data[0]["relation"], ["delegate_permission/common.handle_all_urls"])
        self.assertEqual(app.test_client().get("/api/health").get_json()["android_app"], "linked: rw.amatashield.app")
