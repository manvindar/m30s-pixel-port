#!/sbin/sh
set -u
fd=$2
zip=$3
log=/tmp/m30s-r13.log
ui(){ printf 'ui_print %s\nui_print\n' "$*" >"/proc/self/fd/$fd"; printf '%s\n' "$*" >>"$log"; }
dirty=0
fail(){
  ui "ERROR $*"
  if [ "$dirty" = 1 ]; then ui 'Stay in recovery. Restore matching System and Vendor backups before rebooting.'; fi
  exit 1
}
ui 'Galaxy M30s Beta 6 experimental System, Samsung Camera and Bluetooth'
[ "$(id -u)" = 0 ] && [ -n "$(getprop ro.twrp.version)" ] || fail 'TWRP required'
[ "$(getprop ro.product.device)" = m30s ] && [ "$(getprop ro.boot.em.model)" = SM-M307F ] || fail 'SM-M307F only'
sys=/dev/block/by-name/system
boot=/dev/block/by-name/boot
ven=/dev/block/by-name/vendor
for cmd in unzip sha256sum dd blockdev sync readlink chcon chown chmod mount umount awk cat mktemp mkdir cp; do
  command -v "$cmd" >/dev/null || fail "Missing $cmd"
done
[ -r /proc/mounts ] || fail 'Cannot read mounts'
for part in "$sys" "$ven" "$boot"; do
  [ -b "$part" ] || fail "Missing $part"
  real=$(readlink -f "$part") || fail "Cannot resolve $part"
  awk -v a="$part" -v b="$real" '$1==a || $1==b || $2=="/system" || $2=="/system_root" || $2=="/vendor" {bad=1} END{exit bad}' /proc/mounts || fail 'Unmount System and Vendor'
done
[ "$(blockdev --getsize64 "$sys")" = 5033164800 ] && [ "$(blockdev --getsize64 "$ven")" = 629145600 ] || fail 'Unexpected partition size'
digest(){ res=$(sha256sum "$1") || return 1; echo "${res%% *}"; }
before=$(digest "$boot") || fail 'Cannot verify Boot'
case "$before" in
  95a51c57d70358209ba9ef003285eb77248d04f66fb3d14ffb16a95bbbe12190|503950cf122e6336fb3359ed00c8e976cec1fba2d2eff8bfe407bbc645c32d49) ;;
  *) fail 'Requires matching installed Beta 6 Boot';;
esac
d=$(mktemp -d /tmp/m30sr13.XXXXXX) || fail 'Cannot stage files'
v=$d/vendor
s=$d/root
vm=0
sm=0
added=''
cleanup(){
  cd /
  if [ "$sm" = 1 ]; then umount "$s" || ui 'Unmount System manually'; fi
  if [ "$vm" = 1 ]; then
    for f in $added; do rm -f "$v/$f"; done
    sync
    umount "$v" || ui 'Unmount Vendor manually'
  fi
  rm -rf "$d/stage"
  rmdir "$v" "$s" "$d" 2>/dev/null || :
}
trap cleanup EXIT
mkdir -p "$v" "$s" "$d/stage" || fail 'Cannot create workspace'
cd "$d/stage" || fail 'Cannot enter workspace'
unzip -p "$zip" files.sha256 > files.sha256 || fail 'Missing checksums'
[ "$(digest files.sha256)" = @SUM@ ] || fail 'Invalid manifest'
files=$(awk '{print $2}' files.sha256) || fail 'Bad file list'
for f in $files; do
  mkdir -p "$(dirname "$f")" || fail 'No staging space'
  unzip -p "$zip" "$f" > "$f" || fail "Extraction failed $f"
done
sha256sum -c files.sha256 || fail 'Payload mismatch'
chmod 755 xzdec && ./xzdec --version >/dev/null || fail 'Decoder unavailable'
mount -t ext4 -o ro "$ven" "$v" || fail 'Vendor mount failed'
vm=1
[ "$(digest "$v/etc/vintf/manifest.xml")" = d0bf714d0bde10307d3e6501ed3c29e063a8af9578a0ac406176137210cd90a1 ] || fail 'Vendor mismatch'
need=0
for f in $files; do
  case "$f" in vendor/*)
    dest="$v/${f#vendor/}"
    [ -d "$(dirname "$dest")" ] && [ ! -L "$dest" ] || fail "Unsafe path $f"
    if [ -e "$dest" ]; then
      [ "$(digest "$dest")" = "$(digest "$f")" ] || fail "Conflicting $f"
    else need=1; fi;;
  esac
done
stream(){
  rm -f uz.status xz.status
  (unzip -p "$zip" system.img.xz; echo $? > uz.status) | (./xzdec -dc; echo $? > xz.status)
}
ok(){ [ "$(cat uz.status)" = 0 ] && [ "$(cat xz.status)" = 0 ]; }
expected=3bf218c92056442898ece5c19fb19c7df1b3688c10ceac12c1ffd4077637bb9c
ui 'Checking entire system image before writing...'
raw=$(stream | sha256sum) && ok && [ "${raw%% *}" = "$expected" ] || fail 'System stream mismatch'
ui 'Writing System. Do not disconnect.'
dirty=1
stream | dd of="$sys" bs=1048576 && ok && sync || fail 'System write failed'
[ "$(digest "$sys")" = "$expected" ] || fail 'System readback failed'
mount -t ext4 -o rw "$sys" "$s" || fail 'System mount failed'
sm=1
app=$s/system/app/SamsungCamera
[ -d "$s/system/app" ] && [ ! -e "$app" ] && [ ! -L "$app" ] || fail 'Unexpected System layout'
for path in "$app" "$app/lib" "$app/lib/arm64"; do
  mkdir "$path" && chown 0:0 "$path" && chmod 755 "$path" && chcon u:object_r:system_file:s0 "$path" || fail 'Camera directory failed'
done
install_file(){
  cp "$1" "$2" && chown 0:0 "$2" && chmod "$3" "$2" && chcon "u:object_r:$4:s0" "$2" || fail "Cannot install $1"
  [ "$(digest "$2")" = "$(digest "$1")" ] || fail "Readback failed $1"
}
for f in $files; do
  case "$f" in camera/*) install_file "$f" "$app/${f#camera/}" 644 system_file;; esac
done
sync && umount "$s" || fail 'System sync failed'
sm=0
if [ "$need" = 1 ]; then
  ui 'Installing missing Bluetooth files'
  mount -o remount,rw "$ven" "$v" || fail 'Cannot write Vendor'
  for f in $files; do
    case "$f" in
      vendor/bin/*) mode=755; label=hal_audio_default_exec;;
      vendor/etc/*) mode=644; label=vendor_configs_file;;
      vendor/lib64/*) mode=644; label=vendor_file;;
      *) continue;;
    esac
    rel=${f#vendor/}
    [ ! -e "$v/$rel" ] || continue
    added="$added $rel"
    install_file "$f" "$v/$rel" "$mode" "$label"
  done
fi
sync || fail 'Vendor sync failed'
[ "$(digest "$boot")" = "$before" ] || fail 'Boot mismatch'
added=''
umount "$v" || fail 'Vendor unmount failed'
vm=0
ui 'System, Samsung Camera and Bluetooth installed. Boot and data preserved. Reboot System.'
