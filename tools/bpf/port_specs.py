#!/usr/bin/env python3
"""Port the pinned tethering/Bluetooth patch specs to the next build. The new build's binaries must carry the SAME patch sites: every site's instruction word and branch geometry is taken from the old
spec, the site is found in the new binary by its normalised instruction window (+-48 bytes with immediates masked, unique within +-16 KiB of the expected place), its word must be identical and, for the
Bluetooth redirects, the error target and normal exit are re-derived at the same relative distance and checked by their own windows. Output spec files carry the new whole-file digests and window hashes
(patch_tethering.py / patch_bluetooth.py then enforce them exactly).
usage: port_specs.py OLD_TETHERING.json OLD_BLUETOOTH.json OLD_DIR NEW_DIR NEW_TETHERING.json NEW_BLUETOOTH.json
OLD_DIR/NEW_DIR hold the unpatched binaries netbpfload netd_updatable service_connectivity bluetooth_jni (old ones are checked against the old pins)."""
import hashlib, json, re, struct, sys
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

md = Cs(CS_ARCH_ARM64, CS_MODE_ARM); H = lambda b: hashlib.sha256(b).hexdigest()
norm = lambda b, a: (lambda x: x.mnemonic + ' ' + re.sub(r'#-?(0x[0-9a-f]+|\d+)', '#', x.op_str))(next(md.disasm(b[a:a + 4], a)))


def find(old, new, off, w=48, span=0x4000):
    pat = [norm(old, a) for a in range(off - w, off + w + 4, 4)]
    hits = [a for a in range(max(w, off - span), min(len(new) - w - 4, off + span), 4) if [norm(new, x) for x in range(a - w, a + w + 4, 4)] == pat]
    assert len(hits) == 1, (hex(off), [hex(h) for h in hits]); return hits[0]


def main(ot, ob, od, nd, outt, outb):
    ot, ob = json.load(open(ot)), json.load(open(ob)); T = {}
    for k, rec in ot.items():
        o = open(f'{od}/{k}', 'rb').read(); n = open(f'{nd}/{k}', 'rb').read(); assert H(o) == rec['sha256'], k
        T[k] = {'sha256': H(n), 'bytes': len(n), 'patches': []}
        for s in rec['patches']:
            a = find(o, n, s['offset']); assert struct.unpack_from('<I', n, a)[0] == s['word'], (k, hex(a))
            d = dict(s, offset=a, window_sha256=H(n[a - 32:a + 36]))
            if s['target'] is not None: d['target'] = a + (s['target'] - s['offset'])
            T[k]['patches'].append(d)
    o = open(f'{od}/bluetooth_jni', 'rb').read(); n = open(f'{nd}/bluetooth_jni', 'rb').read(); assert H(o) == ob['sha256']
    B = {'sha256': H(n), 'bytes': len(n), 'sites': []}
    for s in ob['sites']:
        a = find(o, n, s['offset']); assert struct.unpack_from('<I', n, a)[0] == s['word'], hex(a)
        d = dict(s, offset=a, window_sha256=H(n[a - 32:a + 36])); d['target'] = a + (s['target'] - s['offset'])
        for key in ('target', 'normal_exit'):
            if s[key] is not None:            # the destination must look the same in both builds
                d[key] = a + (s[key] - s['offset']); assert [norm(o, s[key] + 4 * i) for i in range(-4, 5)] == [norm(n, d[key] + 4 * i) for i in range(-4, 5)], (key, hex(d[key]))
        B['sites'].append(d)
    json.dump(T, open(outt, 'w'), indent=2); open(outt, 'a').write('\n'); json.dump(B, open(outb, 'w'), indent=2); open(outb, 'a').write('\n')
    print('tethering:', {k: (len(v['patches']), v['sha256'][:12]) for k, v in T.items()}, '| bluetooth sites:', [hex(s['offset']) for s in B['sites']], B['sha256'][:12])


if __name__ == '__main__':
    main(*sys.argv[1:7])
