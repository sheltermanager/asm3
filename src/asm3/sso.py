"""
    Single sign-on module. Lets users login to the user interface with OpenID Connect.
    Should work with any provider that has a discovery document (Entra, Google, Okta, Keycloak, etc)
    Uses the authorization code flow with a client secret and PKCE.
    We never create users, the SSOEmailClaim claim has to match the email address
    of an existing user account that has single sign-on turned on.
"""

import asm3.al
import asm3.cachedisk
import asm3.configuration
import asm3.utils

from asm3.sitedefs import BASE_URL
from asm3.typehints import Database, Dict

import base64
import hashlib
import secrets
import time
import urllib.parse

import requests

STATE_TTL = 600 # seconds the user has to sign in at the provider
METADATA_TTL = 86400 # seconds to cache the provider's discovery document for
CLOCK_SKEW = 120 # seconds our clock and the provider's can be apart
HTTP_TIMEOUT = 10 # seconds to wait for the provider to answer

class SSOError(Exception):
    """ Raised when a single sign-on attempt cannot be completed """
    pass

def enabled(dbo: Database) -> bool:
    """
    Returns True if single sign-on is turned on and has everything it needs to work.
    """
    return asm3.configuration.sso_enabled(dbo) and \
        asm3.configuration.sso_issuer(dbo) != "" and \
        asm3.configuration.sso_client_id(dbo) != "" and \
        asm3.configuration.sso_client_secret(dbo) != ""

def redirect_uri() -> str:
    """
    Returns the URL the provider sends the user back to after sign in.
    This has to be registered with the provider.
    """
    return "%s/login_sso_callback" % BASE_URL

def _issuer(dbo: Database) -> str:
    return asm3.configuration.sso_issuer(dbo).rstrip("/")

def _check_https(url: str, name: str) -> None:
    if not str(url).startswith("https://"):
        raise SSOError("%s is not a https URL: %s" % (name, url))

def get_metadata(dbo: Database) -> Dict:
    """
    Returns the provider's discovery document. It is cached so that
    we don't have to fetch it for every login.
    """
    issuer = _issuer(dbo)
    cached = asm3.cachedisk.get("sso_metadata", dbo.name(), expectedtype=dict)
    if cached is not None and cached.get("issuer", "") == issuer:
        return cached
    _check_https(issuer, "issuer")
    r = requests.get("%s/.well-known/openid-configuration" % issuer, timeout=HTTP_TIMEOUT)
    if r.status_code != 200:
        raise SSOError("discovery document request returned HTTP %s" % r.status_code)
    doc = r.json()
    # The provider must identify itself as the issuer we were given
    if str(doc.get("issuer", "")).rstrip("/") != issuer:
        raise SSOError("discovery document issuer '%s' does not match '%s'" % (doc.get("issuer", ""), issuer))
    metadata = {
        "issuer": issuer,
        "authorization_endpoint": doc.get("authorization_endpoint", ""),
        "token_endpoint": doc.get("token_endpoint", "")
    }
    _check_https(metadata["authorization_endpoint"], "authorization_endpoint")
    _check_https(metadata["token_endpoint"], "token_endpoint")
    asm3.cachedisk.put("sso_metadata", dbo.name(), metadata, METADATA_TTL)
    return metadata

def start(dbo: Database, database: str = "", target: str = "", mobile: bool = False) -> Dict:
    """
    Starts a single sign-on attempt.
    database: The database/account as it was given to the login screen
    target: The page to go to after a successful login
    mobile: True if the attempt started at the mobile login screen
    Returns a dict containing "state" and the "url" to send the user to.
    The caller should put state in a cookie so the callback can check 
    it is talking to the same browser.
    """
    metadata = get_metadata(dbo)
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).decode("ascii").rstrip("=")
    asm3.cachedisk.put(state, "sso", { "database": database, "nonce": nonce, "verifier": verifier,
        "target": target, "mobile": mobile }, STATE_TTL)
    params = {
        "response_type":            "code",
        "client_id":                asm3.configuration.sso_client_id(dbo),
        "redirect_uri":             redirect_uri(),
        "scope":                    "openid profile email",
        "state":                    state,
        "nonce":                    nonce,
        "code_challenge":           challenge,
        "code_challenge_method":    "S256"
    }
    sep = "?"
    if metadata["authorization_endpoint"].find("?") != -1: sep = "&"
    return { "state": state, "url": "%s%s%s" % (metadata["authorization_endpoint"], sep, urllib.parse.urlencode(params)) }

