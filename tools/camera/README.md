# M30s rear camera extension

Run build.sh in a disposable directory containing the matching Beta 6 camera.apk. It requires Apktool 3.0.3, JDK 17, Android SDK platform 34 and build tools 35.0.0. Set ANDROID_HOME, ROM_KEY and ROM_CERT for the matching Android development build. The script checks the original package digest and final signing certificate. The app uses the port's public development signing identity. Verify the release checksum independently.

The patch adds a private portrait activity launched from the ordinary unlocked camera. A fixed-size JPEG surface avoids the flexible consumer scaling observed on the Exynos 9611 vendor implementation. The app checks the JPEG header before publishing it to DCIM/Camera. The standard camera remains available. Reopening is limited to one attempt per 30 seconds and skips storage and policy errors.
