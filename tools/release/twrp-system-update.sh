#!/sbin/sh
# Recovery installer: system only. Never formats data and never touches boot, vendor, vbmeta, userdata, SD card or any other partition.
# Recovery has no xz and a toybox head/unzip with size limits (evidence: TWRP 3.7.0_9-0 sbin of the M30s recovery), so this ZIP carries a pinned static aarch64 xz decoder
# (`xzdec`) and every size-dependent step uses bounded streaming (unzip -p | xzdec | dd, dd count= for readback). Pipelines are checked per stage, not by pipefail.
set -u
OUTFD=$2
ZIP=$3
LOG=/tmp/m30s-install.log
: > "$LOG" 2>/dev/null
ui() { printf 'ui_print %s\nui_print\n' "$*" > /proc/self/fd/$OUTFD; printf '%s\n' "$*" >> "$LOG"; }
fail() { ui "ERROR: $*"; ui "Nothing was written to any partition. Log: $LOG"; exit 1; }
failw() { ui "ERROR: $*"; ui "System may be incomplete: stay in recovery, do not reboot, restore or retry. Log: $LOG"; exit 1; }
ui 'M30s Android 17 QPR3 Beta 6 system-only installer (EXPERIMENTAL)'
[ "$(id -u)" = 0 ] || fail 'Recovery root required'
[ -n "$(getprop ro.twrp.version)" ] || [ "$(getprop ro.bootmode)" = recovery ] || fail 'TWRP/recovery required; never run in Android'
[ "$(getprop ro.product.device)" = m30s ] || fail 'Galaxy M30s recovery required (ro.product.device=m30s)'
# TWRP 3.7.0_9-0 reports ro.boot.em.model=SM-M307F and ro.product.model=Galaxy M30s; use the boot model when present, else the product model
EM=$(getprop ro.boot.em.model)
if [ -n "$EM" ]; then [ "$EM" = SM-M307F ] || fail "Only SM-M307F is supported (ro.boot.em.model=$EM)"
else [ "$(getprop ro.product.model)" = SM-M307F ] || fail 'Only SM-M307F is supported (no ro.boot.em.model; ro.product.model differs)'; fi
SYSTEM=/dev/block/by-name/system
BOOT=/dev/block/by-name/boot
VENDOR=/dev/block/by-name/vendor
[ -b "$SYSTEM" ] && [ -b "$BOOT" ] && [ -b "$VENDOR" ] || fail 'Required partitions absent'
[ "$(blockdev --getsize64 "$SYSTEM")" = @SYSTEM_BYTES@ ] || fail 'System geometry differs'
[ -r /proc/mounts ] || fail 'Cannot inspect mounted partitions'
awk '$2=="/system" || $2=="/system_root" || ($2=="/" && $3=="ext4") {found=1} END {exit !found}' /proc/mounts && fail 'Unmount System/System Root before installing'
for part in "$SYSTEM"; do
    resolved=$(readlink -f "$part")
    awk -v a="$part" -v b="$resolved" '$1==a || $1==b {found=1} END {exit !found}' /proc/mounts && fail "Unmount $part before installing"
done
for cmd in unzip sha256sum dd blockdev sync chmod cat; do command -v "$cmd" >/dev/null 2>&1 || fail "Missing recovery command: $cmd"; done
# bundled decoder: pinned hash, must execute in this recovery
XZ=/tmp/m30s-xzdec
unzip -p "$ZIP" xzdec > "$XZ" || fail 'Cannot extract the bundled decoder'
chmod 755 "$XZ" || fail 'Cannot make the bundled decoder executable'
got=$(sha256sum "$XZ"); [ "${got%% *}" = @XZDEC_SHA@ ] || fail 'Bundled decoder checksum mismatch'
"$XZ" --version >/dev/null 2>&1 || fail 'Bundled decoder does not run here (noexec /tmp or wrong architecture)'
ui "Decoder ok: $("$XZ" --version 2>&1 | head -n 1)"
S=/tmp/m30s-status; rm -rf "$S"; mkdir -p "$S" || fail 'Cannot create status directory'
# unzip -p | xzdec as two checked stages; their exit codes land in $S (no pipefail in recovery shells)
stream() { rm -f "$S"/unzip "$S"/xz; ( unzip -p "$ZIP" system.img.xz; echo $? > "$S/unzip" ) | ( "$XZ" -dc; echo $? > "$S/xz" ); }
stream_ok() { [ "$(cat "$S/unzip" 2>/dev/null)" = 0 ] && [ "$(cat "$S/xz" 2>/dev/null)" = 0 ]; }
expected=$(unzip -p "$ZIP" system.sha256)
case "$expected" in ''|*[!0-9a-f]*) fail 'Malformed system checksum';; esac
[ ${#expected} = 64 ] || fail 'Malformed system checksum'
ui 'Verifying complete system image before any write...'
actual=$(stream | sha256sum)
stream_ok || fail 'Embedded system stream failed to extract or decompress'
[ "${actual%% *}" = "$expected" ] || fail 'System image checksum mismatch'
boot_before=$(sha256sum "$BOOT"); vendor_before=$(sha256sum "$VENDOR")
ui "Installed boot sha256 ${boot_before%% *}"; ui "Installed vendor sha256 ${vendor_before%% *}"
[ "${boot_before%% *}" = @BOOT_SHA@ ] || fail 'Expected installed Boot required; this installer never writes Boot'
case "${vendor_before%% *}" in
    @VENDOR_SHAS@) ;;
    *) fail 'Unverified installed Vendor; this installer never writes Vendor';;
esac
ui 'Writing System only. Do not unplug or reboot.'
stream | dd of="$SYSTEM" bs=1048576
ddst=$?
[ "$ddst" = 0 ] || failw "Write failed (dd exit $ddst)"
stream_ok || failw 'Write stream failed (unzip/xz)'
sync || failw 'sync failed'
ui 'Verifying complete system readback...'
actual=$( ( dd if="$SYSTEM" bs=1048576 count=@SYSTEM_MIB@ 2>/dev/null; echo $? > "$S/rb" ) | sha256sum )
[ "$(cat "$S/rb" 2>/dev/null)" = 0 ] || failw 'Readback command failed'
[ "${actual%% *}" = "$expected" ] || failw 'Readback mismatch'
[ "$(sha256sum "$BOOT")" = "$boot_before" ] || failw 'Boot preservation mismatch'
[ "$(sha256sum "$VENDOR")" = "$vendor_before" ] || failw 'Vendor preservation mismatch'
ui "System readback verified: $expected"
ui 'Boot, vendor and data preserved. You may now choose Reboot System. EXPERIMENTAL Android 17 QPR3 Beta 6: graphics review bypassed, not device-safe.'
ui "Install log: $LOG"
