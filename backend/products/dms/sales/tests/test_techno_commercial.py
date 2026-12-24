"""
A TECHNO-COMMERCIAL DOCUMENT IS FOR A CUSTOMER, AND MAYBE ONE OF ITS QUOTATIONS (the owner,
2026-12-24): any customer, not only one with a confirmed site; the quotation is optional, and
decides the customer. It is filed where its customer is.
"""

from __future__ import annotations

import importlib
import uuid

import pytest
from django.apps import apps
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connections
from rest_framework.test import APIClient

from conftest import TEST_TENANT_ALIAS, a_customer, add_dealer
from core.accounts.models import User
from products.dms.sales import services
from products.dms.sales.models import TechnoCommercialDocument
from products.dms.sales.tests.test_quotes_without_enquiry import loose_quote
from products.dms.sales.tests.test_sales_permissions import (
    base,
    enquiry_of,
    org,  # noqa: F401 -- a fixture
    person,
    quote_on,
    tenant_db,  # noqa: F401 -- a fixture
)
from shared.base_models import people_scope, territory_scope

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

HOLDS = [f"dms.techno_commercial.{action}" for action in ("view", "create", "update")]


@pytest.fixture(autouse=True)
def _files(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


def a_file(name="stp.pdf"):
    return SimpleUploadedFile(name, b"%PDF-1.4", content_type="application/pdf")


def url(org, tail=""):  # noqa: F811
    return f"{base(org)}/techno-commercial/{tail}"


def customer_of(org, client, name):  # noqa: F811
    customer = a_customer(org.dealer.pk, name=name)
    customer.created_by_user_id = customer.owner_user_id = client.user_id
    customer.save()
    return customer


def quote_for(customer, client, **extra):
    with territory_scope(None), people_scope(None):
        return loose_quote(customer, actor=client.user_id, **extra)


def upload(org, client, **data):  # noqa: F811
    return client.post(url(org), {"title": "STP proposal", "file": a_file(), **data})


@pytest.mark.usefixtures("tenant_db")
class TestUploading:
    def test_to_a_customer_alone(self, org):  # noqa: F811
        client = person(org, *HOLDS)
        phoenix = customer_of(org, client, "Phoenix Mall")

        made = upload(org, client, customer=str(phoenix.pk), quotation="")

        assert made.status_code == 201, made.json()
        body = made.json()
        assert (body["customer"], body["customer_name"]) == (str(phoenix.pk), "Phoenix Mall")
        assert (body["quotation"], body["quote_number"]) == (None, "")

    def test_to_one_of_several_quotations(self, org):  # noqa: F811
        client = person(org, *HOLDS)
        phoenix = customer_of(org, client, "Phoenix Mall")
        quotes = [quote_for(phoenix, client, title=f"Quote {n}") for n in range(3)]

        body = upload(org, client, customer=str(phoenix.pk), quotation=str(quotes[1].pk)).json()

        assert body["quotation"] == str(quotes[1].pk)
        assert body["quote_number"] == quotes[1].quote_no
        assert body["customer_name"] == "Phoenix Mall"

    def test_a_quotation_brings_its_customer(self, org):  # noqa: F811
        client = person(org, *HOLDS)
        phoenix = customer_of(org, client, "Phoenix Mall")

        body = upload(org, client, quotation=str(quote_for(phoenix, client).pk)).json()

        assert body["customer"] == str(phoenix.pk)

    def test_to_nobody_is_a_general_document(self, org):  # noqa: F811
        body = upload(org, person(org, *HOLDS)).json()

        assert (body["customer"], body["customer_name"], body["quotation"]) == (None, "", None)

    def test_never_to_another_customers_quotation(self, org):  # noqa: F811
        client = person(org, *HOLDS)
        phoenix = customer_of(org, client, "Phoenix Mall")
        theirs = quote_for(customer_of(org, client, "Blue Hotels"), client)

        refused = upload(org, client, customer=str(phoenix.pk), quotation=str(theirs.pk))

        assert refused.status_code == 422
        assert "is not a quotation of Phoenix Mall" in refused.json()["detail"]
        assert not TechnoCommercialDocument.all_territories.exists()

    def test_is_filed_where_the_customer_is(self, org):  # noqa: F811
        owner = APIClient()
        owner.force_authenticate(user=User.objects.get(email="owner@apex.test"))
        phoenix = a_customer(org.dealer.pk, name="Phoenix Mall")

        body = upload(org, owner, customer=str(phoenix.pk)).json()

        assert body["territory_id"] == str(org.dealer.pk)


@pytest.mark.usefixtures("tenant_db")
class TestAnotherDealersRecords:
    def test_are_not_found_and_not_offered(self, org):  # noqa: F811
        client = person(org, *HOLDS)
        nashik = add_dealer(organization=org, name="Nashik Motors")
        theirs = a_customer(nashik.pk, name="Nashik Mall")
        quote = quote_for(theirs, client)  # their own, so only the dealer wall can refuse it

        assert upload(org, client, customer=str(theirs.pk)).status_code == 404
        assert upload(org, client, quotation=str(quote.pk)).status_code == 404
        choices = client.get(url(org, "choices/")).json()
        assert choices == {"customers": [], "quotations": []}


@pytest.mark.usefixtures("tenant_db")
class TestChoices:
    def test_every_quotation_of_a_customer_once_newest_first(self, org):  # noqa: F811
        client = person(org, *HOLDS)
        phoenix = customer_of(org, client, "Phoenix Mall")
        customer_of(org, client, "Blue Hotels")
        first, second = (quote_for(phoenix, client, title=f"Quote {n}") for n in (1, 2))
        with territory_scope(None), people_scope(None):
            revised = services.revise_quotation(
                enquiry_id=None, quote_id=first.pk, actor_user_id=client.user_id, reason="Price"
            )

        body = client.get(url(org, "choices/")).json()

        assert [c["name"] for c in body["customers"]] == ["Blue Hotels", "Phoenix Mall"]
        numbers = [q["quote_no"] for q in body["quotations"]]
        assert numbers == [revised.quote_no, second.quote_no]
        assert first.quote_no not in numbers
        assert {q["customer_name"] for q in body["quotations"]} == {"Phoenix Mall"}

    def test_need_upload_or_edit(self, org):  # noqa: F811
        assert (
            person(org, "dms.techno_commercial.view").get(url(org, "choices/")).status_code == 403
        )


@pytest.mark.usefixtures("tenant_db")
class TestEditing:
    def test_moves_from_a_quotation_to_the_customer_alone(self, org):  # noqa: F811
        client = person(org, *HOLDS)
        phoenix = customer_of(org, client, "Phoenix Mall")
        doc = upload(org, client, quotation=str(quote_for(phoenix, client).pk)).json()

        body = client.patch(url(org, f"{doc['id']}/"), {"quotation": ""}).json()

        assert (body["customer"], body["quotation"], body["quote_number"]) == (
            str(phoenix.pk),
            None,
            "",
        )

    def test_a_title_alone_keeps_who_it_is_for_even_unseen(self, org):  # noqa: F811
        client, colleague = person(org, *HOLDS), person(org, *HOLDS)
        phoenix = customer_of(org, client, "Phoenix Mall")
        doc = upload(org, client, quotation=str(quote_for(phoenix, client).pk)).json()

        body = colleague.patch(url(org, f"{doc['id']}/"), {"title": "STP v2"}).json()

        assert body["title"] == "STP v2"
        assert (body["customer"], body["quotation"]) == (doc["customer"], doc["quotation"])

    def test_a_refused_change_keeps_the_file(self, org):  # noqa: F811
        client = person(org, *HOLDS)
        doc = upload(org, client).json()

        refused = client.patch(
            url(org, f"{doc['id']}/"), {"customer": str(uuid.uuid4()), "file": a_file("new.pdf")}
        )

        assert refused.status_code == 404
        saved = TechnoCommercialDocument.all_territories.get(pk=doc["id"])
        assert saved.file.storage.exists(saved.file.name)

    def test_follows_the_enquirys_new_customer(self, org):  # noqa: F811
        client = person(org, *HOLDS)
        enquiry = enquiry_of(org, client)
        doc = upload(org, client, quotation=str(quote_on(enquiry, customer=enquiry.customer).pk))
        blue = customer_of(org, client, "Blue Hotels")

        with territory_scope(None), people_scope(None):
            services.update_enquiry(
                enquiry_id=enquiry.pk, actor_user_id=client.user_id, customer_id=blue.pk
            )

        assert client.get(url(org, f"{doc.json()['id']}/")).json()["customer_name"] == "Blue Hotels"


@pytest.mark.usefixtures("tenant_db")
def test_the_migration_links_what_was_typed(org):  # noqa: F811
    client = person(org, *HOLDS)
    quote = quote_for(customer_of(org, client, "Phoenix Mall"), client)

    def typed(number):
        return TechnoCommercialDocument.all_territories.create(
            territory_id=org.dealer.pk, title="Old", quote_number=number, site_name="Phoenix"
        )

    known, unknown = typed(quote.quote_no), typed("PAPER-7")
    migration = importlib.import_module(
        "products.dms.sales.migrations.0055_techno_commercial_customer"
    )

    with territory_scope(None), people_scope(None), connections[TEST_TENANT_ALIAS].schema_editor(
        atomic=False
    ) as editor:
        migration.link_what_is_saved(apps, editor)

    known.refresh_from_db()
    unknown.refresh_from_db()
    assert (known.quotation_id, known.customer_id) == (quote.pk, quote.customer_id)
    assert (unknown.quotation_id, unknown.customer_id, unknown.quote_number) == (
        None,
        None,
        "PAPER-7",
    )
