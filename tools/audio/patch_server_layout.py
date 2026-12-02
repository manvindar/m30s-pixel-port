#!/usr/bin/env python3
"""Android 16 audioserver, library audiopolicy-aidl-cpp.so: make BnAudioPolicyService accept A17's request layout for listAudioPorts (51) and listAudioPatches (56).
A17's IAudioPolicyService dropped `inout Int count` from both methods. The A16 stub reads role, type, the Int parcelable, then the out-vector size, and its reply is
return int, Int parcelable, vector. A17 clients send role, type, vector size and read return int, vector, so every call failed in the A16 stub (AudioSystem.listAudioPorts
returned -2, no speaker route, no communication devices). Patch per code, found from the jump table and the stub's own call pattern (never fixed addresses):
  request: `add x1,sp,#Int; mov x0,x21; bl readParcelable`  ->  `mov w9,#1024; str w9,[sp,#Int+8]; mov w0,wzr`   (count = 1024 = AOSP MAX_ITEMS_PER_LIST)
  reply:   `bl writeParcelable` of that Int (right after the return-int write)  ->  `mov w0,wzr`
usage: patch_server_layout.py IN OUT [RECEIPT.json]"""
import json, struct, sys
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

CODES = (51, 56)    # listAudioPorts, listAudioPatches
COUNT = 1024


def parse_elf(d):
    shoff, = struct.unpack_from('<Q', d, 0x28); sz, n, si = struct.unpack_from('<HHH', d, 0x3a)
    secs = [struct.unpack_from('<IIQQQQIIQQ', d, shoff + i * sz) for i in range(n)]
    shstr = secs[si][4]
    name = lambda off: d[shstr + off:d.index(b'\0', shstr + off)].decode()
    return secs, {name(s[0]): s for s in secs}


