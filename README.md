# SENTINEL

[![CI](https://github.com/praha2008/SENTINEL/actions/workflows/ci.yml/badge.svg)](https://github.com/praha2008/SENTINEL/actions/workflows/ci.yml) [![Release](https://img.shields.io/github/v/release/praha2008/SENTINEL)](../../releases/latest) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**A personal expense tracker that lives entirely on your Android phone, like a notepad for your money.**
When your bank's SMS arrives it asks *"You spent ₹300 at Geetham, right?"*, keeps your own monthly
limit, tracks who owes whom, and lets you scan a UPI QR to see *"you'll still have ₹2,600"* before
paying in GPay or Navi. No account, no server, and no internet permission.

Kotlin · Jetpack Compose · Room · WorkManager · CameraX + ZXing · 64 automated tests

**Install:** download the APK from the [latest release](../../releases/latest) and follow [docs/INSTALL_ANDROID.md](docs/INSTALL_ANDROID.md).

![SENTINEL on a phone](docs/screenshots/android/showcase.png)

## Why I built this

Every month I had the same question: where did my money go? I pay with GPay, receive money on
Navi, and my bank sends its own SMS, so my spending is spread across three apps and none of them
tells me how much I have left for the month. When I split a bill with friends, I lose track of
who paid me back. SENTINEL puts all of it in one place on the phone: every payment in or out,
from any app, checked with a quick Yes / No, counted against my own monthly limit, with friends'
debts tracked until they're settled and a home-screen widget that shows what's left.

## What it does

| | |
|---|---|
| **Asks before it adds** | When your bank's SMS (or a GPay / Navi / PhonePe alert) arrives, SENTINEL shows *"You spent ₹300 at Geetham, right?"* or *"You received ₹20 from Rahul, right?"* with **Yes / No / Edit**. Yes adds it and tells you what's left. No removes it. |
| **Never misses one** | It doesn't need to run all day: Android wakes it for each new notification, and (opt-in) it re-checks the last 3 days of bank SMS every time you open it and every hour, never from before install, and never asks about an SMS you already answered. |
| **Hourly update** | A quiet notification every hour from 8 am to 10 pm: "₹2,140 left to spend · ₹164 a day for 13 days". No sound, nothing at night, can be turned off. |
| **Home-screen widget** | "Can spend in November ₹2,140". Starts again on the 1st; add it from Settings or the launcher's widget list. |
| **Money in counts too** | Give ₹30, get ₹20 back from someone: ₹2,990 of ₹3,000 left. Your allowance or salary itself doesn't raise the limit. |
| **Your own limit** | Everyone sets their own monthly limit and the day their month restarts (allowance or salary day). Home shows what's left, a safe amount for today, and whether you're spending faster than planned. |
| **Full control** | Add, edit and delete any record: amount, type, payee, category, date, note, who it was for. Rename a payee once (*"call this UPI id Geetham"*) and later payments use that name. |
| **Friends & splits** | Split a bill equally, record "a friend paid for me", lend, borrow, settle up. SENTINEL reminds you every few days about money you owe or are owed, and mentions it when you spend (*"And you already owe Rahul ₹200."*). |
| **Scan & Pay** | Scan any UPI QR (or pick a friend, type a UPI id or a mobile number), enter the amount and see *"You'll still have ₹2,600"* before paying. Then it opens GPay, Navi or any UPI app with everything filled in. For a mobile number it opens the payment as `number@upi` (the app shows whose number it is before the PIN), with a copy-the-number fallback. SENTINEL never moves money itself. |
| **Backup & reset** | Save a backup file anywhere (Drive, WhatsApp to yourself), restore it on a new phone, or reset everything. |
| **Two looks** | *Spider*: dark with red and blue, an animated web, and a small web that shoots open wherever you touch. *JARVIS*: navy and cyan HUD rings. |

## Screenshots

| Home | Spends | Scan & Pay | Friend |
|---|---|---|---|
| ![Home](docs/screenshots/android/02-home.png) | ![Spends](docs/screenshots/android/03-spends.png) | ![Scan & Pay](docs/screenshots/android/08-scan-pay.png) | ![Friend](docs/screenshots/android/06-friend.png) |

| Pay a number | Edit a record | Settings | JARVIS theme |
|---|---|---|---|
| ![Pay a mobile number](docs/screenshots/android/08b-pay-mobile.png) | ![Edit](docs/screenshots/android/04-edit.png) | ![Settings](docs/screenshots/android/09-settings.png) | ![JARVIS](docs/screenshots/android/10-home-jarvis.png) |

## Privacy

- **No `INTERNET` permission.** The app can't send your data anywhere. (Android's own phone backup may include it if you've turned that on.)
- **No accessibility service.** Live capture uses the notifications your SMS app already shows, after you turn on *Notification access*. `READ_SMS` is used only if you turn on the inbox check, and then only messages from bank-style senders are read.
- Only bank-style senders (`AD-INDBNK`, `VM-SBIUPI`, ...) and known payment apps are looked at. Chats, OTPs and offers are dropped before parsing. **Message text is never stored**, only a fingerprint so the same message isn't counted twice.

## How capture works

```
SMS app / GPay notification
        │  (Notification access)
        ▼
CaptureListener ── CapturePolicy: payment app or bank sender? not OTP / promo?
        ▼
SmsParser (deterministic regex templates per bank + generic fallback)
        ▼
Capture.process: same payment already recorded? (reference no., or amount + time + payee)
        │         remembered payee name? learned category?
        ▼
Room database (unconfirmed)  ──►  "You spent ₹300 at Geetham, right?"  [Yes] [No] [Edit]
```

Banks with dedicated templates: Indian Bank, SBI, HDFC, ICICI, Axis, Kotak, plus Google Pay and
PhonePe alerts; other banks go through the generic rules. Unanswered payments still count
toward the month, so the budget is never more optimistic than reality.

## How the money is counted

- Only **spending** counts against your limit: your share of a bill, minus refunds, minus money people sent you.
- Your allowance / salary doesn't add to the limit (the limit already plans for it). A credit of at least half your limit, or one that says "salary" / "stipend", is treated as allowance; you can change any record.
- Paying a friend back, lending, borrowing and moving money between your own accounts are not spending, so nothing is double counted.
- *Left this month* = the smaller of (limit − spent) and, if you entered your balance, (money in account − emergency reserve − what you owe friends).

## Design decisions

1. **Offline by design.** No server and no `INTERNET` permission: the simplest way to keep bank
   data private is to never be able to send it.
2. **Exact money.** Amounts are integer paise (`Paise` value class), never floating point.
3. **Deterministic parsing.** Regex templates per bank plus a validated generic fallback. Every
   number on screen can be traced back to a record; no AI model invents figures.
4. **One definition of "spending".** `Ledger.spendOf` decides how every kind of record counts,
   so splits, loans, refunds and money received are never double counted.
5. **Ask, don't assume.** Captured payments are added unconfirmed and the user answers Yes / No.
   Unanswered ones still count, so the budget is never more optimistic than reality.
6. **Idempotent capture.** A fingerprint of each message plus reference / amount-and-time
   matching means a re-posted notification, the bank SMS and the GPay alert for the same
   payment are recorded once.
7. **Works without running all day.** Android wakes the notification listener for each new
   message; an opt-in inbox check catches anything missed when the app opens and hourly.
8. **Pure core, thin Android layer.** All the logic lives in a plain Kotlin module tested on the
   JVM in seconds; the Android module is storage, notifications and UI.

## Project layout

```
android/
  core/   pure Kotlin, no Android: money (exact paise), SMS parser, capture & dedupe,
          ledger, budget engine, guide (nudges / pay check / reminders), UPI links, backup
  app/    Android: Room database, notification listener, notifications + Yes/No receiver,
          WorkManager reminders, Jetpack Compose UI, CameraX + ZXing QR scanner
```

## Build

Requirements: JDK 17+, Android SDK 35 (Android Studio sets this up).

```bash
cd android
./gradlew :core:test                # 48 pure-Kotlin tests, no Android needed
./gradlew :app:testDebugUnitTest    # 16 Robolectric tests: database, SMS → notification → Yes/No, every screen
./gradlew :app:assembleDebug        # app/build/outputs/apk/debug/app-debug.apk
./gradlew :app:assembleRelease      # signed with your key if keystore.properties exists
```

To sign releases, put your keystore and a `keystore.properties` (storeFile, storePassword,
keyAlias, keyPassword) in `android/`. Both are git-ignored. Without them the release build is
signed with the debug key.

`ScreensTest` drives the real UI on a simulated 412×915 dp phone and writes the screenshots in
[`docs/screenshots/android`](docs/screenshots/android).

## Tests

| Suite | What it checks |
|---|---|
| `SmsParserTest` | Real-format messages from 8 banks / apps (anonymised): amount, direction, payee, reference |
| `CapturePolicyTest` | Bank senders vs. contacts, OTP / promo / balance-only rejection |
| `CoreLogicTest` | Paise maths, ledger, splits, budget periods, safe-to-spend, pay check (the ₹3,000 example), nudges, reminders, capture & dedupe, UPI QR parsing, backup |
| `RepositoryTest` | Room: capture → question, re-posted / GPay duplicate ignored, payee rename remembered, settle-up, backup round trip, reset |
| `CaptureFlowTest` | A bank SMS notification goes through the real listener → "You spent ₹300 at Hotel Geetham, right?" with Yes / No / Edit → Yes confirms and shows "₹2,700 left of ₹3,000…"; No deletes; chats and OTPs are ignored; friend reminders |
| `ScreensTest` | Every screen renders with real data, including Scan & Pay's "You'll still have" |

## Limitations

- UPI apps decide whether to accept a payment opened from another app. If one refuses, scan the QR in that app; SENTINEL still catches the bank SMS.
- Google Play Protect blocks installing, from outside the Play Store, any app that asks for SMS or notification access (India's enhanced fraud protection). Install steps are in [INSTALL_ANDROID.md](docs/INSTALL_ANDROID.md); the lasting fix is publishing on the Play Store.
- Some phone makers (OnePlus, Xiaomi, Oppo, Vivo, Realme) stop background apps aggressively. Set *Battery → SENTINEL → Don't optimise* so capture keeps working.
- A bank whose SMS format isn't recognised is simply not captured; add those spends by hand (and share the format, with numbers removed, so a template can be added).

## License

MIT. See [LICENSE](LICENSE).
