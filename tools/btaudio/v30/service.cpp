// Keep the Bluetooth provider and the audio stream in one process: they
// communicate through the process-local libbluetooth_audio_session singleton.
#include <android/hardware/audio/5.0/IDevicesFactory.h>
#include <android/hardware/bluetooth/audio/2.0/IBluetoothAudioProvidersFactory.h>
#include <hidl/HidlTransportSupport.h>
#include <dlfcn.h>
#include <log/log.h>
#include <cstring>

namespace hw = android::hardware;
using android::sp;
using Factory = hw::audio::V5_0::IDevicesFactory;
using Provider = hw::bluetooth::audio::V2_0::IBluetoothAudioProvidersFactory;
using Result = hw::audio::V5_0::Result;

template <typename Interface>
static sp<Interface> load(const char* path, const char* name) {
    // Retain both library handles for the lifetime of their binder objects.
    void* lib = dlopen(path, RTLD_NOW | RTLD_LOCAL);
    if (!lib) {
        ALOGE("Cannot load %s: %s", path, dlerror());
        return nullptr;
    }
    auto fetch = reinterpret_cast<Interface* (*)(const char*)>(dlsym(lib, name));
    if (!fetch) {
        ALOGE("Missing %s: %s", name, dlerror());
        return nullptr;
    }
    return sp<Interface>(fetch("default"));
}

class BluetoothOnly final : public Factory {
    const sp<Factory> base;
public:
    explicit BluetoothOnly(const sp<Factory>& factory) : base(factory) {}
    hw::Return<void> openDevice(const hw::hidl_string& name, openDevice_cb cb) override {
        if (name == "a2dp" || name == "bluetooth") {
            return base->openDevice("bluetooth", cb);
        }
        cb(Result::INVALID_ARGUMENTS, nullptr);
        return hw::Void();
    }
    hw::Return<void> openPrimaryDevice(openPrimaryDevice_cb cb) override {
        cb(Result::INVALID_ARGUMENTS, nullptr);
        return hw::Void();
    }
};

int main(int argc, char** argv) {
    const bool probe = argc == 2 && !strcmp(argv[1], "--probe");
    if (argc != 1 && !probe) return 64;
    hw::configureRpcThreadpool(4, true);
    auto factory = load<Factory>("/vendor/lib64/hw/android.hardware.audio@5.0-impl.so",
                                 "HIDL_FETCH_IDevicesFactory");
    if (!factory) return 2;
    auto provider = load<Provider>("/vendor/lib64/hw/android.hardware.bluetooth.audio@2.0-impl.so",
                                   "HIDL_FETCH_IBluetoothAudioProvidersFactory");
    if (!provider) return 3;
    sp<BluetoothOnly> audio = new BluetoothOnly(factory);
    bool ready = false;
    auto result = audio->openDevice("a2dp", [&](Result status, const auto& device) {
        ready = status == Result::OK && device != nullptr;
    });
    if (!result.isOk() || !ready) {
        ALOGE("Cannot open audio.bluetooth module");
        return 4;
    }
    if (probe) return 0;
    if (provider->registerAsService("default") != android::OK) return 5;
    if (audio->registerAsService("m30s_bluetooth") != android::OK) return 6;
    hw::joinRpcThreadpool();
    return 7;
}
