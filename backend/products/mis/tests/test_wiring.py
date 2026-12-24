"""
MIS IS WIRED (2026-12-21): its Home endpoint answers the organisation's
owner, and a stranger to the organisation gets 404 (cross-tenant = not found).
"""

from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from config.routers import current_tenant_db
from conftest import TEST_TENANT_ALIAS
from core.accounts.models import User
from core.organizations.models import ActivationCode, Organization
from core.organizations.services import sign_up

pytestmark = [pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])]

PASSWORD = "correct horse battery staple"


@pytest.fixture
def org():
    ActivationCode.objects.create(code="CODE-MIS")
    result = sign_up(
        activation_code="CODE-MIS",
        organization_name="Apex Motors",
        email="owner@mis.test",
        password=PASSWORD,
    )
    Organization.objects.filter(pk=result.organization.pk).update(db_name=TEST_TENANT_ALIAS)
    token = current_tenant_db.set(TEST_TENANT_ALIAS)
    try:
        yield Organization.objects.get(pk=result.organization.pk)
    finally:
        current_tenant_db.reset(token)


def home(org):
    return f"/api/v1/orgs/{org.slug}/mis/dashboard/"


def client_for(email):
    client = APIClient()
    client.force_authenticate(user=User.objects.get(email=email))
    return client


def test_the_owner_opens_home(org):
    response = client_for("owner@mis.test").get(home(org))

    assert response.status_code == 200
    assert response.json()["app"] == "mis"


def test_a_stranger_gets_not_found(org):
    User.objects.create_user(email="stranger@mis.test", password=PASSWORD)

    response = client_for("stranger@mis.test").get(home(org))

    assert response.status_code == 404
