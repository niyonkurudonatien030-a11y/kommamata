# Changelog

## 1.7.2 - 27 December 2026
- **Real Android download**: with the file at `frontend/assets/AmataShield.apk`, Android phones get "Download for Android"
  on `/download.html` (direct link `/AmataShield.apk`). Without the file, or on other phones, the steps show as before.

## 1.7.1 - 27 December 2026
- Fixed: "Download the app" could do nothing visible after the install question was closed or accepted, or when scripts
  did not load. The buttons are now links to a new page, **`/download.html`**, which can also be shared.

## 1.7.0 - 27 December 2026 (ideas from Ingazi's specifications)
- **Alerts when AmataShield is closed** (Web Push, no paid service): a booking has 3 minutes, so it must reach a phone in
  a pocket. Booking alerts expire with the booking. The push service cannot read the words. New dependency
  `cryptography>=42`. The signing key is made once and kept in the database (or `VAPID_PRIVATE_KEY`).
- **Handover code**: when the milk leaves, the buyer sees four numbers and gives them to the carrier on receipt. Without
  the code the carrier must write why; the buyer is told and the history keeps it. Five wrong tries, then a wait.
- **My devices and "Protect my account"**: see and sign out devices; warning for a new device or a new payment method.
  Protect signs the others out, sets a new password, removes payment methods and listings added since the attack, and
  locks payment methods, phone, email and account closing for 24 hours. A password change or reset now signs other
  devices out (before 1.7 a stolen login kept working).
- **Milk alerts** (type, district, price, litres; five each), **saved listings** and **For you** (up to three, with reasons).
- **Comments and answers** under Inka posts (members only), with delete, report and staff hide.
- **Block a person**, both ways; existing deals and their chat continue.
- **Facts on profiles**: bookings answered in time, deliveries handed over with the code.
- **Two signatures for a permanent ban** and **an appeal reviewer who did not decide first**, when the team has two such
  people. A one-person team works as before, and the audit history records it.
- **Download my data** (JSON) without other people's details.
- **Download the app** button on the homepage, login, registration, community, Home and Me: one press where the browser
  allows it, otherwise the steps for that phone. It disappears inside the installed app.
- Gradient buttons; night theme repairs (alerts banner, open tab, header icons); 87 new Kinyarwanda drafts.
- Privacy Policy 1.3. `retention.py` also covers the new data.
- `POST /api/transactions/<id>/arrived` now takes `code` or `no_code_reason`.

## 1.6.0 hosting update - 23 December 2026 (own server, Oracle Cloud)
- `scripts/backup.py` now also saves identity documents (`private/`), community photos (`posts/`) and `secret.key`;
  checks database integrity; refuses a missing database; `BACKUP_DIR`, `BACKUP_KEEP_DAYS`, `BACKUP_ENV_FILE`.
- An `https://` `PUBLIC_URL` turns on HTTPS-only cookies.
- Messages no longer assume Render.
- New `deploy/oracle/`: install/update script, Nginx, systemd service, daily backup timer, restore script.
  One Gunicorn worker with 8 threads, so login limits are counted in one place.

## 1.6.0 - 4 December 2026 (Inka corner, hot deals on the homepage, daily tips)
- **Inka corner** (`/community.html` for everyone, `#/community` in the app): posts of six kinds - how I feel, my cow
  (photo), amazina y'inka, ibyivugo by'amahomvu, sayings and proverbs, milk and cow words. Posts are public: visitors
  see the author's first name, role and district only; members see the full name and profile. Likes, delete your own
  post, report a post (scam and harassment reports are URGENT for staff), staff with `moderate.warn` hide posts with a
  reason the author is told (audit logged). Ten posts a day per person. Tables `posts`, `post_likes`.
- Photos are re-encoded as JPEG (max 1600 px) with **Pillow**: hidden GPS location and camera details are removed and
  anything that is not a picture is refused. New dependency `Pillow>=10.0`; photos live in `DATA_DIR/posts`.
- Visitors get a **"Create an account / Log in" pop-up after scrolling past every two posts**, and when they try to
  like or book. It can always be closed ("Later").
