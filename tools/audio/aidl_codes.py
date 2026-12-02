#!/usr/bin/env python3
"""Transaction numbers used by a generated BpAudioPolicyService (aarch64 ELF): {method: [(code, address of the `mov w1,#code`)]}.
The transact call is `add x2,sp,#data; add x3,sp,#reply; mov w1,#code; mov w4,w..; blr x8` (the order of the first four varies): the `mov w1,#imm` within the six instructions before a `blr`
that also holds `add x3, sp, #o` or `mov x3, sp` (the reply parcel)."""
import re, struct, sys
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from patch_server_layout import parse_elf, symbols

CLS = '_ZN7android5media20BpAudioPolicyService'


def codes(d, cls=CLS):
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM); secs, byname = parse_elf(d); out = {}
    for n, v, s in symbols(d, secs).values():
        m = re.match(cls + r'(\d+)', n)
        if not m or not s: continue
        meth = n[len(cls) + len(m.group(1)):][:int(m.group(1))]
        if n[len(cls) + len(m.group(1)) + int(m.group(1)):][:1] in ('', ): continue
        body = list(md.disasm(bytes(d[v:v + s]), v)); found = []
        for k, x in enumerate(body):
            if x.mnemonic != 'blr': continue
            w = body[max(0, k - 6):k]
            m1 = [y for y in w if y.mnemonic == 'mov' and re.match(r'w1, #(0x[0-9a-f]+|\d+)$', y.op_str)]
            if m1 and any(y.mnemonic in ('add', 'mov') and y.op_str.startswith('x3, sp') for y in w):
                found.append((int(m1[-1].op_str.split('#')[1], 0), m1[-1].address))
        out[meth] = found
    return out
