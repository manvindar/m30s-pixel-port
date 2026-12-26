#!/bin/bash
# Run in a scratch directory with the original camera.apk, SDK and matching ROM signing inputs.
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
jar=$ANDROID_HOME/platforms/android-34/android.jar
b=$ANDROID_HOME/build-tools/35.0.0
echo '54a20ebd31eeaa8992c524ea16b989b50a44264967e0d5cfe417e1ac5a97e465  camera.apk' | shasum -a 256 -c -
apktool d -r -f camera.apk -o decoded
python3 "$src/patch.py" decoded
apktool b -f decoded -o rebuilt.apk
apktool d -s -f camera.apk -o manifestdec
python3 - <<'PYXML'
from pathlib import Path
p = Path("manifestdec/AndroidManifest.xml")
s = p.read_text()
assert s.count("</application>")==1
p.write_text(s.replace("</application>", '<activity android:name="com.android.camera.HighRes" android:screenOrientation="portrait" android:exported="false" android:theme="@android:style/Theme.Material.NoActionBar"/>\n    </application>'))
PYXML
apktool b -f manifestdec -o manifest.apk
python3 "$src/manifest.py"
zip -q -0 rebuilt.apk AndroidManifest.xml
mkdir -p extra
javac --release 8 -cp "$jar" -d extra "$src"/CameraRetry.java "$src"/HighRes.java
"$b/d8" --min-api 29 --lib "$jar" --output extra extra/com/android/camera/*.class
mv extra/classes.dex classes2.dex
zip -q -0 rebuilt.apk classes2.dex
"$b/zipalign" -f -P 16 4 rebuilt.apk aligned.apk
"$b/apksigner" sign --key "$ROM_KEY" --cert "$ROM_CERT" --out M30s-Camera2.apk aligned.apk
"$b/apksigner" verify --print-certs M30s-Camera2.apk | grep -F 'SHA-256 digest: a40da80a59d170caa950cf15c18c454d47a39b26989d8b640ecd745ba71bf5dc'
