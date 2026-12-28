# AmataShield

**Transparent dairy deals, shared evidence.** A mobile-first web app where farmers, buyers, drivers/riders, collectors and cooperatives in Rwanda record a milk deal from listing to payment: agreed litres and price, lactometer-test evidence, delivery acceptance or dispute, and payment status.

> **What it is not.** AmataShield does not hold or send money, is not escrow or a bank, and never certifies milk as safe. It is a shared, time-stamped record. AI only *suggests*; people confirm.

Version **1.7.0** (27 December 2026): alerts on a closed phone, a **handover code**, **Protect my account**, milk alerts,
comments, blocking, facts on profiles, two signatures for bans and data download (see `CHANGELOG.md`).

Version 1.6.0 (4 December 2026): the public **Inka corner** (cow photos, amazina y'inka, ibyivugo, sayings and milk
words; visitors are invited to join after every two posts), **hot deals on the homepage** (no names or phones) and
**daily "Did you know?" tips** about online safety and the app.

Version 1.5.2 (3 December 2026): AmataShield can be installed as an app and packaged as an **Android APK** with
PWABuilder (see `documentation/ANDROID_APK.md`). A "No internet" page replaces browser errors.

Version 1.5.1 (2 December 2026): **Privacy Policy 1.1**, a staff page where the owner fills in the business and
legal details shown on the policy (empty fields show "not yet published"), and a **How to report a problem** section:
users report to AmataShield first and immediately; AmataShield handles the case and takes crimes to the authorities
(RIB, NCSA) itself. Staff opening a deal chat is now recorded.

Version 1.5.0 (2 December 2026): the booking confirmation time is now **3 minutes** (users found 60 seconds too
short), a **deal chat** for the seller, buyer and driver of each deal, and **My analytics** (what you sold and bought,
money earned and paid, who you trade with most, recent deals, CSV download).

Version 1.4.0 (29 November 2026): one person or company = one account (document numbers checked, banned people
cannot return with the same ID), phone number change that keeps the account, and a "Contact the team" form for people
who cannot log in. Version 1.3.0: automatic email, staff-trained help assistant (English and Kinyarwanda), loud
alerts with phone notifications, login with email or Google, documents at registration and a payment method before
trading. See `CHANGELOG.md`.

## Features
**Deals (from v1.1)**
- Roles: farmer, buyer, driver/rider, supplier/collector, cooperative admin. Marketplace with sell offers and buy requests, filters by price, litres, district and distance.
- Booking with a **confirmation window** (default 3 minutes = 180 s). Book all or part of a listing; a farmer can offer *up to* what a buyer requested (e.g. 60 of 100 L) and the rest stays open.
- Driver jobs with wages, lactometer gate at pickup and arrival, evidence vault with SHA-256 fingerprints, payment tracking, disputes, Gemini photo reading, Google Maps trip times, tamper-evident audit log.

**New in v1.5**
- **3-minute booking hold** (`BOOKING_HOLD_SECONDS`, default 180). The deal page shows the time left as minutes:seconds.
- **Deal chat**: one conversation per deal for the seller, the buyer and the hired driver (or the party carrying the milk). Unread counters on the deals list, the deal page and the dashboard; one alert per unread conversation. Messages cannot be edited or deleted (part of the record); staff can read them when reviewing a deal; cooperative managers cannot.
- **My analytics** (chart icon in the header, dashboard card, Me page): earned / waiting / paid / still to pay, milk sold and bought with average prices, value over time (30 days, 3 months, 12 months, all time), how deals ended, quality checks passed, the people you trade with most, recent deals and a CSV download. Drivers see wages, jobs, litres carried and the customers who hire them most.

