# ruff: noqa: F811 -- the fixtures are imported from the Accounts bill tests
"""
WHICH APP A SHARED RECORD WAS MADE IN (the owner, 2026-12-24; `products/shared/source.py`,
`context/23-PLAN-SOURCE-APP.md`): the server says it, from the address; nobody can send it; an edit
never changes it; and each app's lists show what they should.
"""

from __future__ import annotations

import importlib
import re

import pytest
from django.apps import apps
from django.db import connections
from django.urls import get_resolver
from rest_framework.test import APIClient

from conftest import TEST_TENANT_ALIAS, a_customer, also_give
from core.accounts.models import User
from core.organizations.models import Membership
from core.organizations.territory_records import apps_with_records_at, count_territory_records
from core.permissions.models import AppCode
from products.accounts.tests.test_bills import (  # noqa: F401 -- fixtures
    a_sent_order,
    a_vendor,
    everywhere,
    org,
    person,
    pune,
)
from products.dms.sales.tests.test_direct_sales_orders import direct
from products.shared.models import Customer, PurchaseOrder, SalesOrder, SalesStatusChange, Vendor
from products.shared.selectors import customers as customer_selectors
from products.shared.selectors import purchase_orders as po_selectors
from products.shared.selectors import sales_orders as order_selectors
from products.shared.source import SEES_EVERY, SourceAppRecord
from shared.base_models import NOT_SET, AppNotKnownError, app_scope, current_app

DB = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])


# ---- The rules hold for every address and every table, now and later --------------------------


def _addresses():
    """Every address under an organisation: `(its first word, the view's module)`."""

    def walk(patterns, before=""):
        for p in patterns:
            here = before + str(p.pattern)
            if hasattr(p, "url_patterns"):
                yield from walk(p.url_patterns, here)
            elif here.startswith("api/v1/orgs/"):
                word = re.sub(r"^api/v1/orgs/<[^>]+>/", "", here).split("/")[0]
                yield word, p.callback.view_class.__module__

    return set(walk(get_resolver().url_patterns))


def test_an_apps_addresses_are_answered_by_that_apps_own_code():
    """So the address says which app a record was made in, and cannot say another."""
    products = [(word, module) for word, module in _addresses() if module.startswith("products.")]
    assert len({word for word, _ in products}) >= 10
    assert [(w, m) for w, m in products if m.split(".")[1] != w] == []
    assert {word for word, _ in products} <= set(AppCode.values)


def test_every_shared_table_says_its_app_or_whose_it_follows():
    models = list(apps.get_app_config("shared").get_models())
    assert len(models) >= 17
    for model in models:
        says, follows = issubclass(model, SourceAppRecord), hasattr(model, "source_follows")
        assert says != follows, f"{model.__name__} must be one or the other"


def test_the_rule_names_real_records():
    names = {m.__name__ for m in apps.get_app_config("shared").get_models()}
    assert set(SEES_EVERY) <= names


# ---- Made in ----------------------------------------------------------------------------------


@pytest.fixture
def owner(org):
    client = APIClient()
    client.force_authenticate(user=User.objects.get(email="owner@apex.test"))
    return client


def _url(org, tail):
    return f"/api/v1/orgs/{org.slug}/{tail}"


CUSTOMERS = {
    "dms": "dms/sales/customers/directory/",
    "sms": "sms/customers/directory/",
    "accounts": "accounts/customers/directory/",
}


@DB
class TestMadeIn:
    @pytest.mark.parametrize("app", CUSTOMERS)
    def test_a_customer_says_the_app_whose_page_made_it(self, org, owner, app):
        made = owner.post(_url(org, CUSTOMERS[app]), {"name": "Phoenix Mall"}, format="json")

        assert made.status_code == 201, made.json()
        assert Customer.all_territories.get().source_app == app
        assert made.json()["source_app"] == app

    def test_nobody_can_send_it_and_an_edit_keeps_it(self, org, owner):
        made = owner.post(
            _url(org, CUSTOMERS["sms"]),
            {"name": "Phoenix Mall", "source_app": "accounts"},
            format="json",
        ).json()
        assert made["source_app"] == "sms"

        edited = owner.patch(
            _url(org, f"{CUSTOMERS['accounts']}{made['id']}/".replace("directory/", "")),
            {"name": "Phoenix Mall Pvt Ltd", "source_app": "accounts"},
            format="json",
        )

        assert edited.status_code == 200, edited.json()
        customer = Customer.all_territories.get()
        assert (customer.name, customer.source_app) == ("Phoenix Mall Pvt Ltd", "sms")

    @pytest.mark.usefixtures("everywhere")
    def test_is_refused_when_nobody_said_which_app(self, pune):
        token = current_app.set(NOT_SET)
        try:
            with pytest.raises(AppNotKnownError):
                a_vendor(pune)
            with pytest.raises(AppNotKnownError):
                po_selectors.list_purchase_orders()
        finally:
            current_app.reset(token)
        assert not Vendor.all_territories.exists()

    def test_the_request_leaves_nothing_behind(self, org, owner):
        owner.get(_url(org, "accounts/customers/"))
        assert current_app.get() == "dms"  # the test's own, not Accounts'


