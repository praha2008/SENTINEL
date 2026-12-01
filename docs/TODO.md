# Progress & roadmap

Legend: ✅ done and tested · 🟡 done, partly verified · ⬜ not started

## Delivered

| Area | Status | Evidence |
|---|---|---|
| SMS parser (Indian Bank, SBI, HDFC, ICICI, Axis, Kotak, GPay, PhonePe, Navi + generic), debits and credits | ✅ | `SmsParserTest`, `CapturePolicyTest` |
| Capture, dedupe, payee-name memory, learned categories | ✅ | `CoreLogicTest`, `RepositoryTest` |
| "You spent ₹X, right?" Yes / No / Edit notifications | ✅ | `CaptureFlowTest` (real listener → notification → receiver) |
| Opt-in inbox check (last 3 days, never before install, never asks twice) | ✅ | `CaptureFlowTest` with a fake SMS provider |
| Budget engine: own limit, cycle day, safe today, pace, money received | ✅ | `CoreLogicTest` |
| Friends, splits, debts, reminders, nudges that mention debts | ✅ | `CoreLogicTest`, `CaptureFlowTest` |
| Scan & Pay (UPI QR, UPI id, mobile number) with "you'll still have" | ✅ | `CoreLogicTest`, `ScreensTest` |
| Hourly update notification and home-screen widget | ✅ | `CaptureFlowTest` |
| Backup / restore / reset all | ✅ | `RepositoryTest` |
| Spider and JARVIS themes, every screen rendered | ✅ | `ScreensTest` writes `docs/screenshots/android` |
| Signed release APK, R8 minified | ✅ | `apksigner verify` |
| Real phone (OnePlus) with real bank SMS | 🟡 | in use by the author; automated tests run on Robolectric |

## Next steps

1. ⬜ Publish on the Play Store (removes the Play Protect install warning for SMS apps).
2. ⬜ More bank templates (Canara, Bank of Baroda, PNB, Union, Yes Bank) from anonymised samples.
3. ⬜ Monthly report screen with a category chart.
4. ⬜ Optional app lock (fingerprint).
