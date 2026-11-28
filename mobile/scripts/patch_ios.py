#!/usr/bin/env python3
"""Run once after `flutter create --platforms=android,ios --org in.bos .` inside mobile/.

Adds to ios/Runner/Info.plist the sentences iOS shows when BOS first asks for the microphone and for speech
recognition (App Store review rejects an app that asks without them), sets the display name, and raises the
minimum iOS version to 13 in the Podfile (the speech and WebView plugins need it).
An iPhone app cannot read SMS or other apps' notifications; on iPhone, UPI payments reach BOS through a
Shortcuts automation that sends the bank SMS to the owner's private BOS link (see the Payments screen).
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
plist = ROOT / "ios/Runner/Info.plist"
if not plist.exists():
    sys.exit(f"Not found: {plist}\nRun `flutter create --platforms=android,ios --org in.bos .` inside mobile/ first.")
xml = plist.read_text(encoding="utf-8")
keys = {
    "NSMicrophoneUsageDescription": "BOS listens when you tap the microphone, so you can record sales, payments and stock by talking.",
    "NSSpeechRecognitionUsageDescription": "BOS turns what you say into text to understand your sales, payments and stock entries.",
    "CFBundleDisplayName": "BOS",
}
for k, v in keys.items():
    if f"<key>{k}</key>" in xml:
        xml = re.sub(rf"(<key>{k}</key>\s*<string>)[^<]*(</string>)", rf"\g<1>{v}\g<2>", xml)
    else:
        xml = xml.replace("<dict>", f"<dict>\n\t<key>{k}</key>\n\t<string>{v}</string>", 1)
plist.write_text(xml, encoding="utf-8")

podfile = ROOT / "ios/Podfile"
if podfile.exists():
    pod = podfile.read_text(encoding="utf-8")
    pod = re.sub(r"^#?\s*platform :ios, '[\d.]+'", "platform :ios, '13.0'", pod, count=1, flags=re.M)
    podfile.write_text(pod, encoding="utf-8")
print("Patched", plist)
