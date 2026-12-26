# M30s Bluetooth media output

This is the VNDK 30 build for the SM-M307F Android 11 vendor partition. The parent directory contains a separate Android 16 build experiment. The released phone payload uses this directory only.

The process registers a Bluetooth-only audio 5.0 factory and Bluetooth audio provider 2.0. It shares one libbluetooth_audio_session instance between the provider and stream. Requests for a2dp open the AOSP bluetooth module. The original factory still handles primary audio. The provider instances use Android strong pointers and the death recipient holds a weak pointer to prevent a destructor crash at shutdown.

The bt and provider sources derive from the Android Open Source Project android11-release branches of [system/bt/audio_bluetooth_hw](https://android.googlesource.com/platform/system/bt/+/refs/heads/android11-release/audio_bluetooth_hw/) and [hardware/interfaces/bluetooth/audio/2.0/default](https://android.googlesource.com/platform/hardware/interfaces/+/refs/heads/android11-release/bluetooth/audio/2.0/default/). Their original license headers apply. The input archive hashes are in inputs.sha256.

## Rebuild

1. Extract [VNDK 30 ARM64 headers](https://android.googlesource.com/platform/prebuilts/vndk/v30/+archive/refs/heads/main/arm64/include.tar.gz) into inc. The header archive is inc.tgz in inputs.sha256.
2. Copy the libraries listed in inputs.sha256 from the matching phone directory /apex/com.android.vndk.v30/lib64 into lib and verify their hashes. They are link inputs only.
3. Use Android NDK r25c on macOS. Set NDK_BIN to its toolchains/llvm/prebuilt/darwin-x86_64/bin directory. Run bash build.sh and then python3 package.py out M30s-Beta6-Bluetooth-TWRP.zip. Packaging rejects any change from the six release hashes.

## Recovery

Unmount Vendor before flashing in TWRP. The installer checks the device, partition size, base manifest and all new files. It refuses to overwrite previous files. For rollback, restore your prior Vendor backup. A manual rollback can remove only the six files from vendor.sha256 after confirming all six checksums against Vendor. Do not delete the original Samsung audio service.
