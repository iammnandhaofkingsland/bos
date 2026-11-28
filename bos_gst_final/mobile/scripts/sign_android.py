#!/usr/bin/env python3
"""Makes the release build sign with your upload key (android/key.properties + android/app/upload.jks).
Works with both android/app/build.gradle (Groovy) and build.gradle.kts (Kotlin), whichever flutter create made.
Never commit key.properties or the .jks file: .gitignore keeps them out."""
import pathlib
import re
import sys


def after_plugins(text: str, block: str) -> str:
    """Gradle wants the plugins { } block first: put our lines right after it."""
    m = re.search(r"^plugins\s*\{.*?^\}\s*$", text, flags=re.S | re.M)
    if not m:
        return block + text
    return text[:m.end()] + "\n\n" + block + text[m.end():]


app = pathlib.Path(__file__).resolve().parent.parent / "android/app"
kts, groovy = app / "build.gradle.kts", app / "build.gradle"
if kts.exists():
    f = kts
    s = f.read_text(encoding="utf-8")
    if "keystoreProperties" not in s:
        s = 'import java.util.Properties\nimport java.io.FileInputStream\n\n' + after_plugins(
            s, 'val keystoreProperties = Properties().apply {\n'
               '    val f = rootProject.file("key.properties"); if (f.exists()) load(FileInputStream(f))\n}\n')
        s = s.replace("    buildTypes {", '''    signingConfigs {
        create("release") {
            keyAlias = keystoreProperties["keyAlias"] as String?
            keyPassword = keystoreProperties["keyPassword"] as String?
            storeFile = (keystoreProperties["storeFile"] as String?)?.let { file(it) }
            storePassword = keystoreProperties["storePassword"] as String?
        }
    }
    buildTypes {''', 1)
        s = re.sub(r'signingConfig\s*=\s*signingConfigs\.getByName\("debug"\)', 'signingConfig = signingConfigs.getByName("release")', s)
elif groovy.exists():
    f = groovy
    s = f.read_text(encoding="utf-8")
    if "keystoreProperties" not in s:
        s = after_plugins(s, "def keystoreProperties = new Properties()\n"
                             "def keystorePropertiesFile = rootProject.file('key.properties')\n"
                             "if (keystorePropertiesFile.exists()) { keystoreProperties.load(new FileInputStream(keystorePropertiesFile)) }\n")
        s = s.replace("    buildTypes {", '''    signingConfigs {
        release {
            keyAlias keystoreProperties['keyAlias']
            keyPassword keystoreProperties['keyPassword']
            storeFile keystoreProperties['storeFile'] ? file(keystoreProperties['storeFile']) : null
            storePassword keystoreProperties['storePassword']
        }
    }
    buildTypes {''', 1)
        s = s.replace("signingConfig signingConfigs.debug", "signingConfig signingConfigs.release")
else:
    sys.exit("android/app/build.gradle(.kts) not found: run flutter create first")
f.write_text(s, encoding="utf-8")
print("Release builds now sign with android/key.properties:", f)