def symbols(d, secs):
    out = {}
    for s in secs:
        if s[1] == 11:   # SHT_DYNSYM
            strs = secs[s[6]]
            for k in range(s[5] // 24):
                nm, info, oth, shn, val, size = struct.unpack_from('<IBBHQQ', d, s[4] + k * 24)
                e = d.index(b'\0', strs[4] + nm); out[k] = (d[strs[4] + nm:e].decode(), val, size)
    return out


def plt_names(d, secs, byname, syms, md):
    """PLT stub address -> imported symbol name (aarch64: adrp x16 / ldr x17,[x16,#o] / add / br)."""
    rp = byname['.rela.plt']; got = {}
    for k in range(rp[5] // 24):
        off, info, _ = struct.unpack_from('<QQq', d, rp[4] + k * 24); got[off] = syms[info >> 32][0]
    pl = byname['.plt']; names = {}
    for a in range(pl[4], pl[4] + pl[5], 4):     # entries are 16 bytes (A16 libs) or 24 (A17 libs, padded with nops): scan every word for an adrp/ldr pair
        ins = list(md.disasm(bytes(d[a:a + 8]), a))
        if len(ins) == 2 and ins[0].mnemonic == 'adrp' and ins[1].mnemonic == 'ldr':
            page = int(ins[0].op_str.split('#')[1], 16); off = int(ins[1].op_str.split('#')[1].rstrip(']'), 16)
            if page + off in got: names[a] = got[page + off]
    return names


def main(inp, outp, receipt):
    d = bytearray(open(inp, 'rb').read()); md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    secs, byname = parse_elf(d); syms = symbols(d, secs); plt = plt_names(d, secs, byname, syms, md)
    fn, size = next((v, s) for n, v, s in syms.values() if n.startswith('_ZN7android5media20BnAudioPolicyService10onTransact') and not n.startswith('_ZThn'))
    ins = list(md.disasm(bytes(d[fn:fn + 200]), fn)); table = None
    for k, x in enumerate(ins):
        if x.mnemonic == 'ldrh' and 'x8, lsl #1' in x.op_str:
            reg = x.op_str.split('[')[1].split(',')[0]
            a = next(y for y in reversed(ins[:k]) if y.mnemonic == 'adr' and y.op_str.startswith(reg + ','))
            table = int(a.op_str.split('#')[1], 16); break
    assert table, 'jump table not found'
    # table base: the `adr x10` right after the table setup; entry = base + h*4
    adr10 = next(y for y in ins if y.mnemonic == 'adr' and y.op_str.startswith('x10,')); base = int(adr10.op_str.split('#')[1], 16)
    body = list(md.disasm(bytes(d[fn:fn + size]), fn))
    idx = {x.address: i for i, x in enumerate(body)}
    nm = lambda x: plt.get(int(x.op_str.lstrip('#'), 16)) if x.mnemonic == 'bl' else None
    sp_off = lambda x: int(x.op_str.split('#')[-1], 16) if x.op_str.startswith('x1, sp, #') else None
    done = []
    for code in CODES:
        h, = struct.unpack_from('<H', d, table + 2 * (code - 1)); entry = base + h * 4
        i = idx[entry]
        # request: the first readParcelable after the entry, preceded by `add x1,sp,#Int; mov x0,x21`
        j = next(k for k in range(i, i + 60) if nm(body[k]) == '_ZNK7android6Parcel14readParcelableEPNS_10ParcelableE')
        a1, a2, bl = body[j - 2], body[j - 1], body[j]
        assert a1.mnemonic == 'add' and a1.op_str.startswith('x1, sp, #') and a2.mnemonic == 'mov' and a2.op_str == 'x0, x21', (code, a1.mnemonic, a2.op_str)
        int_off = sp_off(a1)
        # reply: `ldr w1,[sp,#ret]; mov x0,x19; bl writeInt32; cbnz; add x1,sp,#Int; mov x0,x19; bl writeParcelable` - must be unique for this Int slot, ret slot taken from the call
        cands = [k for k in range(4, len(body) - 3) if nm(body[k]) == '_ZN7android6Parcel10writeInt32Ei' and body[k - 2].mnemonic == 'ldr' and body[k - 2].op_str.startswith('w1, [sp, #')
                 and body[k + 1].mnemonic == 'cbnz' and body[k + 2].mnemonic == 'add' and sp_off(body[k + 2]) == int_off and body[k + 3].op_str == 'x0, x19'
                 and nm(body[k + 4]) == '_ZN7android6Parcel15writeParcelableERKNS_10ParcelableE']
        # the request's out-vector local (`add x1,sp,#vec` two after the Int read) must be the one the reply writes after the Int
        vec = sp_off(body[j + 2]); assert vec is not None
        good = [k for k in cands if sp_off(body[k + 6]) == vec]
        # 51 and 56 have the same reply shape; the right one passes its return-int slot (`add xN,sp,#ret`) to the implementation call in the block the request falls through to
        cz = body[j + 5]; assert cz.mnemonic == 'cbz' and cz.op_str.startswith('w0, #'), (code, cz.mnemonic)
        blk = {int(x.op_str.split('#')[-1], 16) for x in body[idx[int(cz.op_str.split('#')[1], 16)]:][:24] if x.mnemonic == 'add' and ', sp, #' in x.op_str}
        good = [k for k in good if int(body[k - 2].op_str.split('#')[1].rstrip(']'), 16) in blk]
        assert len(good) == 1, (code, len(cands), len(good), vec)
        r = good[0] + 4
        done.append((code, {'request': hex(a1.address), 'reply': hex(body[r].address), 'int_slot': hex(int_off), 'vec_slot': hex(vec)}))
        w9 = 0x52800009 | (COUNT << 5)                                  # mov w9, #1024
        strw = 0xB9000000 | (((int_off + 8) // 4) << 10) | (31 << 5) | 9  # str w9, [sp, #int_off+8]
        movw0 = 0x2A1F03E0                                              # mov w0, wzr
        struct.pack_into('<III', d, a1.address, w9, strw, movw0)
        struct.pack_into('<I', d, body[r].address, movw0)
    open(outp, 'wb').write(d)
    chk = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    for code, s in done:
        for key in ('request', 'reply'):
            a = int(s[key], 16)
            print(code, key, ' ; '.join(f'{x.mnemonic} {x.op_str}' for x in chk.disasm(bytes(d[a:a + (12 if key == 'request' else 4)]), a)))
    if receipt: json.dump({'input': inp, 'patches': dict(done), 'count': COUNT}, open(receipt, 'w'), indent=1)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