# ---- Seen in ----------------------------------------------------------------------------------


@DB
@pytest.mark.usefixtures("everywhere")
class TestSeenIn:
    def test_a_purchase_order(self, pune):
        """An app that makes them sees its own; one that works on them sees every one."""
        made = {}
        for app in ("dms", "accounts", "procurement", "ecommerce"):
            with app_scope(app):
                made[app] = a_sent_order(pune).pk
        assert {a: PurchaseOrder.objects.get(pk=pk).source_app for a, pk in made.items()} == {
            a: a for a in made
        }

        def seen(app):
            with app_scope(app):
                return {po.pk for po in po_selectors.list_purchase_orders()}

        for app in ("procurement", "accounts", "inventory"):
            assert seen(app) == set(made.values()), app
        for app in ("dms", "ecommerce"):
            assert seen(app) == {made[app]}, app

    def test_another_apps_order_is_not_found_by_its_address(self, org, pune):
        client = person(org, pune)
        for app in ("procurement", "ecommerce"):  # Accounts too, from `person()`
            also_give(Membership.objects.get(user_id=client.user_id), app)
        with app_scope("procurement"):
            theirs = a_sent_order(pune, by=client.user_id)
        address = f"purchase-orders/{theirs.pk}/"

        assert client.get(_url(org, f"procurement/{address}")).status_code == 200
        assert client.get(_url(org, f"accounts/{address}")).status_code == 200
        assert client.get(_url(org, f"ecommerce/{address}")).status_code == 404

    def test_a_sales_order_and_where_each_step_was_done(self, pune):
        with app_scope("accounts"):
            order = direct(a_customer(pune.pk))
        assert SalesOrder.objects.get(pk=order.pk).source_app == "accounts"

        def seen(app):
            with app_scope(app):
                return order_selectors.list_sales_orders().filter(pk=order.pk).exists()

        assert {app: seen(app) for app in ("accounts", "inventory", "dms", "sms")} == {
            "accounts": True,
            "inventory": True,
            "dms": False,
            "sms": False,
        }
        steps = SalesStatusChange.objects.filter(document_id=order.pk)
        assert set(steps.values_list("source_app", flat=True)) == {"accounts"}


@DB
def test_customers_are_every_apps(org, owner):
    owner.post(_url(org, CUSTOMERS["dms"]), {"name": "Phoenix Mall"}, format="json")

    for address in CUSTOMERS.values():
        rows = owner.get(_url(org, address)).json()
        assert [(r["name"], r["source_app"]) for r in rows] == [("Phoenix Mall", "dms")]


@DB
@pytest.mark.usefixtures("everywhere")
def test_a_customers_order_count_is_what_its_list_shows(pune):
    """Direct orders were left out of it, and another app's would now be one too many."""
    customer = a_customer(pune.pk)
    direct(customer)
    with app_scope("accounts"):
        direct(customer)

    def count(app):
        with app_scope(app):
            return customer_selectors.get_customer_record(customer_id=customer.pk).order_count

    assert (count("dms"), count("accounts")) == (1, 2)


# ---- An app's records at a territory ------------------------------------------------------------


@DB
@pytest.mark.usefixtures("everywhere")
def test_switching_an_app_off_counts_what_it_made(pune):
    with app_scope("procurement"):
        a_sent_order(pune)  # the order and its vendor; their parts are counted with them

    assert apps_with_records_at(pune.pk) == {"procurement"}
    assert count_territory_records(pune.pk, app="dms") == 0
    # The vendor, the order, and the order's own steps.
    assert count_territory_records(pune.pk, app="procurement") >= 2


@DB
def test_an_old_store_order_was_made_in_ecommerce(pune, everywhere):
    """0002 marked everything old `dms`; a store order's own reference says otherwise (0005)."""
    store = a_sent_order(pune)
    other = a_sent_order(pune)
    PurchaseOrder.all_territories.filter(pk=store.pk).update(reference_no="ECOMMERCE")
    later = store.history.create(
        territory_id=store.territory_id,
        action="CANCELLED",
        from_status="SENT",
        to_status="CANCELLED",
    )
    fix = importlib.import_module(
        "products.shared.migrations.0005_store_orders_are_ecommerce"
    ).say_where_they_were_placed

    with connections[TEST_TENANT_ALIAS].schema_editor() as editor:
        fix(apps, editor)

    store.refresh_from_db()
    other.refresh_from_db()
    later.refresh_from_db()
    assert (store.source_app, other.source_app) == ("ecommerce", "dms")
    # Its checkout too; a later step was done wherever it was done.
    assert set(store.history.filter(from_status="").values_list("source_app", flat=True)) == {
        "ecommerce"
    }
    assert later.source_app == "dms"