**New in v1.3**
- **Automatic email** (outbox + background sender with retries; Brevo API works on Render's free plan).
- **Train the help assistant** in the staff console: questions and answers in English and Kinyarwanda, test box, unanswered questions.
- **Alerts**: permission prompt, loud alert sound, phone notifications while the site is open.
- **Login with phone, confirmed email or Google**. **ID / legal documents at registration**. **Payment method required** before posting or booking.

**New in v1.2**
- **Password reset** by email code or **WhatsApp-assisted** code (support staff send it from the official number), **email verification** with a 6-digit code.
- **Notifications** in the app and by email (for confirmed emails). **Follow** people and get notified when they post milk.
- **Settings**: language (**English / Kinyarwanda**), theme (**light / night**), email notifications, change password, **deactivate** or **delete** account.
- **Kinyarwanda interface** for all buttons, labels and menus (about 780 entries; review sheet in `documentation/translations_rw.csv`).
- **Verification documents**: personal users give an ID number and photo (national ID, passport, driving licence or other ID); companies and cooperatives upload legal operation documents. Staff approve = Verified badge.
- **Feedback**: rate the buyer/seller/driver after delivery, public profiles with ratings, rate the website, report bugs, ideas, complaints and claims.
- **Reports** of fake users, scams, fake listings and booked milk sold elsewhere. **Strikes**: temporary suspension, the **3rd strike is a permanent ban**. Suspended users see which document they broke (not internal notes) and can **appeal**.
- **Delete a one-sided deal** (one the other side never agreed to) from your own list.
- **Export a deal** as **PDF** (server) or **PNG** picture (phone).
- **Help chat** answering common questions in English or Kinyarwanda (works without AI; uses Gemini only as a fallback).
- **Legal pages**: Privacy Policy v1.0 (29 Nov 2026), Terms, Code of Conduct, role agreements, enforcement and appeals, cookies, who runs AmataShield.
- **Pilot subscriptions** without payment integration: the user uploads proof of a MoMo/bank payment and staff accept it.
- **Hidden staff sign-in** (the three dots at the bottom of the home and login pages): staff name + strong password (12+ characters with small and capital letters, numbers and symbols) + one-time code from an **authenticator app or email**. Staff roles: owner, IT admin, operations (support), dispute reviewer / lawyer, external legal adviser, each with only the access the job needs.
- Profile photos (built, **hidden** until real users come) and a **retention script** (built, **off** until real users come).

## Quick start (Windows, macOS, Linux). Needs Python 3.10+
```bash
cd amatashield
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt   # includes Pillow for demo photos
cp .env.example .env               # Windows: copy .env.example .env  (then edit it)
python scripts/init_db.py --sample # fictional demo users and listings
python run.py                      # open http://127.0.0.1:8000
```
Demo logins (password `Demo1234!`): farmer `0788000002`, buyer `0788000004`, driver `0788000006`, collector `0788000008`, cooperative `0788000009`.
Demo staff: open `/staff.html` (or tap the three dots), name `admin`, password `Demo#Staff2026`, then set up an authenticator app with the key shown. All demo people are fictional.

Optional demo journeys on a fresh database: `python scripts/seed_demo.py`.

## Deploy on Render
**Already deployed (nizikamwe.onrender.com)?** Replace the repository files with these and push to `master`; Render redeploys by itself.
No setting needs to change: the Procfile start command and your variables `DEMO_DATA`, `ADMIN_PHONE`, `ADMIN_PASSWORD` still work.
Your admin now signs in at `/staff.html` with the staff name **admin** and `ADMIN_PASSWORD`, then sets a 12-character password and an authenticator app.

See `documentation/DEPLOY_RENDER.md`. In short: push this folder to GitHub, then in Render choose **New > Blueprint** and pick the repository (it reads `render.yaml`), or create a Web Service with
- Build: `pip install -r requirements.txt`
- Start: `gunicorn run:app --preload --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 120` (same as the Procfile)
- Environment: `SECRET_KEY`, `SESSION_COOKIE_SECURE=1`, `TRUST_PROXY=1`, `STAFF_OWNER_USERNAME`, `STAFF_OWNER_PASSWORD`, and optionally the email, Gemini and Maps keys.

**Data on Render's free plan is erased on every restart or deploy.** `LOAD_SAMPLE_DATA=1` refills demo data. Before real users, move to a paid plan with a disk (`DATA_DIR=/var/data`) and set `LOAD_SAMPLE_DATA=0`.

## Run the tests
```bash
python -m unittest discover -s tests -t .      # 183 tests
node tests/frontend_unit.mjs
```

## Project layout
```
backend/   app.py config.py database.py security.py audit.py common.py staff.py (staff roles and permissions)
           routes/    auth account community staff subscriptions assistant listings transactions payments disputes ai dashboard admin
           services/  transactions workflow delivery payments disputes quality evidence storage routing matching
                      moderation (strikes, suspensions) otp (codes + authenticator) mailer notifier faq pdfgen
           ai/        gemini_client.py prompts.py rules.py
frontend/  index.html login.html register.html reset.html staff.html legal.html app.html
           css/style.css (light + night)   js/ (app, deal, misc, account, staffui, i18n, prefs, chat, ...)   assets/
database/  schema.sql (v1.3 tables + automatic upgrade of older databases)   sample_data.sql
scripts/   init_db.py make_sample_data.py seed_demo.py make_api_docs.py retention.py
tests/     unittest suites (183 tests) + frontend_unit.mjs
documentation/  API.md DEPLOY_RENDER.md STAFF_GUIDE.md TEST_STATUS.md translations_rw.csv
render.yaml  Procfile  wsgi.py  .python-version  requirements.txt  requirements-dev.txt  .env.example  CHANGELOG.md
scripts/backup.py (database + evidence backup)  scripts/create_admin.py (staff account on a server)
```

## Limitations
Single-server SQLite; no SMS or USSD (see the technical report for the SMS plan); server-generated notification texts are in English; Kinyarwanda translations need review by a fluent speaker; legal documents need review by a lawyer in Rwanda before large-scale use; quality ranges are written by the deal parties, not taken from a Rwandan standard.

## Help and Kinyarwanda

- Every page has a **Help** button. It answers from `frontend/js/help-data.json`, also while Bwiyando AI sleeps. Harder questions go to Bwiyando AI at https://bwiyandai.onrender.com (written in the HTML pages as `data-ai`, and in `backend/app.py` in the security policy).
  Only the question is sent: no name, no account. "Contact the help desk" opens the page where a person answers.
- Red messages, error pages and the sign-in page have their own help buttons.
- `frontend/js/i18n.js` has about 385 more texts, with the messages of the server. The legal page keeps its Kinyarwanda summary, because it promises a full version only after a lawyer has read it.
