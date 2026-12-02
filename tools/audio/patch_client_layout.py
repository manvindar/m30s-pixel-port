#!/usr/bin/env python3
"""Android 17 client library audiopolicy-aidl-cpp.so: stop sending the `uid` argument A17 added to six IAudioPolicyService methods, so the Android 16 audioserver stub (which has no such argument) reads
the request correctly. Without this the stub reads the uid as the next field (setVolumeIndexForGroup returned -22 on every voice-call volume change: the device parcelable was read from the uid slot).
A17 BpAudioPolicyService vs A16 (symbol diff, same return types): the extra AIDL int is `uid` (AudioSystem::...(..., uid_t, ...) converts it with legacy2aidl_uid_t_int32_t), placed at the AudioSystem position:
  setVolumeIndexForGroup(group, UID, device, index, muted)   getDevicesForAttributes(attr, UID, forVolume)   getDirectPlaybackSupport(attr, UID, config)
  getDirectProfilesForAttributes(attr, UID)                  getStrategyForStream(stream, UID)               getPreferredMixerAttributes(attr, portId, UID)
Patch per method, found from the symbol and the generated writer (never fixed addresses): the `bl Parcel::writeInt32` whose `mov w1,wN` carries the saved copy of the uid argument register (w2, w3 for
getPreferredMixerAttributes) becomes `mov w0, wzr` (status OK, the following cbnz falls through). Nothing is written for the uid.
usage: patch_client_layout.py IN OUT [RECEIPT.json]"""
import json, struct, sys
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from patch_server_layout import parse_elf, symbols, plt_names

P = '_ZN7android5media20BpAudioPolicyService'
# mangled name prefix -> argument register that carries the uid
METHODS = {'22setVolumeIndexForGroupEii': 'w2', '20getStrategyForStreamENS0_5audio6common15AudioStreamTypeEiPi': 'w2', '23getDevicesForAttributesERKNS0_5audio6common15AudioAttributesEibPNSt3__16vectorINS3_11AudioDeviceENS7_9allocatorIS9_EEEE': 'w2',
           '24getDirectPlaybackSupportERKNS0_5audio6common15AudioAttributesEiRKNS3_11AudioConfigEPNS0_15AudioDirectModeE': 'w2', '30getDirectProfilesForAttributesERKNS0_5audio6common15AudioAttributesEiPNSt3__16vectorINS3_12AudioProfileENS7_9allocatorIS9_EEEE': 'w2',
           '27getPreferredMixerAttributesERKNS0_5audio6common15AudioAttributesEiiPNSt3__18optionalINS0_28AudioMixerAttributesInternalEEE': 'w3'}
WRITE_INT32 = '_ZN7android6Parcel10writeInt32Ei'
MOVW0 = 0x2A1F03E0   # mov w0, wzr


def main(inp, outp, receipt):
    d = bytearray(open(inp, 'rb').read()); md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    secs, byname = parse_elf(d); syms = symbols(d, secs); plt = plt_names(d, secs, byname, syms, md)
    by = {n: (v, s) for n, v, s in syms.values() if n.startswith(P)}
    done = []
    for tail, reg in METHODS.items():
        cand = [n for n in by if n.startswith(P + tail)]
        assert len(cand) == 1, (tail, cand)       # exact signature: an A16-shaped lib (no uid) must fail here
        fn, size = by[cand[0]]
        body = list(md.disasm(bytes(d[fn:fn + size]), fn))
        # where the prologue keeps the uid argument before the first call: a register copy (`mov wN, <reg>`) or a stack spill (`str <reg>, [sp, #o]`)
        saved = None
        for x in body:
            if x.mnemonic == 'bl': break
            if x.mnemonic == 'mov' and x.op_str.startswith('w') and x.op_str.endswith(', ' + reg): saved = 'w1, ' + x.op_str.split(',')[0]
            if x.mnemonic == 'str' and x.op_str.startswith(reg + ', [sp, #'): saved = 'w1, [sp, #' + x.op_str.split('#')[1]
        assert saved, (tail, 'uid argument not kept before the first call')
        src = 'mov' if saved.endswith(tuple('0123456789')) and '[' not in saved else 'ldr'
        sites = [k for k in range(2, len(body) - 1) if body[k].mnemonic == 'bl' and plt.get(int(body[k].op_str.lstrip('#'), 16)) == WRITE_INT32
                 and any(y.mnemonic == src and y.op_str == saved for y in body[k - 2:k]) and body[k + 1].mnemonic == 'cbnz' and body[k + 1].op_str.startswith('w0,')]
        assert len(sites) == 1, (tail, saved, len(sites))
        a = body[sites[0]].address
        struct.pack_into('<I', d, a, MOVW0)
        done.append((cand[0], {'site': hex(a), 'uid_arg': reg, 'saved_as': saved}))
    open(outp, 'wb').write(d)
    chk = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    for name, s in done:
        a = int(s['site'], 16)
        print(name[len(P):][:34].ljust(36), ' ; '.join(f'{x.mnemonic} {x.op_str}' for x in chk.disasm(bytes(d[a - 4:a + 8]), a - 4)))
    if receipt: json.dump({'input': inp, 'patches': dict(done)}, open(receipt, 'w'), indent=1)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