- **Homepage hot deals**: live numbers (open offers, litres, lowest price, completed deals), up to 6 milk offers and 4
  buy requests with litres, price, quality range, district, role and Verified badge - never names, phones or exact
  places (`GET /api/public/home`). Community highlights and the tip of the day.
- **Daily "Did you know?" tips**: 26 tips (online safety and app features) in English and Kinyarwanda, one per day per
  user in the app only (never email), switch in Me > Settings (`users.daily_tips`, table `daily_tips_sent`).
- Privacy Policy 1.2 and Terms: public community posts, homepage deals, tips, retention of posts; Code of Conduct
  "Respect the Inka corner". Retention script deletes posts and photos with the account. Help chat answers about the
  Inka corner. 38 new Kinyarwanda draft labels. 9 new tests (`tests/test_v16_community.py`).

## 1.5.2 - 3 December 2026 (installable app and Android APK)
- `manifest.webmanifest` (name, colours, start page `/app.html`, shortcuts to Deals and Market) linked from every user
  page; maskable icons `icon_maskable_192.png` and `icon_maskable_512.png`.
- Service worker registered on every page (not only when phone alerts are switched on). It still never caches deals or
  data: it only shows a new bilingual "No internet / Nta murandasi" page (`offline.html`) when a page cannot load.
- `/.well-known/assetlinks.json` built from `ANDROID_PACKAGE_NAME` and `ANDROID_SHA256_FINGERPRINTS` (empty list until
  set), so the PWABuilder Android app opens full screen. `/api/health` shows `android_app`.
- Guide: `documentation/ANDROID_APK.md`. 5 new tests (`tests/test_v152_android.py`); Chrome reports no
  installability or manifest errors.

## 1.5.1 - 2 December 2026 (Privacy Policy 1.1, business details, how problems are reported and handled)
- Privacy Policy 1.1 (legal.html) written under Law N° 058/2021: who is responsible, the legal ground for each use of
  data, required and optional data, where data is stored (outside Rwanda) and the providers, automatic steps and the
  right to a human review, breach notice to NCSA within 48 hours, every right with the 30-day answer time and the
  complaint to NCSA, Kinyarwanda summary updated. Policy version 1.1 recorded at registration.
- Business and legal details (new table site_info): the owner fills them in Staff console > Business and legal
  details (business name, registration number, address, phone, email, WhatsApp, data protection officer, complaint
  officer, hosting region, email provider, NCSA and RICA numbers, effective date). Empty fields show
  "not yet published". Only the owner can change them (permission site.manage); each change is in the audit log.
  `GET /api/public/site-info` (public), `GET/POST /api/staff/site-info` (owner).
