
import unittest
from unittests import base
import asm3.users
import asm3.utils
import web070 as web

class TestUsers(unittest.TestCase):

    def test_hash_password(self):
        self.assertEqual(asm3.users.hash_password("password", "plain"), "plain:password")
        self.assertEqual(asm3.users.hash_password("letmein", "md5"),  "md5:0d107d09f5bbe40cade3de5c71e9e9b7")
        self.assertEqual(asm3.users.hash_password("letmein", "md5java"), "md5java:d107d09f5bbe40cade3de5c71e9e9b7")
        hp = asm3.users.hash_password("guest", "pbkdf2")
        self.assertTrue(asm3.users.verify_password("guest", hp))

    def test_verify_password(self):
        self.assertTrue(asm3.users.verify_password("password", "plain:password"))
        self.assertTrue(asm3.users.verify_password("guest", "pbkdf2:sha1:kFppt9JrIHxSepxvgaAJyg==:10000:ccefde3e7ba22f81cd54b226b89443c1a89125826f18fa6b"))
        self.assertTrue(asm3.users.verify_password("letmein", "0d107d09f5bbe40cade3de5c71e9e9b7"))
        self.assertTrue(asm3.users.verify_password("letmein", "d107d09f5bbe40cade3de5c71e9e9b7"))
        self.assertTrue(asm3.users.verify_password("letmein", "md5java:d107d09f5bbe40cade3de5c71e9e9b7"))
        self.assertTrue(asm3.users.verify_password("letmein", "md5:0d107d09f5bbe40cade3de5c71e9e9b7"))

    def make_user(self, username, enablesso, email = "test@example.com"):
        data = {
            "username": username,
            "password": "letmein",
            "realname": "Test User",
            "email": email,
            "superuser": "1",
            "enablesso": str(enablesso)
        }
        post = asm3.utils.PostedData(data, "en")
        return asm3.users.insert_user_from_form(base.get_dbo(), "test", post)

    def test_authenticate_sso_user(self):
        dbo = base.get_dbo()
        uid = self.make_user("ssopass", 0)
        self.assertIsNotNone(asm3.users.authenticate(dbo, "ssopass", "letmein"))
        # Turning single sign-on on for the user stops their password working
        base.execute("UPDATE users SET EnableSSO = 1 WHERE ID = %d" % uid)
        self.assertIsNone(asm3.users.authenticate(dbo, "ssopass", "letmein"))
        asm3.users.delete_user(dbo, "test", uid)

    def test_update_user_from_form_sso(self):
        dbo = base.get_dbo()
        uid = self.make_user("ssoupdate", 1)
        # The flag is left alone when the form does not send it
        asm3.users.update_user_from_form(dbo, "test", asm3.utils.PostedData({ "userid": str(uid), "superuser": "1" }, "en"))
        self.assertEqual(1, dbo.query_int("SELECT EnableSSO FROM users WHERE ID = ?", [uid]))
        asm3.users.update_user_from_form(dbo, "test", asm3.utils.PostedData({ "userid": str(uid), "superuser": "1", "enablesso": "0" }, "en"))
        self.assertEqual(0, dbo.query_int("SELECT EnableSSO FROM users WHERE ID = ?", [uid]))
        asm3.users.delete_user(dbo, "test", uid)

    def test_check_sso_email(self):
        dbo = base.get_dbo()
        uid = self.make_user("ssocheck", 1, "jane@example.com")
        # Blank and duplicate emails are refused
        self.assertRaises(asm3.utils.ASMValidationError, self.make_user, "ssoblank", 1, "")
        self.assertRaises(asm3.utils.ASMValidationError, self.make_user, "ssodup", 1, "JANE@example.com")
        otherid = self.make_user("ssoother", 0, "jane@example.com")
        post = asm3.utils.PostedData({ "userid": str(otherid), "superuser": "1", "email": "jane@example.com", "enablesso": "1" }, "en")
        self.assertRaises(asm3.utils.ASMValidationError, asm3.users.update_user_from_form, dbo, "test", post)
        # but saving the same user again is fine
        post = asm3.utils.PostedData({ "userid": str(uid), "superuser": "1", "email": "jane@example.com", "enablesso": "1" }, "en")
        asm3.users.update_user_from_form(dbo, "test", post)
        asm3.users.delete_user(dbo, "test", uid)
        asm3.users.delete_user(dbo, "test", otherid)

    def test_update_user_settings_sso(self):
        dbo = base.get_dbo()
        ssoid = self.make_user("ssosettings", 1, "jane@example.com")
        passid = self.make_user("passsettings", 0, "bob@example.com")
        # sso users can't change their own email, everything else still saves
        asm3.users.update_user_settings(dbo, "ssosettings", "other@example.com", "Jane")
        self.assertEqual("jane@example.com", dbo.query_string("SELECT EmailAddress FROM users WHERE ID = ?", [ssoid]))
        self.assertEqual("Jane", dbo.query_string("SELECT RealName FROM users WHERE ID = ?", [ssoid]))
        asm3.users.update_user_settings(dbo, "passsettings", "other@example.com", "Bob")
        self.assertEqual("other@example.com", dbo.query_string("SELECT EmailAddress FROM users WHERE ID = ?", [passid]))
        asm3.users.delete_user(dbo, "test", ssoid)
        asm3.users.delete_user(dbo, "test", passid)

    def test_sso_login(self):
        dbo = base.get_dbo()
        ssoid = self.make_user("jane", 1, "Jane@example.com")
        passid = self.make_user("passonly", 0, "bob@example.com")
        def login(email, ip = "10.0.0.1"):
            return asm3.users.sso_login(dbo, web.utils.storage(), email, ip, "unittest", dbo.installpath)
        # Case doesn't matter
        session = web.utils.storage()
        self.assertEqual("jane", asm3.users.sso_login(dbo, session, "JANE@EXAMPLE.COM", "10.0.0.1", "unittest", dbo.installpath))
        self.assertEqual("jane", session.user)
        self.assertFalse(session.force2fa)
        # No user account is created for an unknown address
        self.assertEqual("FAIL", login("nobody@example.com"))
        self.assertEqual("FAIL", login(""))
        self.assertEqual(0, dbo.query_int("SELECT COUNT(*) FROM users WHERE EmailAddress LIKE 'nobody%'"))
        # User accounts that use a password cannot use single sign-on
        self.assertEqual("FAIL", login("bob@example.com"))
        # IP restrictions and disabled logins still apply
        base.execute("UPDATE users SET IPRestriction = '192.168.1.0/24' WHERE ID = %d" % ssoid)
        self.assertEqual("BADIP", login("jane@example.com"))
        self.assertEqual("jane", login("jane@example.com", "192.168.1.5"))
        base.execute("UPDATE users SET IPRestriction = '', DisableLogin = 1 WHERE ID = %d" % ssoid)
        self.assertEqual("FAIL", login("jane@example.com"))
        # Two sso users with the same email, neither gets in
        base.execute("UPDATE users SET DisableLogin = 0 WHERE ID = %d" % ssoid)
        dupid = self.make_user("jane2", 0, "jane@example.com")
        base.execute("UPDATE users SET EnableSSO = 1 WHERE ID = %d" % dupid)
        self.assertEqual("FAIL", login("jane@example.com"))
        asm3.users.delete_user(dbo, "test", dupid)
        self.assertEqual("jane", login("jane@example.com"))
        asm3.users.delete_user(dbo, "test", ssoid)
        asm3.users.delete_user(dbo, "test", passid)

