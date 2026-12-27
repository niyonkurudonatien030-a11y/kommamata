# Deploying AmataShield on Render (with GitHub)

## Upgrading to 1.7.0 (alerts on a closed phone, handover code, protection)
1. Make a backup first if you have real data: `python scripts/backup.py`.
2. Push the new files. Render installs `cryptography` by itself; the database adds its new tables and columns by itself.
3. Set `CONTACT_EMAIL` (iPhones may refuse alerts without a real contact address).
4. `/api/health` must show `"version": "1.7.0"`. Then test one alert: turn alerts on, close the page, and book from another phone.

People stay logged in. Deals already on the way have no handover code and finish as before.
On a free plan the database is erased at each restart, and with it the alert keys: phones connect again when the person opens
AmataShield. To keep the same key, set `VAPID_PRIVATE_KEY`. iPhones need AmataShield on the Home Screen (iOS 16.4 or later).
For the Android APK, turn on **notification delegation** in PWABuilder and build it again.

## Upgrading to 1.6.0 (Inka corner, hot deals, daily tips)
Push the new files. Render installs the new dependency **Pillow** by itself (`pip install -r requirements.txt`); the
database adds the new tables and columns by itself. No new variables. `/api/health` must show `"version": "1.6.0"`.
On the free plan, community photos are erased at each restart like the other uploads.

## Upgrading to 1.5.2 (Android app)
Push the new files as usual. No new variables are required; for the Android app add `ANDROID_PACKAGE_NAME` and
`ANDROID_SHA256_FINGERPRINTS` later, as `documentation/ANDROID_APK.md` explains. `/api/health` must show `"version": "1.5.2"`.

## Upgrading to 1.5.1 (Privacy Policy 1.1, business details, report to the authorities)
1. Replace the repository files with the contents of the `amatashield/` folder of `AmataShield_v1.5.1_deploy.zip`
   and push. The database adds the `site_info` table by itself. No new environment variables.
2. Open `/api/health`: it must show `"version": "1.5.1"`.
3. Sign in at the staff page as the owner > Console > **Business and legal details**. Fill in what you have now
   (for example your name, phone, email, and you as data protection officer) and Save. Leave the NCSA and RICA
   numbers empty until you receive them. Check the result on `/legal.html#privacy`.

## Upgrading to 1.5 (booking hold, deal chat, analytics)
1. Replace the repository files with the contents of the `amatashield/` folder of `AmataShield_v1.5.0_deploy.zip`
   (same way as below) and push. Render rebuilds; the database adds the two chat tables by itself.
2. Render > your service > **Environment**: if there is a variable `BOOKING_HOLD_SECONDS` with the value `60`,
   change it to `180` (or delete it: 180 is now the default). Otherwise the old 60-second hold stays.
3. Open `/api/health`: it must show `"version": "1.5.0"` and `"booking_hold_seconds": 180`.
No other new settings.

## 1. Put the code on GitHub
1. Unzip `AmataShield_v1.2_deploy.zip`. Inside is one folder `amatashield/` - its contents are the repository.
2. Easiest way to replace the old code in `nizikamwe` (branch `master`): on your computer
   ```bash
   git clone https://github.com/niyonkurudonatien030-a11y/nizikamwe.git
   cd nizikamwe
   git rm -r -q .                         # remove old files (history is kept)
   cp -r ../amatashield/. .               # copy the new files, including hidden ones (.gitignore, .env.example)
   git add -A
   git commit -m "AmataShield 1.2.0"
   git push
   ```
   Without git: on github.com open the repository, delete the old folders, then "Add file > Upload files" and drag the
   *contents* of `amatashield/` (not the folder itself). Check that `render.yaml`, `run.py` and `requirements.txt`
   are at the top level of the repository.
3. Never upload a `.env` file or a `data/` folder.

## Your existing service (nizikamwe.onrender.com)
Nothing to change in Render. Push the new files to `master`; Render rebuilds. Your variables keep working:
`DEMO_DATA=1` refills demo data, and `ADMIN_PHONE` + `ADMIN_PASSWORD` become the owner staff account:
open `/staff.html` (three dots), staff name `admin`, your ADMIN_PASSWORD, add the key to your authenticator app,
then choose a new 12-character password. Check `/api/health` shows `"version": "1.2.0"`.
If the deploy fails, Render > Events > Rollback to this morning's deploy, and send me the log.

## 2. Create or update the Render service
- **New service:** Render > New > Blueprint > choose the repository. Render reads `render.yaml`.
- **Existing service:** Settings > Build & Deploy:
  - Build command: `pip install -r requirements.txt`
  - Start command: `gunicorn run:app --preload --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 120`
  - Health check path: `/api/health`