- New section "How to report a problem, and how we handle it" (legal.html#report): users report scams, threats,
  hacking and data problems to AmataShield first and immediately (Report button, Help > Feedback). AmataShield
  acknowledges within 72 hours, looks at scams and threats first, suspends and keeps the evidence, and reports crimes
  to the authorities (RIB, NCSA) itself and works with them. Only danger to life goes to the Police (112) first.
  Courts, NCSA (personal data) and RICA stay open if a user is not satisfied. The public list of government phone
  numbers was removed; staff have them in the staff guide. Scam and harassment reports reach staff as
  "URGENT - review today"; the report confirmation and the help chat answers say how we handle cases.
- A staff member opening a deal chat is now written to the audit log (DEAL_CHAT_VIEWED_BY_STAFF), once per opening.
  (Opening an identity document was already logged.)
- Terms of Use 1.1: operator contacts linked; what is shown before each deal; complaints about AmataShield acknowledged
  within 72 hours and answered within 15 days, with RICA and NCSA open only if the user is still not satisfied; removal of illegal content and
  reporting of crimes (Law 60/2018); 30 days' notice before the service stops; the milk Order of 2016 named in
  "Quality and safety"; governing laws named. Enforcement: sanctions are always decided by people; courts, RICA and
  NCSA stay open. Staff agreement: chat and document openings are recorded, same-day breach reporting, political
  neutrality and non-discrimination. "Who runs AmataShield": data protection officer and complaint officer added.
  Kinyarwanda summaries of the Terms and the Code of Conduct updated.
- Code of Conduct: "Be safe online" (no phishing, spam, stalking, indecent messages, rumours, impersonation) and
  "Keep the market neutral" (no political campaigning or contributions).

## 1.5.0 - 2 December 2026 (longer booking hold, deal chat, analytics)
- Booking hold: 3 minutes instead of 60 seconds (`BOOKING_HOLD_SECONDS` default 180). The countdown shows m:ss and
  blinks in the last 30 seconds; the notification says "Confirm within 3 minutes". `/api/health` shows the value.
  If Render > Environment still has BOOKING_HOLD_SECONDS=60 from an older setup, change it to 180 or delete it.
- Deal chat (new tables deal_messages and deal_chat_reads): seller, buyer and the hired driver/carrier can write;
  staff with deal access can read (not write); cooperative managers cannot read. Up to 1000 characters, 20 messages
  per minute per person per deal. Writing closes when a deal expires, is declined or cancelled, and 30 days after it
  is completed. Messages cannot be edited or deleted (database triggers); the retention script replaces their text
  with "[removed]" together with the rest of the deal's personal text. Unread counts in the deals list, on the deal
  page and on the dashboard; one notification per unread conversation (not one per message).
- My analytics (`GET /api/analytics?period=30|90|365|all`, `GET /api/analytics/export.csv`): money earned, waiting,
  paid and still to pay (from confirmed payments); milk sold and bought from accepted deliveries; value over time;
  deal outcomes and completion rate; pickup quality results; top 5 partners; 10 recent deals. Drivers: wages, jobs,
  litres carried, top customers. CSV cells that start with = + - @ are made safe for spreadsheets.
- Privacy Policy and Terms: chat messages added to the data list, sharing, retention and the records rule.
- Kinyarwanda: about 50 new interface texts (pilot draft, to be reviewed).

## 1.4.1 - 29 November 2026 (staff sign-in help)
- `/api/health` now shows `staff_owner`: "ok (1 staff account)", "not set ..." or "too weak ..." (no names or
  passwords are shown), so the owner can see why staff sign-in fails.
- Spaces copied by mistake around ADMIN_PASSWORD / STAFF_OWNER_PASSWORD in Render are ignored.
- `STAFF_OWNER_RESET=1` (recovery): at start the owner's password is set to STAFF_OWNER_PASSWORD again and the
  authenticator is reset. Remove it after signing in.

## 1.4.0 - 29 November 2026 (identity rules)
- One person or company, one account: an ID, passport, driving licence, RDB or RCA number already used by another
  account is refused at registration and at later uploads (spaces, dashes and capitals ignored). The exact same
  document file cannot be reused either. A number becomes free again only when its account was deleted by its owner.
- A banned or suspended person cannot open a new account with the same document (code ID_BLOCKED); they are told
  to use the appeal on the login page.
- Document numbers are now required for RDB registrations and RCA certificates too (not only personal IDs).
- Change phone number without a new account: password + a code that support sends by WhatsApp to the NEW number.
  Account id, deals, ratings, strikes and documents stay. Staff see requests in "WhatsApp codes".
- "Contact the team" form on the login page for people who cannot log in (banned, suspended, lost phone, ID used by
  someone else): complaint, claim or other; no login; 3 messages per hour per connection; robot trap field.
- Database upgrade: otp_codes accepts the new "phone_change" purpose (older databases are copied safely).
- Fix (found while testing 1.4): since 1.3, the sheet showing a WhatsApp reset code closed immediately because sheets
  were closed on every screen refresh; now they close only when the page changes.

## 1.3.0 - 29 November 2026
Automatic email
- Emails are saved in an outbox with the change that caused them and sent by a background sender with retries
  (1, 5, 15, 60 minutes). Providers: Brevo HTTPS API (works on Render's free plan), Resend, or SMTP.
- HTML emails with an "Open in AmataShield" button; email text erased after sending; records deleted after 30 days.
- Staff receive emails for new documents, reports, appeals, feedback and reset requests (when they have an email).
- Staff console > Automatic email: provider status, last 30 emails, test email, retry failed emails.
Help assistant training
- Staff console > Train the help assistant: questions and answers in English and Kinyarwanda, keywords, test box,
  hide/edit/delete, audit history. Trained answers come before the built-in FAQ and are Gemini's only facts.
- Questions nobody could answer are listed (masked, without identity, kept 90 days) so staff can answer them.
Alerts
- "Turn on alerts" asks the browser's permission; a loud alert sound and a phone notification (service worker) for
  new notifications while the site is open; vibration; settings card with test sound and sound on/off.
Accounts
- Log in with phone number OR confirmed email. "Continue with Google" (GOOGLE_CLIENT_ID): links by Google account or
  confirmed email, or finishes registration with phone, role and document; password optional for Google accounts.
- Registration requires an identity document (farmers / personal) or legal documents (companies / cooperatives).
- Posting milk, a buy request or booking requires a payment method (MoMo Pay code, MoMo wallet or bank account) and a
  document that was not refused. The home page shows a "Finish your account" checklist.
- A confirmed email can belong to only one account. A visible "Staff sign-in" link next to the three dots.
Other
- Sheets close when you change page; Referrer-Policy strict-origin-when-cross-origin (needed by Google sign-in);
  CSP allows only Google's sign-in script and frame.

## 1.2.0 - 29 November 2026 (owner's handwritten change list)
Accounts and security
- Password reset by email code or WhatsApp-assisted code; email verification; notifications by email.
- Settings: language (English/Kinyarwanda), theme (light/night), email notifications, change password.
- Deactivate (log in again to reactivate) or delete the account (no open deals; retention rules apply).
- Hidden staff sign-in (three dots): name + 12-character strong password + authenticator-app or email code.
- Staff roles: owner, IT admin, operations (support), dispute reviewer / lawyer, external legal adviser.
- Owner account can be created from Render environment variables (no shell needed).
Trust and community
- Follow users; notification when they post a listing. Public profiles with ratings and comments.
- Feedback after a deal (rate buyer, seller, driver); website rating, bug reports, ideas, complaints, claims.
- Reports (fake user, scam, fake listing, booked milk sold elsewhere, harassment); strikes; 3 strikes = ban.
- Suspended users see which document they did not follow and can appeal; appeals reviewed by staff.
- Verification documents: ID number + photo for personal users; legal operation documents for companies/cooperatives.
Deals
- Delete a one-sided deal from your list. Export a deal as PDF or PNG. Clear "book part / offer up to" wording.
Content
- Kinyarwanda interface for all buttons and labels. Help chat (FAQ in English and Kinyarwanda, Gemini fallback).
- Legal pages: Privacy Policy v1.0 (29 Nov 2026) with retention 3 months / 1 year / 10 days, Terms, Code of
  Conduct, role agreements (5.3.5 and 5.3.6 kept, 5.4.3 removed, 5.8 discipline for students and volunteers),
  enforcement (follow-up time depends on the case), cookies page, who runs AmataShield.
- Pilot subscriptions with manual proof of payment accepted by staff.
Later switches (built, off): profile photos (PROFILE_PHOTOS_ENABLED), retention script (RETENTION_ENABLED).
Fixes
- Demo listing links (IDs like L-DEMO0003) now open; `.env` comments no longer become values.
Deployment
- render.yaml blueprint, gunicorn, proxy-aware login throttling, demo data on an empty disk (LOAD_SAMPLE_DATA).

## 1.2.0-r2 - 29 November 2026 (merged with the deployed version)
- Kept the hosting features of the deployed version: Procfile, wsgi.py, .python-version, DEMO_DATA, ADMIN_PHONE /
  ADMIN_PASSWORD (now the owner staff account "admin"), health page with storage mode, HSTS, tolerance for folders
  uploaded to the repository root, scripts/backup.py; create_admin.py now creates staff accounts.
- Staff with a temporary password are blocked from all staff tools until they change it.
- 104 automated tests (11 deployment tests added).

## 1.1.0 - 22 November 2026
Google Maps trip timing and personal pace; 62 automated tests.
