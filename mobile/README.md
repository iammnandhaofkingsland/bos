# BOS on the phone (Flutter, Android and iPhone)

The phone app is the BOS web app inside a native Flutter shell. The shell adds the things a browser can't do on
a phone:

- **Voice in.** The phone's own speech recogniser (`speech_to_text`) listens, in all eight languages.
- **Voice out.** The phone's own voice (`flutter_tts`) reads replies and UPI payments aloud.
- **UPI payments (Android only).** The app can read bank UPI credit SMS and the payment alerts from PhonePe,
  Paytm, Google Pay and BharatPe merchant apps. It filters them on the phone, sends only money coming in to the
  owner's BOS account, and keeps a queue so nothing is lost when the shop is offline.

Every screen comes from the server, so the phone shows a new screen the moment you deploy one.

> This code was written without a Flutter toolchain, so it has not been compiled here. GitHub Actions
> (`.github/workflows/mobile-ci.yml`) builds it: run that first and fix anything `flutter analyze` reports.
> One part *is* tested here: the on-phone payment filter (`native/android/test/PayFilterTest.java`). The
> JavaScript bridge was also tested against the real web app with a stand-in for the Dart side
>.

## First run

```bash
cd mobile
flutter create --platforms=android,ios --org in.bos .   # adds android/ and ios/, keeps lib/ and pubspec.yaml
python3 scripts/patch_android.py                         # permissions, SMS receiver, alert listener, Java code
python3 scripts/patch_ios.py                             # microphone + speech sentences, iOS 13
flutter pub get
flutter analyze
flutter test
flutter run --dart-define=BOS_API=http://10.0.2.2:8080            # Android emulator → API on your laptop
flutter run --dart-define=BOS_API=https://YOUR-SERVICE.run.app    # a real phone → Cloud Run
```

Builds for release:

| What | Command | Output |
|---|---|---|
| Android APK to install directly | `flutter build apk --release --dart-define=BOS_API=https://…` | `build/app/outputs/flutter-apk/app-release.apk` |
| Android App Bundle for Google Play | `python3 scripts/patch_android.py --release` then `flutter build appbundle --release --dart-define=BOS_API=https://…` | `build/app/outputs/bundle/release/app-release.aab` |
| Play build without the SMS permission | `python3 scripts/patch_android.py --release --no-sms` | merchant alerts only, no Play SMS declaration needed |
| iPhone | `flutter build ipa --release --dart-define=BOS_API=https://…` on a Mac with Xcode and a signing team | `build/ios/ipa/*.ipa` → Transporter → TestFlight |

The UPI guide (`BOS_UPI_Payments_Guide.docx`) walks through each store step by step, including the Google
Play SMS declaration and the iPhone Shortcut.

## Layout

| Path | What it holds |
|---|---|
| `lib/main.dart` | Starts the shell |
| `lib/shell/web_shell.dart` | The WebView, the bridge messages, speech in and out, the payments channel, back button, offline screen |
| `lib/shell/disclosure.dart` | The in-app notice shown before Android asks for SMS or notification access |
| `assets/bridge.js` | Injected into the web app: `SpeechRecognition` and `speechSynthesis` on top of the phone, and `window.BOSNative` |
| `native/android/java/` | `PayFilter` (what may leave the phone), `PayCapture` (settings, queue, upload), `SmsReceiver`, `PayNotificationListener`, `MainActivity` |
| `native/android/test/PayFilterTest.java` | Runs with plain `javac`/`java`, no Android needed |
| `scripts/patch_android.py`, `scripts/patch_ios.py`, `scripts/sign_android.py` | Make the generated `android/` and `ios/` folders BOS's own |
| `lib/main_classic.dart` and `lib/core`, `lib/features`, `lib/widgets` | The first, all-Flutter app. Still builds with `flutter run -t lib/main_classic.dart` |

## How a UPI payment travels (Android)

1. A bank SMS arrives. `SmsReceiver` ignores it unless the sender is a bank short code (never a 10-digit
   number) and `PayFilter` says it is a UPI credit (no OTP, no debit, no request, no offer).
2. A merchant app posts an alert. `PayNotificationListener` ignores every app that isn't in
   `PayFilter.PAYMENT_APPS`, then applies the same filter.
3. `PayCapture` queues `{text, sender, source, received_at}` and posts it to the owner's private link
   `/v1/payments/inbox/<token>`. A 404 means the owner removed this phone: capture switches itself off.
4. The server parses it again, masks it (no balance, no full account number, no phone number), matches merchant
   and bank messages for the same money, and records the sale or the payment against dues.

On iPhone, apps can't read SMS or other apps' notifications. The owner sets up one Shortcuts automation that
sends the bank SMS to the same private link (Payments → Connect shows the steps and makes the link).
