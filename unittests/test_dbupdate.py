
import unittest
from unittest import mock
from unittests import base

import asm3.configuration
import asm3.dbupdate
from asm3.dbms.base import ResultRow

class TestDBUpdate(unittest.TestCase):

    def test_diagnostic(self):
        asm3.dbupdate.diagnostic(base.get_dbo())

    def test_fix_preferred_photos(self):
        asm3.dbupdate.fix_preferred_photos(base.get_dbo())

    def test_replace_html_entities(self):
        asm3.dbupdate.replace_html_entities(base.get_dbo())

class TestDBUpdateVersion(unittest.TestCase):
    """ Tests how the update functions read DBV. Uses a mock database and never runs an update. """

    ENTRY_POINTS = ( "check_for_updates", "perform_updates", "perform_updates_stdout" )

    def setUp(self):
        self.config = [ ("DBV", "3100") ] # rows in the configuration table
        self.history = None               # IDs in the dbupdates table, None if it does not exist
        self.dbo = mock.Mock()
        self.dbo.query.side_effect = self.query
        self.dbo.query_list.side_effect = lambda sql: list(self.history)
        self.dbo.execute_dbupdate.side_effect = self.execute_dbupdate
        self.dbo.ddl_add_table_column.return_value = "column"
        self.dbo.ddl_add_table.return_value = "CREATE TABLE dbupdates"
        self.cacheget = self.patch("asm3.cachedisk.get", return_value=None)
        self.cachedelete = self.patch("asm3.cachedisk.delete")
        self.patch("asm3.cachedisk.put")
        self.patch("asm3.dbupdate._dbupdates_list", return_value=[ 3099, 3100, 3101 ])
        self.runupdates = self.patch("asm3.dbupdate._dbupdates_exec", return_value=(0, 0))

    def patch(self, target, **kwargs):
        p = mock.patch(target, **kwargs)
        self.addCleanup(p.stop)
        return p.start()

    def query(self, sql, params=None, limit=0):
        if sql == "SELECT ID FROM dbupdates":
            if self.history is None: raise Exception("no such table: dbupdates")
            return []
        rows = self.config
        if params is None:
            # The full read done by configuration.get_map
            self.assertEqual("SELECT ItemName, ItemValue FROM configuration ORDER BY ItemName", sql)
        else:
            self.assertEqual("SELECT ItemName, ItemValue FROM configuration WHERE ItemName = ? ORDER BY ItemName", sql)
            self.assertEqual([ "DBV" ], params)
            # Compare without case, as MySQL does by default
            rows = [ r for r in rows if r[0].lower() == "dbv" ]
        return [ ResultRow(ITEMNAME=k, ITEMVALUE=v) for k, v in rows ]

    def execute_dbupdate(self, sql, params=None):
        if sql.startswith("CREATE TABLE"):
            self.history = []
        else:
            self.history.append(params[0])

    def assert_seeded_from_database(self):
        for name in self.ENTRY_POINTS:
            with self.subTest(name):
                self.history = None
                getattr(asm3.dbupdate, name)(self.dbo)
                self.assertEqual([ 3099, 3100 ], self.history)

    def test_cached_config_without_dbv(self):
        self.cacheget.return_value = { "Organisation": "Test" }
        self.assert_seeded_from_database()

    def test_cached_dbv_too_high(self):
        self.cacheget.return_value = { "DBV": "3101" }
        self.assert_seeded_from_database()

    def test_failed_read_does_not_create_history(self):
        self.cacheget.return_value = { "DBV": "3101" }
        self.dbo.query.side_effect = Exception("read failed")
        for name in self.ENTRY_POINTS:
            with self.subTest(name):
                with self.assertRaisesRegex(Exception, "read failed"):
                    getattr(asm3.dbupdate, name)(self.dbo)
                self.dbo.execute_dbupdate.assert_not_called()
                self.runupdates.assert_not_called()

    def test_existing_history_unchanged(self):
        # 3100 failed previously, so it must still be outstanding
        self.config = [ ("DBV", "3101") ]
        self.history = [ 3099, 3101 ]
        self.assertTrue(asm3.dbupdate.check_for_updates(self.dbo))
        asm3.dbupdate.perform_updates(self.dbo)
        asm3.dbupdate.perform_updates_stdout(self.dbo)
        self.assertEqual([ 3099, 3101 ], self.history)
        self.dbo.execute_dbupdate.assert_not_called()

    def test_stale_cache_does_not_lower_dbv(self):
        self.cacheget.return_value = {}
        self.history = [ 3100 ]
        self.runupdates.return_value = (3099, 0)
        self.assertEqual((3100, 0), asm3.dbupdate.perform_updates(self.dbo))
        self.dbo.execute.assert_not_called()

    def test_reported_version_is_fresh(self):
        # Another process updates DBV while the updates are running
        self.cacheget.return_value = { "DBV": "3100" }
        self.history = [ 3099, 3100 ]
        def run(dbo):
            self.config = [ ("DBV", "3101") ]
            return 0, 1
        self.runupdates.side_effect = run
        self.assertEqual((3101, 1), asm3.dbupdate.perform_updates(self.dbo))

    def test_successful_update_writes_dbv(self):
        self.history = [ 3099, 3100 ]
        self.runupdates.return_value = (3101, 0)
        self.dbo.escape_xss.side_effect = lambda s: s
        for name in ( "perform_updates", "perform_updates_stdout" ):
            with self.subTest(name):
                self.dbo.execute.reset_mock()
                getattr(asm3.dbupdate, name)(self.dbo)
                self.assertEqual([
                    mock.call("DELETE FROM configuration WHERE ItemName LIKE ?", [ "DBV" ], override_lock=True),
                    mock.call("INSERT INTO configuration (ItemName, ItemValue) VALUES (?, ?)", ("DBV", "3101"), override_lock=True)
                ], self.dbo.execute.call_args_list)

    def test_dbv_write(self):
        asm3.configuration.dbv(self.dbo, 3101)
        self.assertEqual(2, self.dbo.execute.call_count)
        for c in self.dbo.execute.call_args_list:
            self.assertTrue(c[1]["override_lock"])
        self.dbo.escape_xss.assert_called_once_with("3101")
        self.cachedelete.assert_called_once()

    def test_dbv_values(self):
        for rows, expected in (
            ([], 2870),
            ([ ("dbv", "3100") ], 2870),
            ([ ("DBV", "3100") ], 3100),
            ([ ("DBV", "3100"), ("dbv", "3099") ], 3100),
            ([ ("DBV", "3099"), ("DBV", "3100") ], 3100),
            ([ ("DBV", None) ], 0),
            ([ ("DBV", "") ], 0),
            ([ ("DBV", "invalid") ], 0)
        ):
            with self.subTest(rows=rows):
                self.config = rows
                self.assertEqual(expected, asm3.configuration.dbv(self.dbo))

