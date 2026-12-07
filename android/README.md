# AK Healthcare Android app (Google Play, Samsung Galaxy Store)

A Trusted Web Activity made with Bubblewrap 1.28.1. The app opens https://akhealthcare.site full screen, and Android
shows the site's notifications. The website does all the work, so a new app upload is only needed to change the
icon, name, colours, shortcuts or Android version.

- Package `site.akhealthcare.app`. minSdk 24 (Android 7). Target and compile SDK 36: Google Play requires this for new apps from 31 Aug 2026.
- `twa-manifest.json` is the source of truth. `build.gradle` uses Google's Maven Central mirror, because repo1.maven.org rate-limits.
- If a phone has no Chrome, the app falls back to Custom Tabs in the phone's own browser.
- The site proves it owns the app with `/.well-known/assetlinks.json` (`ANDROID_CERTS` in `ak_app.py`).

## Build
```
export ANDROID_HOME=<sdk with platforms;android-36 and build-tools;36.0.0>
./gradlew bundleRelease assembleRelease
jarsigner -sigalg SHA256withRSA -digestalg SHA-256 -keystore ak-upload.jks app/build/outputs/bundle/release/app-release.aab ak-upload
```
For every new upload, raise `appVersionCode`/`appVersionName` in both `twa-manifest.json` and `app/build.gradle`.

**The upload key (`ak-upload.jks`) and its password never go in this repo.** The owner keeps them. Google Play App
Signing holds the real signing key, so a lost upload key can be reset in Play Console.
