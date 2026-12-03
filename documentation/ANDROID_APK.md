# Making the AmataShield Android app (APK) - version 1.5.2

AmataShield becomes an Android app with **PWABuilder** (pwabuilder.com, free). The app is a "Trusted Web Activity": a
real Android app with your icon and name that shows your Render site full screen. You do not write Android code, and
every update you push to Render appears in the app at once (no new APK needed for normal changes).

What 1.5.2 added so this works: `manifest.webmanifest` (name, colours, icons), maskable icons, a service worker on every
page with a "No internet" page, and `/.well-known/assetlinks.json` (proves the app and the site belong together).

## 1. Deploy 1.5.2 first
Push the contents of the `amatashield/` folder of `AmataShield_v1.5.2_deploy.zip` to your GitHub repository (same way as
before). When Render shows Live, open `https://nizidukamirwe.onrender.com/api/health`: `"version": "1.5.2"` and
`"android_app": "not linked"` (normal for now).

## 2. Make the package in PWABuilder
1. Open **pwabuilder.com**, type `https://nizidukamirwe.onrender.com/app.html` and press **Start**.
   (Open your site once in a browser first, so Render is awake.)
2. PWABuilder shows a report (manifest, service worker). It should have no red errors. Press **Package for stores**.
3. Choose **Android** > **Generate Package** (or **Options**). Check:
   - **Package ID**: e.g. `com.nizidukamirwe.amatashield` (small letters and dots; you can never change it later)
   - **App name** `AmataShield`, **Launcher name** `AmataShield`
   - **Version** `1.0.0`, **Version code** `1`
   - **Signing key**: **Create new** (fill your name and organisation; PWABuilder makes the passwords)
4. Download the zip. Inside you find:
   - `*.apk` - the app to install on phones now
   - `*.aab` - the file for the Google Play Store (later)
   - `signing.keystore` and `signing-key-info.txt` - **your signing key and its passwords**
   - `assetlinks.json` - the link file for your site
   - a readme with next steps

**Keep `signing.keystore` and `signing-key-info.txt` safe** (two copies: computer and USB or Google Drive). Without them
you can never publish an update of the same app. Never put them in GitHub or in a zip you send to anyone.

## 3. Link the app and the site (removes the browser bar)
1. Open `assetlinks.json` from the PWABuilder zip with Notepad. It contains `"package_name": "..."` and
   `"sha256_cert_fingerprints": ["AA:BB:..."]`.
2. Render > your service > **Environment** > add:
   - `ANDROID_PACKAGE_NAME` = the package name (e.g. `com.nizidukamirwe.amatashield`)
   - `ANDROID_SHA256_FINGERPRINTS` = the long fingerprint (with the colons). Several? Separate them with commas.
3. Save. When Live, open `https://nizidukamirwe.onrender.com/.well-known/assetlinks.json`: it shows your package
   name and fingerprint. `/api/health` now shows `"android_app": "linked: ..."`.
These two values are not secrets, but they live in Render like every other setting, so a redeploy never loses them.

## 4. Install on your phone
1. Send the `.apk` to your phone (USB cable, Google Drive or WhatsApp to yourself).
2. Tap it. Android asks to allow installing from that app ("Install unknown apps") - allow it once.
3. Open **AmataShield** from the home screen. It opens full screen with your green splash colour. If you still see a
   small browser bar at the top, the link in step 3 is not right yet: check the package name and fingerprint, then
   close the app fully and open it again (Android checks the link at install or first start, so reinstalling helps).
You can share the same APK with testers. Each phone must allow "Install unknown apps" once.

## 5. Google Play Store (later, when ready)
- Create a Google Play Console developer account (one-time fee of 25 US dollars, identity check).
- A **personal** account created after 13 November 2023 must run a **closed test with at least 12 testers for 14 days
  in a row** before it may publish to everyone. An **organisation** account (a registered company, needs a D-U-N-S
  number) does not have that rule.
- Upload the `.aab`. Google Play signs the app with its own key: copy the extra fingerprint from Play Console >
  **Test and release > Setup > App signing** (or App integrity) and add it to `ANDROID_SHA256_FINGERPRINTS`, after a
  comma. Without it, users who install from the Play Store see a browser bar.
- You need the privacy policy address: `https://nizidukamirwe.onrender.com/legal.html#privacy`.

## 6. Updating
- Normal changes (pages, features, texts): push to GitHub as usual. The app shows them next time it opens.
- A new APK is only needed to change the app name, icon, package settings, or for a Play Store release. Then go back to
  PWABuilder, raise **Version code** (2, 3, ...) and use **Use mine / existing key** with your saved `signing.keystore`.

## Notes
- The app needs internet; without it, it shows the "No internet / Nta murandasi" page.
- Camera, location and notifications ask for permission the first time, like in Chrome.
- Free Render plan: the first opening after a quiet time takes about 50 seconds (the server wakes up), and data is
  erased on restart. For real users, use a paid instance with a disk.
