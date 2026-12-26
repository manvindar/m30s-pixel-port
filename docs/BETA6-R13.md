# Galaxy M30s Android 17 QPR3 Beta 6 r13

**Experimental upgrade for SM-M307F on the existing Pixel port, DP11.261109.014.** Use the matching Android 11 Samsung Vendor and a compatible installed Boot. This package cannot convert a stock phone. Encrypted userdata is unsupported. The tested port runs SELinux permissive. The camera is a modified, debug-signed Samsung Camera 11.0.15.99 test build.

## One recovery ZIP

Download only **M30s-A17-QPR3-Beta6-r13-TWRP.zip** from [GitHub Releases](https://github.com/manvindar/m30s-pixel-port/releases/tag/v0.13-a17-qpr3-beta6-camera). Verify its SHA-256 against the release page. The installer streams the complete Beta 6 Settings image to System, verifies the full readback, then installs Samsung Camera and its ARM64 libraries in System. It adds six Bluetooth audio files to Vendor, preserves matching files and stops on conflicts. Existing Camera2 remains available as a fallback. No separate APK, image or Bluetooth ZIP is required.

1. Back up System, Vendor, Boot and personal data off the phone. Keep working recovery access and verify you can restore the backups. A System rewrite replaces local modifications.
2. In Team Win Recovery Project (TWRP) for the M30s, unmount System/System Root and Vendor. Select **Install**, choose the ZIP and swipe once. Do not wipe, format or flash Boot. Keep the phone powered until verification finishes.
3. Reboot System only after the success message. If installation fails, save /tmp/m30s-r13.log. If writing began, stay in recovery and restore matching System and Vendor backups together before rebooting.
4. Unlock the phone, open Samsung Camera and grant camera and microphone permissions for video. Choose **3:4 48MP** on the rear camera. Video records in Samsung Camera. The thumbnail opens the latest item in a compatible viewer such as Google Photos. Pair headphones and check media playback.

## Verification and limits

On one SM-M307F the app saved two consecutive 8000 × 6000 JPEGs and recorded a 1920 × 1080 H.264 clip with AAC audio. All three files decoded. The latest clip opened in Google Photos and Back returned to the camera. AirPods media playback was confirmed with the matching Vendor files. These were component tests. The combined installer was tested on simulated partitions only. A full recovery flash and first boot of this package have not been verified.

Rear ultrawide is hidden because the port exposes no matching rear camera ID. Advanced modes, Samsung effects, long recordings, rotation changes, calls and headset microphone use remain unverified. Image dimensions alone cannot establish optical detail.

The two accepted Boot SHA-256 values are `95a51c57d70358209ba9ef003285eb77248d04f66fb3d14ffb16a95bbbe12190` and `503950cf122e6336fb3359ed00c8e976cec1fba2d2eff8bfe407bbc645c32d49`. The base System image before camera installation is 5,033,164,800 bytes with SHA-256 `3bf218c92056442898ece5c19fb19c7df1b3688c10ceac12c1ffd4077637bb9c`.
