# SENTINEL

[![CI](https://github.com/praha2008/SENTINEL/actions/workflows/ci.yml/badge.svg)](https://github.com/praha2008/SENTINEL/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/praha2008/SENTINEL)](https://github.com/praha2008/SENTINEL/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Platform](https://img.shields.io/badge/platform-Android%208.0%2B-3DDC84)

**An offline personal expense tracker for Android that turns bank SMS and UPI alerts into a
monthly budget.**

When a payment is detected, SENTINEL asks *"You spent ₹300 at Geetham, right?"*. One tap records
it against your own monthly limit. It also tracks money shared with friends and shows the effect of
a payment before you make it. All data stays on the device: no account, no server and no
`INTERNET` permission.

**[Download the latest APK](https://github.com/praha2008/SENTINEL/releases/latest)** ·
**[Installation guide](docs/INSTALL_ANDROID.md)**

![SENTINEL screenshots](docs/screenshots/android/showcase.png)

## Motivation

UPI payments in India are spread across several apps. A typical student pays with one app,
receives money in another, and gets separate SMS from the bank. None of these sources answers the
simple question *"how much can I still spend this month?"*. Shared expenses make it harder still:
after splitting a bill it is easy to lose track of who has paid back.

SENTINEL brings every payment, from any app, into one ledger on the phone. It confirms each
payment with a single tap, measures spending against a personal limit and keeps friends' balances
until they are settled.

## Features

| Feature | Description |
|---|---|
| **Automatic capture** | Detects debits and credits from bank SMS and Google Pay, PhonePe and Navi notifications, then asks for confirmation with **Yes / No / Edit**. |
| **Reliable catch-up** | Does not need to run continuously. An optional inbox check reviews the last 3 days of bank SMS when the app opens and every hour, never looks at messages from before installation, and never asks about the same message twice. |
| **Personal monthly limit** | Each user sets a limit and the day the month starts. The home screen shows the amount left, a safe amount for today and whether spending is ahead of plan. |
| **Money received** | Money received from others offsets spending. For example, spending ₹30 and receiving ₹20 on a ₹3,000 limit leaves ₹2,990. Salary or allowance does not raise the limit. |
| **Friends and splits** | Equal splits, bills paid by a friend, loans and settlements. Configurable reminders continue until a balance is settled, and spending nudges mention outstanding debts. |
| **Scan & Pay** | Scan a UPI QR code, enter a UPI ID or a mobile number, and see the remaining budget before paying. Payment is handed off to the installed UPI app; SENTINEL never moves money itself. |
| **Home-screen widget** | Shows the amount left for the current month and resets at the start of each cycle. |
| **Hourly summary** | An optional silent notification between 8 am and 10 pm with the amount left and the daily allowance. |
| **Full control** | Add, edit and delete any record. Renaming a payee once applies to its future payments, and category corrections are learned. |
| **Backup and reset** | Export to a file, restore on a new phone, or erase all data. |
| **Themes** | *Spider*, with animated webs that respond to touch, and *JARVIS*, a HUD-style dark theme. |

## Screenshots

| Home | Spends | Scan & Pay | Friend |
|---|---|---|---|
| ![Home](docs/screenshots/android/02-home.png) | ![Spends](docs/screenshots/android/03-spends.png) | ![Scan & Pay](docs/screenshots/android/08-scan-pay.png) | ![Friend](docs/screenshots/android/06-friend.png) |

| Pay a mobile number | Edit a record | Settings | JARVIS theme |
|---|---|---|---|
| ![Pay a mobile number](docs/screenshots/android/08b-pay-mobile.png) | ![Edit](docs/screenshots/android/04-edit.png) | ![Settings](docs/screenshots/android/09-settings.png) | ![JARVIS](docs/screenshots/android/10-home-jarvis.png) |

## Installation

Download the APK from [Releases](https://github.com/praha2008/SENTINEL/releases/latest) and follow
the [installation guide](docs/INSTALL_ANDROID.md). It covers Play Protect, permissions, battery
settings, updates and backups.

## Privacy

- **No network access.** The app does not request the `INTERNET` permission and cannot send data
  anywhere.
- **Minimal message access.** Only messages from bank-style senders (for example `AD-INDBNK`) and
  known payment apps are examined. Personal chats, OTPs and promotional messages are discarded
  before parsing.
- **No message storage.** Message text is never stored. A one-way fingerprint is kept so the same
  message is not processed twice.
- **Opt-in SMS access.** `READ_SMS` is used only when the inbox check is enabled. No accessibility
  service is used.

## How it works

```
Bank SMS / payment-app notification
        │  NotificationListenerService (live) or SMS inbox check (catch-up)
        ▼
CapturePolicy ── bank sender or payment app? not an OTP or promotion?
        ▼
SmsParser ── per-bank templates with a validated generic fallback
        ▼
Capture ── duplicate? (reference number, or amount + time + payee)
        │   known payee name? learned category? friend who owes money?
        ▼
Room database (unconfirmed)  ──►  "You spent ₹300 at Geetham, right?"  [Yes] [No] [Edit]
```

Dedicated templates cover Indian Bank, SBI, HDFC, ICICI, Axis and Kotak, plus Google Pay, PhonePe
and Navi alerts. Other banks are handled by the generic rules. Unconfirmed payments still count
toward the month, so the budget is never more optimistic than reality.

### Money model

- Only spending counts against the limit: the user's share of each bill, minus refunds and money
  received from others.
- Repayments, loans and transfers between the user's own accounts are not spending, so nothing is
  counted twice.
- Salary or allowance does not increase the limit. A credit of at least half the limit, or one
  marked as salary or stipend, is classified as allowance and can be changed by the user.
- *Left this month* is the smaller of (limit − spent) and, if a balance was entered,
  (balance − emergency reserve − amounts owed to friends).

## Design decisions

1. **Offline by design.** Without a server or network permission, bank data cannot leave the device.
2. **Exact money.** Amounts are stored as integer paise in a `Paise` value class, never as floating point.
3. **Deterministic parsing.** Every figure is derived from regex templates and stored records; no
   machine-learning model produces numbers.
4. **Single definition of spending.** `Ledger.spendOf` defines how each kind of record counts, so
   splits, loans, refunds and money received are handled consistently.
5. **Confirm, don't assume.** Captured payments are recorded as unconfirmed until the user
   answers, but still count toward the budget in the meantime.
6. **Idempotent capture.** Message fingerprints and reference or amount-and-time matching ensure a
   payment reported by both the bank SMS and the UPI app is recorded once.
7. **Battery-friendly reliability.** Android wakes the notification listener for each message; an
   hourly WorkManager job and the inbox check cover anything missed.
8. **Pure core, thin platform layer.** All business logic lives in a plain Kotlin module that is
   tested on the JVM; the Android module handles storage, notifications and UI.

## Architecture

```
android/
  core/   Pure Kotlin (no Android dependencies): money, SMS parser, capture and
          de-duplication, ledger, budget engine, guidance (nudges, pay check,
          reminders), UPI links, backup format
  app/    Android: Room database, notification listener, SMS inbox check,
          notifications and actions, WorkManager jobs, home-screen widget,
          Jetpack Compose UI, CameraX + ZXing QR scanner
```

**Stack:** Kotlin, Jetpack Compose (Material 3), Room, WorkManager, CameraX, ZXing, Robolectric,
GitHub Actions.

## Building from source

Requirements: JDK 17 or later and Android SDK 35 (installed automatically by Android Studio).

```bash
cd android
./gradlew :core:test                # unit tests for the business logic (JVM only)
./gradlew :app:testDebugUnitTest    # Robolectric tests for the Android layer
./gradlew :app:assembleDebug        # debug APK in app/build/outputs/apk/debug/
./gradlew :app:assembleRelease      # release APK, signed if keystore.properties is present
```

To sign release builds, place a keystore and a `keystore.properties` file (`storeFile`,
`storePassword`, `keyAlias`, `keyPassword`) in `android/`. Both are excluded by `.gitignore`.

## Testing

64 automated tests run on every push via GitHub Actions.

| Suite | Coverage |
|---|---|
| `SmsParserTest` | Real message formats from banks and payment apps (anonymised): amount, direction, payee, reference |
| `CapturePolicyTest` | Bank senders versus personal contacts; rejection of OTPs, promotions and balance-only messages |
| `CoreLogicTest` | Money arithmetic, ledger, splits, budget periods, safe-to-spend, pay check, nudges, reminders, capture and de-duplication, UPI links, backup, hourly summary |
| `RepositoryTest` | Room persistence: capture, duplicates, payee renaming, settlements, money received, backup round trip, reset |
| `CaptureFlowTest` | End to end on Robolectric: notification → listener → confirmation with Yes / No / Edit; inbox check limits; hourly summary; widget content; friend reminders |
| `ScreensTest` | Renders every screen with sample data and writes the screenshots in [`docs/screenshots/android`](docs/screenshots/android) |

## Limitations

- UPI apps decide whether to accept payments started from another app. If one refuses, scan the
  QR code inside the UPI app; SENTINEL still records the payment from the bank SMS.
- There is no public UPI link format for mobile numbers. Scan & Pay uses the number's `@upi`
  address, so the UPI app shows the registered name before payment. If the number is not
  registered, it falls back to copying the number into the UPI app.
- Play Protect may block installation outside the Play Store for apps that request SMS or
  notification access. See the [installation guide](docs/INSTALL_ANDROID.md#google-play-protect).
- Messages from banks without a matching format are not captured and can be added manually.

## Roadmap

See [docs/ROADMAP.md](docs/ROADMAP.md).

## Contributing

Issues and pull requests are welcome. To add support for a bank, open an issue with sample
messages, with account numbers, references and names removed.

## License

Released under the [MIT License](LICENSE).
