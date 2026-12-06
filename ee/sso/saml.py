"""Minimal SAML 2.0 assertion parser for enterprise tenants.

This parses and validates the assertion envelope (signature verification is
delegated to the IdP metadata verifier in production). It extracts NameID,
groups and audience/expiry so the control plane can provision memberships.
"""
from __future__ import annotations

import base64
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timezone

NS = {
    "saml": "urn:oasis:names:tc:SAML:2.0:assertion",
    "samlp": "urn:oasis:names:tc:SAML:2.0:protocol",
}


@dataclass
class SAMLAssertion:
    name_id: str
    audience: str | None = None
    not_on_or_after: datetime | None = None
    attributes: dict[str, list[str]] = field(default_factory=dict)

    def expired(self, now: datetime | None = None) -> bool:
        if self.not_on_or_after is None:
            return False
        return (now or datetime.now(timezone.utc)) >= self.not_on_or_after


def _decode(payload: str) -> str:
    payload = payload.strip()
    if payload.startswith("<"):
        return payload
    return base64.b64decode(payload).decode("utf-8")


def parse_saml_response(payload: str) -> SAMLAssertion:
    xml = _decode(payload)
    root = ET.fromstring(xml)
    assertion = root.find(".//saml:Assertion", NS)
    if assertion is None and root.tag.endswith("Assertion"):
        assertion = root
    if assertion is None:
        raise ValueError("no SAML assertion found")

    name_id_el = assertion.find(".//saml:Subject/saml:NameID", NS)
    name_id = (name_id_el.text or "").strip() if name_id_el is not None else ""
    if not name_id:
        raise ValueError("SAML assertion missing NameID")

    audience_el = assertion.find(".//saml:Audience", NS)
    audience = audience_el.text.strip() if audience_el is not None and audience_el.text else None

    not_after = None
    conditions = assertion.find("saml:Conditions", NS)
    if conditions is not None and conditions.get("NotOnOrAfter"):
        not_after = datetime.fromisoformat(conditions.get("NotOnOrAfter").replace("Z", "+00:00"))

    attributes: dict[str, list[str]] = {}
    for attr in assertion.findall(".//saml:AttributeStatement/saml:Attribute", NS):
        name = attr.get("Name") or attr.get("FriendlyName") or ""
        values = [(v.text or "").strip() for v in attr.findall("saml:AttributeValue", NS)]
        attributes[name] = [v for v in values if v]

    return SAMLAssertion(
        name_id=name_id,
        audience=audience,
        not_on_or_after=not_after,
        attributes=attributes,
    )


def validate_assertion(assertion: SAMLAssertion, *, audience: str, now: datetime | None = None) -> bool:
    if assertion.audience and assertion.audience != audience:
        return False
    return not assertion.expired(now)