## 3. Environment variables (Render > Environment)
| Name | Value |
|---|---|
| SECRET_KEY | long random text (Render can generate it) |
| SESSION_COOKIE_SECURE | 1 |
| TRUST_PROXY | 1 |
| STAFF_OWNER_USERNAME | your staff name, e.g. `donatien` |
| STAFF_OWNER_PASSWORD | 12+ characters with a-z, A-Z, 0-9 and a symbol |
| STAFF_OWNER_EMAIL | optional, for email codes |
| LOAD_SAMPLE_DATA | 1 for demos on the free plan, 0 before real users |
| BREVO_API_KEY | automatic email (see 3a). Works on the free plan |
| MAIL_FROM, MAIL_FROM_NAME | sender email verified in Brevo, and the name shown (AmataShield) |
| GOOGLE_CLIENT_ID | optional "Continue with Google" (see 3b) |
| REGISTRATION_DOC_REQUIRED, REQUIRE_TRADE_SETUP | 1 (document at registration; payment method + document before posting or booking) |
| SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD | only on a PAID instance: Render's free plan blocks SMTP ports 25, 465 and 587 |
| SUPPORT_WHATSAPP, CONTACT_EMAIL, CONTACT_PHONE | shown to users |
| GEMINI_API_KEY, GOOGLE_MAPS_API_KEY | optional |

### 3a. Automatic email with Brevo (free, 300 emails a day)
1. Create a free account at brevo.com.
2. Senders, Domains & Dedicated IPs > Senders > Add a sender: your Gmail (or other) address; click the link Brevo emails you.
3. SMTP & API > API Keys > Generate a new API key. Copy it once.
4. Render > Environment: `BREVO_API_KEY` = the key, `MAIL_FROM` = the verified sender address. Save (Render redeploys).
5. Staff console > Automatic email > Send a test email. The list shows "sent" or the provider's error.
Emails are written to an outbox inside the same database change and sent by a background sender with automatic
retries (after 1, 5, 15 and 60 minutes). Nobody has to press anything. Without a domain of your own, some emails may
land in spam at first; ask users to mark them "not spam". Never put the key in GitHub.

### 3b. "Continue with Google" (optional)
1. console.cloud.google.com > create a project > APIs & Services > OAuth consent screen: External, app name AmataShield,
   support email, add the privacy page `https://nizikamwe.onrender.com/legal.html#privacy`.
2. Credentials > Create credentials > OAuth client ID > Web application. Authorised JavaScript origins:
   `https://nizikamwe.onrender.com` (and `http://localhost:8000` for testing). No redirect URI is needed.
3. Copy the Client ID (ends with `.apps.googleusercontent.com`) into Render > Environment > `GOOGLE_CLIENT_ID`.
The button then appears on the login and registration pages. A client ID is not a secret, but keep it in Render anyway.

## 4. First staff sign-in
Open `https://<your-app>.onrender.com/staff.html` (or the three dots / "Staff sign-in" link at the bottom of the home
and login pages). Staff can NOT log in on the normal login page; if the normal login accepts the owner account, the site is
still running an old version: check `/api/health` shows `"version": "1.3.0"`. Enter the
owner name and password, add the key shown into Google Authenticator / Microsoft Authenticator, type the 6-digit code.
Then create the other staff accounts in Staff console > Staff accounts.

### Staff sign-in says "Wrong name or password"
1. Open `https://<your-app>.onrender.com/api/health` and read `staff_owner`:
   - `not set ...`: Render > Environment has no STAFF_OWNER_USERNAME / STAFF_OWNER_PASSWORD. Add both, Save, wait for Live.
   - `... too weak ...`: the password needs 12+ characters with small and capital letters, a number and a symbol.
   - `ok (...)`: the account exists. Type the name exactly as in STAFF_OWNER_USERNAME (small letters) and the password
     exactly as in STAFF_OWNER_PASSWORD. Forgot it, or changed it inside the app? Add `STAFF_OWNER_RESET` = `1`,
     Save, sign in with the Render password and set up the authenticator again, then delete STAFF_OWNER_RESET.
2. After 5 wrong tries, sign-in is locked for 10 minutes.

## 5. Data
The free plan has no persistent disk: the database and uploads are erased on every restart and deploy. Before real
users: choose a paid instance, add a Disk mounted at `/var/data`, set `DATA_DIR=/var/data`, set `LOAD_SAMPLE_DATA=0`,
and (when real users come) add a daily Cron Job `python scripts/retention.py --apply` with `RETENTION_ENABLED=1`.

## 6. Rolling back
Render > your service > Events > pick an earlier successful deploy > "Rollback to this deploy".
