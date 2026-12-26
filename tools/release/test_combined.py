"""Run recovery control flow against regular files in a temporary directory."""
from combined import *
import lzma, tempfile, subprocess, unittest

class Combined(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.r=Path(tmp.name)
        self.data=b'system data'*4096
        self.boot=self.r/'boot'
        self.boot.write_bytes(b'boot')
        self.sys=self.r/'system'
        self.sys.write_bytes(b'original')
        self.vi=self.r/'vendor'
        self.vi.write_bytes(b'vendor')
        self.v=self.r/'vendor-tree'
        self.app=self.r/'sys-tree/system/app'
        self.app.mkdir(parents=True)
        self.man=self.v/'etc/vintf/manifest.xml'
        self.man.parent.mkdir(parents=True)
        self.man.write_bytes(b'correct')
        self.bt=self.v/'lib64/hw/test.so'
        self.bt.parent.mkdir(parents=True)
        self.pack()

    def pack(self, corrupt=False):
        xz=self.r/'system.xz'
        xz.write_bytes(lzma.compress(b'wrong' if corrupt else self.data))
        self.z=self.r/('bad.zip' if corrupt else 'test.zip')
        write_package({'camera/SamsungCamera.apk':b'camera','vendor/lib64/hw/test.so':b'audio','xzdec':b'#!/bin/sh\nexec xz "$@"\n'},xz,self.z)
        with zipfile.ZipFile(self.z) as z:
            script=z.read('META-INF/com/google/android/update-binary').decode()
        mapping={'/dev/block/by-name/':str(self.r)+'/', '/proc/self/fd/$fd':'/dev/stdout','/proc/mounts':'/dev/null','/tmp/m30sr13.':str(self.r)+'/stage.', '/tmp/m30s-r13.log':str(self.r)+'/log', '[ -b ':'[ -f ',
        '95a51c57d70358209ba9ef003285eb77248d04f66fb3d14ffb16a95bbbe12190':digest(self.boot),
        'd0bf714d0bde10307d3e6501ed3c29e063a8af9578a0ac406176137210cd90a1':digest(self.man),
        raw:hashlib.sha256(self.data).hexdigest(),'v=$d/vendor':'v='+str(self.v),'s=$d/root':'s='+str(self.r/'sys-tree')}
        for old,new in mapping.items():
            assert old in script
            script=script.replace(old,new)
        self.script='''
id(){ echo 0; }
getprop(){ case "$1" in ro.twrp.version) echo recovery;; ro.product.device) echo m30s;; *) echo SM-M307F;; esac; }
blockdev(){ case "$2" in */system) echo 5033164800;; *) echo 629145600;; esac; }
mount(){ :; }
umount(){ :; }
chcon(){ :; }
chown(){ :; }
sync(){ :; }
''' + script

    def run_install(self,success):
        result=subprocess.run(['sh','-c',self.script,'installer','3','1',str(self.z)],capture_output=True,text=True)
        self.assertEqual(result.returncode==0,success,result.stdout+result.stderr)
        self.assertEqual(self.boot.read_bytes(),b'boot')

    def test_new(self):
        self.run_install(True)
        self.assertEqual(self.sys.read_bytes(),self.data)
        self.assertEqual((self.app/'SamsungCamera/SamsungCamera.apk').read_bytes(),b'camera')
        self.assertEqual(self.bt.read_bytes(),b'audio')

    def test_existing(self):
        self.bt.write_bytes(b'audio')
        self.run_install(True)
        self.assertEqual(self.bt.read_bytes(),b'audio')

    def test_conflict(self):
        self.bt.write_bytes(b'conflict')
        self.run_install(False)
        self.assertEqual(self.sys.read_bytes(),b'original')
        self.assertEqual(self.bt.read_bytes(),b'conflict')

    def test_bad_image(self):
        self.pack(True)
        self.run_install(False)
        self.assertEqual(self.sys.read_bytes(),b'original')

    def test_bad_vendor(self):
        self.man.write_bytes(b'other')
        self.run_install(False)
        self.assertEqual(self.sys.read_bytes(),b'original')

    def test_wrong_model(self):
        self.script=self.script.replace('echo SM-M307F','echo other')
        self.run_install(False)
        self.assertEqual(self.sys.read_bytes(),b'original')

    def test_rollback_vendor(self):
        self.script=self.script.replace('chcon(){ :;', 'chcon(){ [ "$1" != u:object_r:vendor_file:s0 ];')
        self.run_install(False)
        self.assertFalse(self.bt.exists())
        self.assertEqual(self.sys.read_bytes(),self.data)
