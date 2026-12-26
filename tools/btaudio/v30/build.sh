#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
bin=${NDK_BIN:-$PWD/android-ndk-r25c/toolchains/llvm/prebuilt/darwin-x86_64/bin}
cxx=$bin/aarch64-linux-android30-clang++
inc=(-nostdinc++ -isystem inc/external/libcxx/include -isystem inc/external/libcxxabi/include -Iprovider/session -isystem inc/system/core/liblog/include_vndk)
while read -r i; do inc+=(-isystem "$i"); done < <(find inc/system inc/hardware inc/frameworks -type d -name include; find inc/generated-headers -type d -name gen |grep -E 'audio/|libhidl/|hidl/|graphics/common|safe_union|/base/|/manager/')
opts=(-std=c++17 -O2 -fPIC -fno-exceptions -fno-rtti -fstack-protector-strong -D_FORTIFY_SOURCE=2 -DANDROID -D__ANDROID_VNDK__ -DLOG_NDEBUG=1)
libs=(-nostdlib++ -Wl,--no-undefined -Wl,--as-needed -Wl,-z,relro,-z,now lib/*.so -ldl -llog)
mkdir -p out/lib64/hw out/bin/hw out/etc/{init,vintf/manifest}
build() {
  target=$1; shift
  "$cxx" "${inc[@]}" "${opts[@]}" "$@" "${libs[@]}" -o out/"$target"
  "$bin"/llvm-strip --strip-unneeded out/"$target"
}
build lib64/libbluetooth_audio_session.so -shared -Wl,-soname,libbluetooth_audio_session.so provider/session/*.cpp
libs+=(out/lib64/libbluetooth_audio_session.so)
build lib64/hw/android.hardware.bluetooth.audio@2.0-impl.so -shared -Wl,-soname,android.hardware.bluetooth.audio@2.0-impl.so provider/*.cpp
build lib64/hw/audio.bluetooth.default.so -shared -Wl,-soname,audio.bluetooth.default.so bt/{audio_bluetooth_hw,stream_apis,device_port_proxy,utils}.cc
build bin/hw/m30s-btaudio -pie service.cpp
cp m30s-btaudio.rc out/etc/init/
cp m30s-btaudio.xml out/etc/vintf/manifest/
