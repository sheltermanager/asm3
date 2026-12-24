
import base64, json, time, unittest
from unittest import mock
from unittests import base

import asm3.cachedisk
import asm3.configuration
import asm3.sso

ISSUER = "https://idp.example.com/tenant/v2.0"
CLIENT_ID = "asmclient"

METADATA = {
    "issuer": ISSUER,
    "authorization_endpoint": ISSUER + "/authorize",
    "token_endpoint": ISSUER + "/token"
}

def b64(d):
    return base64.urlsafe_b64encode(json.dumps(d).encode("utf-8")).decode("ascii").rstrip("=")

def id_token(claims):
    return "%s.%s.signature" % (b64({ "alg": "RS256" }), b64(claims))

def good_claims(nonce="n1"):
    return { "iss": ISSUER, "aud": CLIENT_ID, "exp": time.time() + 300, "nonce": nonce, "preferred_username": "Jane@example.com" }

class FakeResponse(object):
    def __init__(self, status_code, body):
        self.status_code = status_code
        self.body = body
        self.text = json.dumps(body)
    def json(self):
        return self.body

class TestSSO(unittest.TestCase):

    def setUp(self):
        dbo = base.get_dbo()
        asm3.configuration.cset(dbo, "SSOEnabled", "Yes")
        asm3.configuration.cset(dbo, "SSOIssuer", ISSUER + "/")
        asm3.configuration.cset(dbo, "SSOClientID", CLIENT_ID)
        asm3.configuration.cset(dbo, "SSOClientSecret", "secret")
        asm3.configuration.cset(dbo, "SSOEmailClaim", "preferred_username")
        asm3.cachedisk.delete("sso_metadata", dbo.name())

    def tearDown(self):
        dbo = base.get_dbo()
        for k in ( "SSOEnabled", "SSOIssuer", "SSOClientID", "SSOClientSecret", "SSOEmailClaim" ):
            base.execute("DELETE FROM configuration WHERE ItemName = '%s'" % k)
        asm3.configuration.invalidate_config_cache(dbo)
        asm3.cachedisk.delete("sso_metadata", dbo.name())

    def test_enabled(self):
        dbo = base.get_dbo()
        self.assertTrue(asm3.sso.enabled(dbo))
        asm3.configuration.cset(dbo, "SSOClientSecret", "")
        self.assertFalse(asm3.sso.enabled(dbo))
        asm3.configuration.cset(dbo, "SSOClientSecret", "secret")
        asm3.configuration.cset(dbo, "SSOEnabled", "No")
        self.assertFalse(asm3.sso.enabled(dbo))

    def test_get_metadata(self):
        dbo = base.get_dbo()
        with mock.patch("asm3.sso.requests.get", return_value=FakeResponse(200, METADATA)) as g:
            self.assertEqual(asm3.sso.get_metadata(dbo)["token_endpoint"], ISSUER + "/token")
            # Second call comes from the cache
            asm3.sso.get_metadata(dbo)
            self.assertEqual(g.call_count, 1)
            self.assertEqual(g.call_args[0][0], ISSUER + "/.well-known/openid-configuration")

    def test_get_metadata_wrong_issuer(self):
        dbo = base.get_dbo()
        doc = dict(METADATA, issuer="https://evil.example.com")
        with mock.patch("asm3.sso.requests.get", return_value=FakeResponse(200, doc)):
            self.assertRaises(asm3.sso.SSOError, asm3.sso.get_metadata, dbo)

    def test_get_metadata_not_https(self):
        dbo = base.get_dbo()
        doc = dict(METADATA, token_endpoint="http://idp.example.com/token")
        with mock.patch("asm3.sso.requests.get", return_value=FakeResponse(200, doc)):
            self.assertRaises(asm3.sso.SSOError, asm3.sso.get_metadata, dbo)
        asm3.configuration.cset(dbo, "SSOIssuer", "http://idp.example.com")
        self.assertRaises(asm3.sso.SSOError, asm3.sso.get_metadata, dbo)

    def test_start_and_pop_state(self):
        dbo = base.get_dbo()
        with mock.patch("asm3.sso.requests.get", return_value=FakeResponse(200, METADATA)):
            attempt = asm3.sso.start(dbo, "db", "animal?id=1", True)
        self.assertTrue(attempt["url"].startswith(ISSUER + "/authorize?"))
        self.assertIn("client_id=" + CLIENT_ID, attempt["url"])
        self.assertIn("code_challenge_method=S256", attempt["url"])
        self.assertIn("state=" + attempt["state"], attempt["url"])
        info = asm3.sso.pop_state(attempt["state"])
        self.assertEqual(info["database"], "db")
        self.assertEqual(info["target"], "animal?id=1")
        self.assertTrue(info["mobile"])
        self.assertIn("nonce=" + info["nonce"], attempt["url"])
        # State can only be used once
        self.assertIsNone(asm3.sso.pop_state(attempt["state"]))
        self.assertIsNone(asm3.sso.pop_state(""))
        self.assertIsNone(asm3.sso.pop_state("unknown"))

    def test_decode_id_token(self):
        self.assertEqual(asm3.sso.decode_id_token(id_token({ "sub": "abc" }))["sub"], "abc")
        self.assertRaises(asm3.sso.SSOError, asm3.sso.decode_id_token, "notajwt")
        self.assertRaises(asm3.sso.SSOError, asm3.sso.decode_id_token, "a.!!!.c")
        self.assertRaises(asm3.sso.SSOError, asm3.sso.decode_id_token, "a.%s.c" % b64([ 1, 2 ]))

    def test_validate_claims(self):
        asm3.sso.validate_claims(good_claims(), ISSUER, CLIENT_ID, "n1")
        asm3.sso.validate_claims(dict(good_claims(), aud=[ CLIENT_ID ]), ISSUER, CLIENT_ID, "n1")
        asm3.sso.validate_claims(dict(good_claims(), aud=[ CLIENT_ID, "other" ], azp=CLIENT_ID), ISSUER, CLIENT_ID, "n1")
        bad = [
            dict(good_claims(), iss="https://evil.example.com"),
            dict(good_claims(), aud="other"),
            dict(good_claims(), aud=[ "other" ]),
            dict(good_claims(), aud=[ CLIENT_ID, "other" ]),
            dict(good_claims(), exp=time.time() - 3600),
            dict(good_claims(), exp="never"),
            dict(good_claims(), nonce="n2")
        ]
        for c in bad:
            self.assertRaises(asm3.sso.SSOError, asm3.sso.validate_claims, c, ISSUER, CLIENT_ID, "n1")
        self.assertRaises(asm3.sso.SSOError, asm3.sso.validate_claims, dict(good_claims(), nonce=""), ISSUER, CLIENT_ID, "")

    def test_get_claims(self):
        dbo = base.get_dbo()
        info = { "nonce": "n1", "verifier": "v1" }
        with mock.patch("asm3.sso.requests.get", return_value=FakeResponse(200, METADATA)):
            with mock.patch("asm3.sso.requests.post", return_value=FakeResponse(200, { "id_token": id_token(good_claims()) })) as p:
                claims = asm3.sso.get_claims(dbo, "code1", info)
                self.assertEqual(claims["preferred_username"], "Jane@example.com")
                self.assertEqual(p.call_args[0][0], ISSUER + "/token")
                self.assertEqual(p.call_args[1]["data"]["code"], "code1")
                self.assertEqual(p.call_args[1]["data"]["code_verifier"], "v1")
            with mock.patch("asm3.sso.requests.post", return_value=FakeResponse(400, { "error": "invalid_grant" })):
                self.assertRaises(asm3.sso.SSOError, asm3.sso.get_claims, dbo, "code1", info)
            with mock.patch("asm3.sso.requests.post", return_value=FakeResponse(200, { "access_token": "x" })):
                self.assertRaises(asm3.sso.SSOError, asm3.sso.get_claims, dbo, "code1", info)
            with mock.patch("asm3.sso.requests.post", return_value=FakeResponse(200, { "id_token": id_token(good_claims("other")) })):
                self.assertRaises(asm3.sso.SSOError, asm3.sso.get_claims, dbo, "code1", info)

    def test_email_from_claims(self):
        dbo = base.get_dbo()
        self.assertEqual(asm3.sso.email_from_claims(dbo, good_claims()), "Jane@example.com")
        self.assertEqual(asm3.sso.email_from_claims(dbo, { "email": "jane@example.com" }), "")
        self.assertEqual(asm3.sso.email_from_claims(dbo, { "preferred_username": 42 }), "")
        asm3.configuration.cset(dbo, "SSOEmailClaim", "email")
        self.assertEqual(asm3.sso.email_from_claims(dbo, { "email": " jane@example.com " }), "jane@example.com")

