# Installing SENTINEL on your phone

SENTINEL is shared as an APK file (not from the Play Store). It takes about two minutes.

1. **Get the file.** Open the WhatsApp message with the `SENTINEL-….apk` file and tap it to download.
2. **Open it.** Tap the downloaded file. Android will say it can't install apps from this source.
   Tap **Settings**, turn on **Allow from this source** for WhatsApp (or your Files app), then go back.
3. **Install.** Tap **Install**.
   - If Play Protect *warns* ("unrecognised developer"): tap **More details → Install anyway**.
   - If Play Protect *blocks* it ("blocked to protect your device" / "app can request access to
     sensitive data"): in India, Google blocks every app from outside the Play Store that asks for
     SMS or notification access, whoever made it. The app can't switch this off itself. To install:
     open **Play Store → your profile picture → Play Protect → ⚙ (top right) → turn off
     "Scan apps with Play Protect"**, install SENTINEL, then **turn it back on**. SENTINEL keeps working.
4. **Set up.** Open SENTINEL, enter your name, bank and monthly limit.
5. **Allow two things:**
   - **Notification access**: tap *Open*, find **SENTINEL**, turn it on. This lets it see bank SMS
     and GPay / Navi alerts. It cannot read your other SMS, and it has no internet access.
     If Android says **"App was denied access"** / **"Restricted setting"** (normal for apps not from
     the Play Store): tap Close, open Settings → Apps → SENTINEL, tap **⋮** (top right) →
     **Allow restricted settings**, confirm, then turn notification access on again.
   - **Show notifications** (Android 13+): tap *Allow*, so it can ask "You spent ₹X, right?".
   - **Check SMS inbox** (recommended): tap *Allow*. Each time you open SENTINEL (and every hour)
     it reads **bank** SMS from the last 3 days (never from before you installed it) and asks about
     any payment it missed, so it works even if the phone stopped it in the background. Once you
     answer Yes or No, it never asks about that SMS again. Same "restricted settings" fix applies
     if Android blocks it.
6. **OnePlus, Xiaomi, Oppo, Realme, Vivo:** Settings → Apps → SENTINEL → Battery →
   **Don't optimise** (or *Allow background activity*). Otherwise the phone may stop it.
7. **Widget (optional):** SENTINEL → Settings → *Add widget to home screen*, or long-press the
   home screen → Widgets → SENTINEL. It shows how much you can still spend this month and starts
   again on the 1st. The hourly "₹X left to spend" update can be turned off in Settings.
8. **Check it works:** SENTINEL → Settings → *Test with a sample bank SMS*. A question should pop
   up. Tap **No** to remove the test.

## Updating

Install the new APK over the old one. Your data stays. (Updates must come from the same person,
because each build is signed with the same key.)

## Moving to a new phone

SENTINEL → Settings → **Save backup**, send the file to yourself, install SENTINEL on the new
phone and choose **Restore a backup** on the first screen.