def pop_state(state: str) -> Dict:
    """
    Returns what was stored by start() for state and removes it so that it can only be used once.
    Returns None if state is unknown or has expired.
    """
    if state is None or state == "": return None
    info = asm3.cachedisk.get(state, "sso", expectedtype=dict)
    if info is not None: asm3.cachedisk.delete(state, "sso")
    return info

def decode_id_token(token: str) -> Dict:
    """
    Returns the claims from an ID token.
    The signature is not checked. We only read ID tokens that we got
    straight from the provider's token endpoint over TLS and OpenID Connect Core
    (section 3.1.3.7) allows TLS to stand in for the signature check when you do that, 
    which saves us needing a JWT/crypto library.
    Do not use this for a token that came from anywhere else.
    """
    parts = str(token).split(".")
    if len(parts) != 3:
        raise SSOError("ID token is not a JWT")
    payload = parts[1]
    payload += "=" * (-len(payload) % 4)
    try:
        claims = asm3.utils.json_parse(base64.urlsafe_b64decode(payload.encode("ascii")).decode("utf-8"))
    except Exception as err:
        raise SSOError("ID token payload could not be read: %s" % err)
    if not isinstance(claims, dict):
        raise SSOError("ID token payload is not an object")
    return claims

def validate_claims(claims: Dict, issuer: str, clientid: str, nonce: str) -> None:
    """
    Checks that an ID token was issued by our provider, for us, for this
    sign in attempt and has not expired. Raises SSOError if it was not.
    """
    if str(claims.get("iss", "")).rstrip("/") != issuer.rstrip("/"):
        raise SSOError("ID token issuer '%s' does not match '%s'" % (claims.get("iss", ""), issuer))
    aud = claims.get("aud", "")
    if isinstance(aud, list):
        if clientid not in aud:
            raise SSOError("ID token audience does not include our client id")
        if len(aud) > 1 and claims.get("azp", "") != clientid:
            raise SSOError("ID token has multiple audiences and was not issued to our client id")
    elif aud != clientid:
        raise SSOError("ID token audience does not match our client id")
    try:
        exp = float(claims.get("exp", 0))
    except Exception:
        exp = 0
    if exp + CLOCK_SKEW < time.time():
        raise SSOError("ID token has expired")
    if nonce == "" or claims.get("nonce", "") != nonce:
        raise SSOError("ID token nonce does not match")

def get_claims(dbo: Database, code: str, info: Dict) -> Dict:
    """
    Swaps the authorization code the provider sent back for an ID token
    and returns its claims once they have been checked.
    code: The authorization code
    info: The dict from pop_state()
    """
    metadata = get_metadata(dbo)
    clientid = asm3.configuration.sso_client_id(dbo)
    r = requests.post(metadata["token_endpoint"], timeout=HTTP_TIMEOUT, data={
        "grant_type":       "authorization_code",
        "code":             code,
        "redirect_uri":     redirect_uri(),
        "client_id":        clientid,
        "client_secret":    asm3.configuration.sso_client_secret(dbo),
        "code_verifier":    info["verifier"]
    })
    if r.status_code != 200:
        raise SSOError("token request returned HTTP %s: %s" % (r.status_code, r.text[0:500]))
    token = r.json().get("id_token", "")
    if token == "":
        raise SSOError("token response did not contain an ID token")
    claims = decode_id_token(token)
    validate_claims(claims, metadata["issuer"], clientid, info["nonce"])
    return claims

def email_from_claims(dbo: Database, claims: Dict) -> str:
    """
    Returns the email address the claims are for, or an empty string
    if the claim we use for it was not sent.
    """
    claim = asm3.configuration.sso_email_claim(dbo)
    if claim == "": claim = asm3.configuration.DEFAULTS["SSOEmailClaim"]
    email = claims.get(claim, "")
    if not isinstance(email, str): return ""
    return email.strip()

