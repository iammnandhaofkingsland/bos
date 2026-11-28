#!/usr/bin/env python3
"""Run once after `flutter create --platforms=android,ios --org in.bos .` inside mobile/.

What it does to the generated android/ project:
  * AndroidManifest.xml: INTERNET and RECORD_AUDIO; RECEIVE_SMS (unless --no-sms); <queries> so Android 11+
    lets the app find the speech recogniser, the TTS engine and the browser/WhatsApp; the SMS receiver and the
    notification listener that read UPI credits; usesCleartextTraffic only for a debug build (not with --release).
  * Copies the payment-capture code from native/android/java/ into the app's own package, and replaces the
    generated MainActivity with the one that opens the "bos/payments" channel.

  python3 scripts/patch_android.py              # laptop / testing build: SMS + merchant alerts, http allowed
  python3 scripts/patch_android.py --release    # Play Store build: https only
  python3 scripts/patch_android.py --release --no-sms
                                                # Play build without the SMS permission (merchant alerts only),
                                                # for when the Play SMS declaration is still being reviewed
Safe to run twice: it skips anything already present.
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
RELEASE = "--release" in sys.argv
NO_SMS = "--no-sms" in sys.argv
main = ROOT / "android/app/src/main"
manifest = main / "AndroidManifest.xml"
if not manifest.exists():
    sys.exit(f"Not found: {manifest}\nRun `flutter create --platforms=android,ios --org in.bos .` inside mobile/ first.")

# ---------------------------------------------------------------- the app's package, from the generated MainActivity
gen = list((main / "kotlin").rglob("MainActivity.kt")) + list((main / "java").rglob("MainActivity.java")) if (main / "kotlin").exists() or (main / "java").exists() else []
pkg = None
for f in gen:
    m = re.search(r"^package\s+([\w.`]+)", f.read_text(encoding="utf-8"), re.M)
    if m:
        pkg = m.group(1).replace("`", "").rstrip(";")
        break
if not pkg:
    m = re.search(r'namespace\s*=?\s*"([\w.]+)"', "".join(p.read_text(encoding="utf-8") for p in (ROOT / "android/app").glob("build.gradle*")))
    pkg = m.group(1) if m else "in.bos.bos_mobile"
for f in gen:
    if f.name == "MainActivity.kt":
        f.unlink()                                   # replaced by the Java MainActivity below
dest = main / "java" / pathlib.Path(*pkg.split("."))
dest.mkdir(parents=True, exist_ok=True)
for src in (ROOT / "native/android/java").glob("*.java"):
    if NO_SMS and src.name == "SmsReceiver.java":
        continue
    (dest / src.name).write_text(src.read_text(encoding="utf-8").replace("__PKG__", pkg), encoding="utf-8")
if NO_SMS and (dest / "SmsReceiver.java").exists():
    (dest / "SmsReceiver.java").unlink()

# ---------------------------------------------------------------- manifest
xml = manifest.read_text(encoding="utf-8")
perms = ["android.permission.INTERNET", "android.permission.RECORD_AUDIO"] + ([] if NO_SMS else ["android.permission.RECEIVE_SMS"])
for p in perms:
    if p not in xml:
        xml = xml.replace("<application", f'<uses-permission android:name="{p}"/>\n    <application', 1)
if NO_SMS:
    xml = re.sub(r'\s*<uses-permission android:name="android.permission.RECEIVE_SMS"/>', "", xml)
    xml = re.sub(r"\s*(?:<!-- BOS: bank UPI credit SMS.*?-->\s*)?<receiver[^>]*SmsReceiver.*?</receiver>", "", xml, flags=re.S)
    xml = re.sub(r"\s*<!-- BOS: bank UPI credit SMS.*?-->", "", xml)

queries = """
    <queries>
        <intent><action android:name="android.speech.RecognitionService"/></intent>
        <intent><action android:name="android.intent.action.TTS_SERVICE"/></intent>
        <intent><action android:name="android.intent.action.VIEW"/><data android:scheme="https"/></intent>
    </queries>"""
if "android.speech.RecognitionService" not in xml:
    if "<queries>" in xml:
        xml = xml.replace("<queries>", queries.strip().rsplit("</queries>", 1)[0], 1)
    else:
        xml = xml.replace("</manifest>", queries + "\n</manifest>", 1)

parts = []
if not NO_SMS and "SmsReceiver" not in xml:
    parts.append("""
        <!-- BOS: bank UPI credit SMS. Only alerts from bank short codes that say money came in leave the phone. -->
        <receiver android:name=".SmsReceiver" android:exported="true" android:permission="android.permission.BROADCAST_SMS">
            <intent-filter android:priority="0"><action android:name="android.provider.Telephony.SMS_RECEIVED"/></intent-filter>
        </receiver>""")
if "PayNotificationListener" not in xml:
    parts.append("""
        <!-- BOS: payment alerts from PhonePe / Paytm / Google Pay / BharatPe merchant apps, nothing else. -->
        <service android:name=".PayNotificationListener" android:exported="true" android:label="BOS UPI payments"
            android:permission="android.permission.BIND_NOTIFICATION_LISTENER_SERVICE">
            <intent-filter><action android:name="android.service.notification.NotificationListenerService"/></intent-filter>
        </service>""")
if parts:
    xml = xml.replace("</application>", "".join(parts) + "\n    </application>", 1)

if RELEASE:
    xml = re.sub(r'\s*android:usesCleartextTraffic="true"', "", xml)
elif "usesCleartextTraffic" not in xml:
    xml = re.sub(r"<application\b", '<application\n        android:usesCleartextTraffic="true"', xml, count=1)

manifest.write_text(xml, encoding="utf-8")
print(f"Patched {manifest}\n  package {pkg}; SMS reading {'off' if NO_SMS else 'on'}; {'release (https only)' if RELEASE else 'debug (http allowed)'}")
