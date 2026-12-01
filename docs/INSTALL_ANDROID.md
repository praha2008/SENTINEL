# Installation guide

SENTINEL is distributed as a signed APK through [GitHub Releases](https://github.com/praha2008/SENTINEL/releases/latest).
It is not yet available on the Google Play Store.

## Requirements

- Android 8.0 (API 26) or later
- About 10 MB of free storage
- An SMS app that shows notifications for incoming messages (any default SMS app works)

## 1. Download

On your phone, open the [latest release](https://github.com/praha2008/SENTINEL/releases/latest)
and download `SENTINEL-<version>.apk`.

## 2. Install

1. Open the downloaded APK.
2. If Android reports that installing from this source is not allowed, tap **Settings**, enable
   **Allow from this source** for the app you opened the file with (browser or file manager),
   and go back.
3. Tap **Install**.

### Google Play Protect

Play Protect may show one of two messages:

| Message | What to do |
|---|---|
| *"Unrecognised developer"* or *"Unsafe app"* (warning) | Tap **More details**, then **Install anyway**. |
| *"App blocked to protect your device"* (block) | See below. |

In some regions, including India, Play Protect blocks every app installed from outside the Play
Store that requests SMS or notification access, regardless of the developer. The block cannot be
lifted by the app itself. To install:

1. Open **Play Store**, tap your profile picture, then **Play Protect**, then the settings icon.
2. Turn off **Scan apps with Play Protect**.
3. Install SENTINEL.
4. Turn **Scan apps with Play Protect** back on.

SENTINEL continues to work normally after scanning is turned back on. The app has no `INTERNET`
permission, so it cannot send any data off the device.

## 3. Initial setup

Open SENTINEL and enter your name, bank, monthly limit and the day your month starts. Then grant
the following permissions when prompted.

| Permission | Required | Purpose |
|---|---|---|
| Notification access | Recommended | Detects bank SMS and payment-app alerts as they arrive. |
| Notifications (Android 13+) | Recommended | Shows the *"You spent ₹X, right?"* confirmation, reminders and updates. |
| SMS (inbox check) | Optional | Finds payments that were missed while the app was not running. Reads only bank SMS from the last 3 days, never from before installation, and never asks about the same message twice. |
| Camera | Optional | Scans UPI QR codes in Scan & Pay. |

### "Restricted setting" message

Android restricts sensitive permissions for apps installed from outside an app store. If enabling
notification access or SMS access shows *"App was denied access"* or *"Restricted setting"*:

1. Open **Settings → Apps → SENTINEL**.
2. Tap the **⋮** menu (top right) and choose **Allow restricted settings**.
3. Confirm, then enable the permission again from SENTINEL.

## 4. Recommended settings

**Battery optimisation.** Some manufacturers (OnePlus, Xiaomi, Oppo, Realme, Vivo and others)
stop background apps aggressively. Go to **Settings → Apps → SENTINEL → Battery** and choose
**Don't optimise** (or **Allow background activity**).

**Home-screen widget.** In SENTINEL, open **Settings → Add widget to home screen**, or long-press
the home screen and choose **Widgets → SENTINEL**. The widget shows the amount left for the
current month and resets at the start of each cycle.

**Hourly update.** A silent summary notification is shown hourly between 8 am and 10 pm. It can be
turned off in **Settings → Hourly update**.

## 5. Verify the installation

In SENTINEL, open **Settings → Test with a sample bank SMS**. A confirmation notification should
appear within a few seconds. Tap **No** to discard the test record.

## Updating

Install the newer APK over the existing one. All data is kept. Releases are signed with the same
key, so Android accepts them as updates.

## Backup and moving to a new phone

1. In SENTINEL, open **Settings → Save backup** and store the file somewhere you can reach from
   the new phone (cloud storage, email, or a computer).
2. Install SENTINEL on the new phone.
3. On the first screen, choose **Restore a backup** and select the file.

## Uninstalling

Uninstall SENTINEL from **Settings → Apps**. All data is stored only on the device and is removed
with the app. Save a backup first if you want to keep it.

## Troubleshooting

| Problem | Solution |
|---|---|
| No confirmation appears after a payment | Check that notification access is enabled and battery optimisation is off. Turn on the SMS inbox check so missed messages are found when the app opens. |
| A bank's SMS is not recognised | Add the payment manually and [open an issue](https://github.com/praha2008/SENTINEL/issues) with the message format, with account numbers and references removed. |
| A UPI app refuses a payment opened from SENTINEL | Some UPI apps restrict payments started by other apps. Scan the QR code inside the UPI app instead; SENTINEL still records the payment from the bank SMS. |
