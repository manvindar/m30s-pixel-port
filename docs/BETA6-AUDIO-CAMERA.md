# Galaxy M30s · Android 17 QPR3 Beta 6 · Bluetooth audio and 48 MP Camera

Experimental update for **SM-M307F running the Pixel port DP11.261109.014** with the matching Android 11 Samsung vendor base. Back up your phone and keep a known-good recovery and Vendor backup. SELinux was permissive during testing. Enforcing mode, calls and microphone use have not been verified.

## If you already run Beta 6

1. **Bluetooth media** — Download `M30s-Beta6-Bluetooth-TWRP.zip`. In TWRP, unmount Vendor, install the ZIP and reboot. Connect the headphones and select media playback. The ZIP checks the device, vendor geometry and manifest. It adds six files to Vendor and refuses to overwrite conflicting files. If a check fails, stop and keep the recovery log. Roll back by restoring your matching Vendor backup.
2. **Camera** — Install `M30s-Camera2.apk` in Android as an update to the bundled Camera app. Open Camera normally while unlocked and tap **48 MP** near the top right. Use **Take 48 MP photo** for the rear main sensor. **Standard** returns to the regular camera. If the package signature does not match, stop. To roll back, uninstall the Camera update in Android settings.
3. Verify downloads against `SHA256SUMS`. No kernel flash or data wipe is needed for these add-ons.

## System image

`system-a17-pixel.img.xz` is the existing Beta 6 Settings image from build 50660499720. It contains the Developer options performance patch. The Bluetooth ZIP and Camera update are **separate downloads**. Existing Beta 6 users can skip the image. The compressed image expands to 5,033,164,800 bytes with SHA-256 `3bf218c92056442898ece5c19fb19c7df1b3688c10ceac12c1ffd4077637bb9c`. This release is intended for existing installations. It does not provide a complete stock-to-port conversion.

## What was verified

- One SM-M307F booted with the six Bluetooth files installed manually in TWRP. AirPods playback was audible and Android registered the Bluetooth media route without errors. All six files matched the ZIP payload. The ZIP installer itself has only been tested on the host.
- The camera adds a bounded retry for transient connection failures. In a controlled provider restart, the patched camera reopened within about two seconds and preview frames resumed. The 48 MP update saved a JPEG that Android indexed as 8000 × 6000. Pixel dimensions alone do not measure resolved optical detail. This is the Android Camera2 app with a Samsung-specific output path. Pixel Camera and One UI processing are outside this build.
- Hardware inventory showed three camera IDs and registered fingerprint, GNSS, sensor and Wi-Fi services. Three disabled vendor startup entries reference absent programs (`dhcpcd`, `snap_utility_32`, `tz_message_receiver`). The 64-bit camera utility is present. No hardware failure was established from those entries.
