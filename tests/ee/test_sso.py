import base64
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from ee.sso.oidc import OIDCConfig, map_role, verify_oidc_token
from ee.sso.saml import parse_saml_response, validate_assertion

SECRET = "sso-test-secret"


def config() -> OIDCConfig:
    return OIDCConfig(
        issuer="https://idp.example.com",
        audience="meridian",
        client_id="client",
        jwks_url="https://idp.example.com/jwks",
        algorithms=["HS256"],
    )


def token(**overrides):
    now = datetime.now(UTC)
    claims = {
        "iss": "https://idp.example.com",
        "aud": "meridian",
        "sub": "user-1",
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "groups": ["meridian-analysts"],
        **overrides,
    }
    return jwt.encode(claims, SECRET, algorithm="HS256")


def test_oidc_verifies_and_maps_role():
    claims = verify_oidc_token(token(), SECRET, config())
    assert claims["sub"] == "user-1"
    assert map_role(claims["groups"]) == "analyst"


def test_oidc_rejects_wrong_audience_and_expiry():
    with pytest.raises(jwt.InvalidTokenError):
        verify_oidc_token(token(aud="other"), SECRET, config())
    expired = token(exp=datetime.now(UTC) - timedelta(minutes=5))
    with pytest.raises(jwt.ExpiredSignatureError):
        verify_oidc_token(expired, SECRET, config())


def test_role_mapping_prefers_highest_role():
    assert map_role(["meridian-viewers", "meridian-admins", "meridian-analysts"]) == "admin"
    assert map_role([]) == "viewer"
    assert map_role(["unknown"]) == "viewer"


SAML = """<samlp:Response xmlns:samlp="urn:oasis:names:tc:SAML:2.0:protocol"
  xmlns:saml="urn:oasis:names:tc:SAML:2.0:assertion">
  <saml:Assertion>
    <saml:Conditions NotOnOrAfter="2999-01-01T00:00:00Z">
      <saml:AudienceRestriction><saml:Audience>meridian</saml:Audience></saml:AudienceRestriction>
    </saml:Conditions>
    <saml:Subject><saml:NameID>user@example.com</saml:NameID></saml:Subject>
    <saml:AttributeStatement>
      <saml:Attribute Name="groups"><saml:AttributeValue>meridian-admins</saml:AttributeValue></saml:Attribute>
    </saml:AttributeStatement>
  </saml:Assertion>
</samlp:Response>"""


def test_saml_parse_and_validate():
    assertion = parse_saml_response(base64.b64encode(SAML.encode()).decode())
    assert assertion.name_id == "user@example.com"
    assert assertion.attributes["groups"] == ["meridian-admins"]
    assert validate_assertion(assertion, audience="meridian") is True
    assert validate_assertion(assertion, audience="other") is False
    assert assertion.expired() is False
