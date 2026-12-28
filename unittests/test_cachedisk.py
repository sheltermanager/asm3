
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

    def put_as(self, euid, cacheowner, chownerror=None):
        """
        Puts a value in the cache as user euid, where the cache folder is owned by cacheowner.
        Everything else belongs to euid. The owners are fakes that are kept by inode.
        If chownerror is given, changing an owner raises it.
        Returns a dictionary of the paths that had their owner changed.
        """
        stat, lstat = os.stat, os.lstat
        owners = { stat(self.cachedir).st_ino: cacheowner }
        changed = {}
        def fake(fn):
            def f(*args, **kwargs):
                st = list(fn(*args, **kwargs))
                st[4], st[5] = owners.get(st[1], (euid, euid))
                return os.stat_result(st)
            return f
        def lchown(path, uid, gid):
            if chownerror is not None: raise chownerror
            owners[lstat(path).st_ino] = changed[lstat(path).st_ino] = (uid, gid)
        with mock.patch("asm3.cachedisk.os.geteuid", return_value=euid), \
            mock.patch("asm3.cachedisk.os.lchown", side_effect=lchown), \
            mock.patch("asm3.cachedisk.os.stat", side_effect=fake(stat)), \
            mock.patch("asm3.cachedisk.os.lstat", side_effect=fake(lstat)):
            asm3.cachedisk.put("key", "testdb", "value", 60)
        paths = (self.dbdir, asm3.cachedisk._getfilename("key", "testdb"))
        return { p: changed[lstat(p).st_ino] for p in paths if os.path.lexists(p) and lstat(p).st_ino in changed }

    def link_db_folder(self):
        """ Makes the database's folder a symlink to a folder outside the cache """
        outside = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, outside)
        os.symlink(outside, self.dbdir)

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

    def test_root_saves_entry_if_owner_cannot_be_changed(self):
        self.assertEqual({}, self.put_as(0, WEB_USER, PermissionError("Operation not permitted")))
        self.assertEqual("value", asm3.cachedisk.get("key", "testdb"))

    def test_root_follows_symlink_to_cache(self):
        link = self.cachedir + ".link"
        os.symlink(self.cachedir, link)
        self.addCleanup(os.unlink, link)
        with mock.patch("asm3.cachedisk.DISK_CACHE", link):
            fname = asm3.cachedisk._getfilename("key", "testdb")
            self.assertEqual({ self.dbdir: WEB_USER, fname: WEB_USER }, self.put_as(0, WEB_USER))

    def test_root_keeps_entries_outside_cache(self):
        self.link_db_folder()
        self.assertEqual({}, self.put_as(0, WEB_USER))

    def test_root_keeps_hard_linked_file(self):
        """ A file outside the cache can also be a hard link inside the cache """
        fd, outside = tempfile.mkstemp()
        os.close(fd)
        self.addCleanup(os.unlink, outside)
        os.link(outside, self.dbdir)
        self.assertEqual({}, self.put_as(0, WEB_USER))

    def test_web_user_does_not_change_owner(self):
        self.assertEqual({}, self.put_as(WEB_USER[0], WEB_USER))

    @unittest.skipUnless(os.geteuid() == 0, "needs root to change file owners")
    def test_root_gives_entries_to_cache_owner_on_disk(self):
        os.chown(self.cachedir, *WEB_USER)
        asm3.cachedisk.put("key", "testdb", "value", 60)
        for path in (self.dbdir, asm3.cachedisk._getfilename("key", "testdb")):
            st = os.stat(path)
            self.assertEqual(WEB_USER, (st.st_uid, st.st_gid))

    @unittest.skipUnless(os.geteuid() == 0, "needs root to change file owners")
    def test_root_keeps_entries_outside_cache_on_disk(self):
        os.chown(self.cachedir, *WEB_USER)
        self.link_db_folder()
        asm3.cachedisk.put("key", "testdb", "value", 60)
        self.assertEqual(0, os.stat(asm3.cachedisk._getfilename("key", "testdb")).st_uid)

    @unittest.skipUnless(os.geteuid() == 0, "needs root to change file owners")
    def test_root_follows_symlink_to_cache_on_disk(self):
        os.chown(self.cachedir, *WEB_USER)
        link = self.cachedir + ".link"
        os.symlink(self.cachedir, link)
        self.addCleanup(os.unlink, link)
        with mock.patch("asm3.cachedisk.DISK_CACHE", link):
            asm3.cachedisk.put("key", "testdb", "value", 60)
            for path in (self.dbdir, asm3.cachedisk._getfilename("key", "testdb")):
                self.assertEqual(WEB_USER, (os.stat(path).st_uid, os.stat(path).st_gid))
