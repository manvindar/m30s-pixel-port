#!/usr/bin/env python3
"""Make Watchdog.getInterestingNativePids() return an empty list (decoded smali dir in argv[1]).
On this port every HAL aborts on the ANR stack-dump signal, which kills surfaceflinger (black screen)."""
import sys
p = sys.argv[1] + '/smali/com/android/server/Watchdog.smali'
L = open(p).read().split('\n')
s = next(i for i, l in enumerate(L) if l.startswith('.method public static getInterestingNativePids()'))
e = next(i for i in range(s, len(L)) if L[i] == '.end method')
L[s:e + 1] = ['.method public static getInterestingNativePids()Ljava/util/ArrayList;', '    .locals 1',
              '    new-instance v0, Ljava/util/ArrayList;', '    invoke-direct {v0}, Ljava/util/ArrayList;-><init>()V',
              '    return-object v0', '.end method']
open(p, 'w').write('\n'.join(L))
