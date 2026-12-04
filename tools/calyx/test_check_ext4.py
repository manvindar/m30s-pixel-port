import unittest, sys, os
sys.path.insert(0, os.path.dirname(__file__))
from check_ext4 import judge
B = 'e2fsck 1.47.0 (5-Feb-2023)\nPass 1: Checking inodes, blocks, and sizes\n@@Pass 2: Checking directory structure\nPass 3: Checking directory connectivity\nPass 4: Checking reference counts\nPass 5: Checking group summary information\n/: 5074/10944 files (6.8% non-contiguous), 855813/1228800 blocks\n'
H = 'Inode 4013 extent tree (at level 1) could be narrower.  Optimize? no\n\n'
class T(unittest.TestCase):
    def test_clean(self): self.assertTrue(judge(0, B.replace('@@', ''))[0])
    def test_the_real_hint_with_exit_1(self): self.assertTrue(judge(1, B.replace('@@', H))[0])
    def test_exit_1_without_hint_fails(self): self.assertFalse(judge(1, B.replace('@@', ''))[0])
    def test_hint_plus_other_finding_fails(self): self.assertFalse(judge(1, B.replace('@@', (H + 'Inode 12 has illegal block(s).  Clear? no\n\n')))[0])
    def test_hint_with_real_damage_exit_fails(self): self.assertFalse(judge(4, B.replace('@@', H))[0])
    def test_exit_0_with_unknown_line_fails(self): self.assertFalse(judge(0, B.replace('@@', 'Free blocks count wrong for group #0 (1, counted=2).\n'))[0])
if __name__ == '__main__': unittest.main()
