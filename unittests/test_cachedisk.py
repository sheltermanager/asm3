
import os, shutil, tempfile, unittest
from unittest import mock

import base

import asm3.cachedisk

WEB_USER = (12345, 12346)
ROOT = (0, 0)

class TestCacheDisk(unittest.TestCase):

    def setUp(self):
        self.cachedir = tempfile.mkdtemp()
        self.dbdir = os.path.join(self.cachedir, "testdb")
        p = mock.patch("asm3.cachedisk.DISK_CACHE", self.cachedir)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(shutil.rmtree, self.cachedir)

    def put_as(self, euid, cacheowner):
        """ 
        Puts a value in the cache as user euid, where the cache folder is owned by cacheowner. 
        Returns a dictionary of the paths that had their owner changed.
        """
        owners = { self.cachedir: cacheowner }
        changed = {}
        def lchown(path, uid, gid):
            owners[path] = changed[path] = (uid, gid)
        with mock.patch("asm3.cachedisk.os.geteuid", return_value=euid), \
            mock.patch("asm3.cachedisk.os.lchown", side_effect=lchown), \
            mock.patch("asm3.cachedisk._get_owner", side_effect=lambda path: owners.get(path, (euid, euid))):
            asm3.cachedisk.put("key", "testdb", "value", 60)
        self.assertEqual("value", asm3.cachedisk.get("key", "testdb"))
        return changed

    def test_failed_write_keeps_entry(self):
        asm3.cachedisk.put("key", "testdb", "value", 60)
        asm3.cachedisk.put("key", "testdb", lambda: "can't be pickled", 60)
        self.assertEqual("value", asm3.cachedisk.get("key", "testdb"))
        self.assertEqual(1, len(os.listdir(self.dbdir)))

    @unittest.skipIf(os.geteuid() == 0, "root can write to every file")
    def test_replaces_entry_without_write_permission(self):
        """ An entry of another user is one that we can read, but can't write to """
        asm3.cachedisk.put("key", "testdb", "old", 60)
        os.chmod(asm3.cachedisk._getfilename("key", "testdb"), 0o444)
        asm3.cachedisk.put("key", "testdb", "new", 60)
        self.assertEqual("new", asm3.cachedisk.get("key", "testdb"))

    def test_root_gives_entries_to_cache_owner(self):
        fname = asm3.cachedisk._getfilename("key", "testdb")
        self.assertEqual({ self.dbdir: WEB_USER, fname: WEB_USER }, self.put_as(0, WEB_USER))

    def test_root_keeps_entries_in_root_cache(self):
        self.assertEqual({}, self.put_as(0, ROOT))

    def test_web_user_does_not_change_owner(self):
        self.assertEqual({}, self.put_as(WEB_USER[0], WEB_USER))

    @unittest.skipUnless(os.geteuid() == 0, "needs root to change file owners")
    def test_root_gives_entries_to_cache_owner_on_disk(self):
        os.chown(self.cachedir, *WEB_USER)
        asm3.cachedisk.put("key", "testdb", "value", 60)
        for path in (self.dbdir, asm3.cachedisk._getfilename("key", "testdb")):
            st = os.stat(path)
            self.assertEqual(WEB_USER, (st.st_uid, st.st_gid))
