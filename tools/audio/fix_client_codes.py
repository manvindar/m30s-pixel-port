#!/usr/bin/env python3
"""A17 client library audiopolicy-aidl-cpp.so: make EVERY BpAudioPolicyService method send the Android 16 transaction number (second pass after the tablet checkout's fix_aidl_codes.py, which skips
methods whose generated writer it cannot parse: setDevicesRoleForStrategy, removeDevicesRoleForStrategy, set/add/removeDevicesRoleForCapturePreset and canBeSpatialized were left on A17 numbers, so each
call ran another A16 method: setDevicesRoleForStrategy hit clearDevicesRoleForStrategy and returned -2, canBeSpatialized hit getDirectProfilesForAttributes ...).
Same rules as the tablet tool: getMmapPolicyForDevice -> 200 (A16's 115 belongs to getPermissionController, patch_server_codes.py), methods only in A17 -> 200 (UNKNOWN_TRANSACTION).
usage: fix_client_codes.py LIB17 LIB16 OUT [RECEIPT.json]   - fails unless every detected method ends on its A16 number and no number is used twice (200 excepted)"""
import json, struct, sys, collections
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from aidl_codes import codes

OVERRIDE = {'getMmapPolicyForDevice'}


def main(lib17, lib16, out, receipt):
    d17 = bytearray(open(lib17, 'rb').read()); d16 = open(lib16, 'rb').read()
    a, b = codes(d17), codes(bytearray(d16))
    amb = sorted(n for n, c in a.items() if len(c) != 1)
    assert amb == sorted(n for n, c in b.items() if len(c) != 1), ('undetected methods differ between A17 and A16', amb)
    changed = {}
    for meth, c in a.items():
        if len(c) != 1: continue
        code17, off = c[0]; want = 200 if meth in OVERRIDE or meth not in b else b[meth][0][0]
        if want != code17:
            struct.pack_into('<I', d17, off, 0x52800001 | (want << 5)); changed[meth] = [code17, want]
    final = codes(d17)
    dup = {k: n for k, n in collections.Counter(c[0][0] for c in final.values() if len(c) == 1).items() if n > 1 and k != 200}
    bad = [m for m, c in final.items() if len(c) == 1 and c[0][0] != (200 if m in OVERRIDE or m not in b else b[m][0][0])]
    assert not dup and not bad, (dup, bad)
    open(out, 'wb').write(d17)
    print(len(a), 'methods,', len(changed), 'renumbered:', changed, '| undetected (same both):', amb)
    if receipt: json.dump({'renumbered': changed, 'undetected': amb}, open(receipt, 'w'), indent=1)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else None)
