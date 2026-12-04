#!/usr/bin/env python3
"""Read-only e2fsck gate. Usage: check_ext4.py IMAGE LOGFILE   (E2FSCK env overrides the binary, for tests)

Keeps the full e2fsck output and its exit code. Exit 0 passes. Exit 1 passes only when every output line is
a known clean line or the single advisory 'extent tree ... could be narrower.  Optimize? no' (e2fsprogs
1.47.0 PR_1E_CAN_NARROW_EXTENT_TREE, flagged PR_NOT_A_FIX: the answer 'no' under -n changes nothing).
Any other exit code, or any other output line, fails."""
import os, re, subprocess, sys

HINT = re.compile(r'Inode \d+ extent tree \(at level \d+\) could be narrower\.  Optimize\? no')
CLEAN = [re.compile(p) for p in (
    r'e2fsck \d+\.\d+(\.\d+)? \(\d+-\w+-\d+\)',
    r'Pass [1-5]: Checking (inodes, blocks, and sizes|directory structure|directory connectivity|reference counts|group summary information)',
    r'[^:\s]+: \d+/\d+ files \(\d+\.\d+% non-contiguous\), \d+/\d+ blocks',
    r'')]

def judge(rc, out):
    hints, other = 0, []
    for line in out.splitlines():
        if HINT.fullmatch(line): hints += 1
        elif not any(p.fullmatch(line) for p in CLEAN): other.append(line)
    if other: return False, 'unrecognised e2fsck output: %r' % other[:5]
    if rc == 0: return True, 'clean'
    if rc == 1 and hints: return True, '%d advisory extent-tree hint(s) only' % hints
    return False, 'exit code %d with %d hint(s)' % (rc, hints)

if __name__ == '__main__':
    img, log = sys.argv[1:3]
    p = subprocess.run([os.environ.get('E2FSCK', 'e2fsck'), '-fn', img], capture_output=True, text=True)
    out = p.stdout + p.stderr
    open(log, 'w').write(out + '\nexit code: %d\n' % p.returncode)
    sys.stdout.write(out)
    ok, why = judge(p.returncode, out)
    print('%s: e2fsck exit %d, %s -> %s' % (img, p.returncode, why, 'PASS' if ok else 'FAIL'))
    sys.exit(0 if ok else 1)
