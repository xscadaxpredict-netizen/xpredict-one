"""
Q123 (the owner, 2026-12-19): AN AMC QUOTATION AND AN AMC SALES ORDER NAME ONE
OF THE ORGANISATION'S OWN AMC TYPES (Masters -> AMC Types), no longer a fixed
Comprehensive / Non-Comprehensive.

- Offered: the ACTIVE types of the record's territory and the organisation's
  SHARED ones; any other is refused, as one that does not exist.
- Required on an AMC; a standard quote or order names none.
- The record keeps the type's NAME as of its save; an order takes its quote's.
- A type already on a record stays whatever happened to it; a record written
  before (a name, no type) keeps its wording until a type is picked.
- A type on a quote or an order is not deleted.
- `dms_sales/0053` + `sms_services/0039` link what was there by name.
"""

from __future__ import annotations

import importlib
import uuid
from types import SimpleNamespace

import pytest
from django.apps import apps as django_apps

from conftest import TEST_TENANT_ALIAS, a_customer
from products.dms.sales.models import Quotation, SalesOrder

from .test_bank_accounts_per_territory import Tenant, _enquiry, _tick
from .test_items_per_territory import _as, world  # noqa: F401

# SMS's model, found by name: Sales does not import it (import-linter).
AmcPlanType = django_apps.get_model("sms_services", "AmcPlanType")

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

LINE = {
    "description": "Yearly service",
    "base_price": "100.00",
    "margin": "0.00",
    "gst_rate": "18.00",
    "quantity": 1,
}


def _type(territory, name, **fields):
    with Tenant():
        return AmcPlanType.all_territories.create(territory_id=territory.pk, name=name, **fields)


def _change(record, **fields):
    with Tenant():
        type(record)._base_manager.filter(pk=record.pk).update(**fields)


@pytest.fixture
def types(world):  # noqa: F811
    with Tenant():
        AmcPlanType.all_territories.all().delete()  # the two every organisation starts with
    return {
        "shared": _type(world["root"], "Sliver", shared=True),
        "own": _type(world["root"], "Head office only"),
        "a": _type(world["a"], "Gold A"),
        "b": _type(world["b"], "Gold B"),
        "off": _type(world["a"], "Retired A", is_active=False),
    }


def _offered(client, world, territory=None):  # noqa: F811
    asked = f"?territory={territory.pk}" if territory else ""
    response = client.get(f"{world['base']}/amc-types/{asked}")
    assert response.status_code == 200, response.content
    return [row["name"] for row in response.json()]


class TestWhatTheFormsOffer:
    def test_the_territorys_own_active_ones_and_the_shared(self, world, types):  # noqa: F811
        assert _offered(_as(world["asha"]), world, world["a"]) == ["Gold A", "Sliver"]

    def test_at_the_organisation_its_own(self, world, types):  # noqa: F811
        offered = _offered(_as(world["owner"]), world, world["root"])
        assert offered == ["Head office only", "Sliver"]

    def test_the_owner_is_offered_the_records_territorys_only(self, world, types):  # noqa: F811
        assert _offered(_as(world["owner"]), world, world["b"]) == ["Gold B", "Sliver"]

    def test_a_ticked_territory_answers_and_an_unseen_one_does_not(
        self, world, types  # noqa: F811
    ):
        ravi = _as(_tick(world, "ravi@items.test", world["root"], world["a"]))
        assert _offered(ravi, world, world["a"]) == ["Gold A", "Sliver"]
        url = f"{world['base']}/amc-types/?territory={world['b'].pk}"
        assert ravi.get(url).status_code == 404

    def test_a_customer_picked_on_the_form_says_its_territory(self, world, types):  # noqa: F811
        """
        What the quote and order forms ask `?territory=` with. Missing, the AMC
        types never came and the bank accounts were not narrowed (found in the
        browser, 2026-12-19).
        """
        with Tenant():
            a_customer(world["a"].pk)
        rows = _as(world["owner"]).get(f"{world['base']}/customers/").json()
        assert [row["territory_id"] for row in rows] == [str(world["a"].pk)]

    def test_no_territory_yet_offers_none(self, world, types):  # noqa: F811
        assert _offered(_as(world["owner"]), world) == []


def _quote(world, enquiry, plan_type, over=None, **extra):  # noqa: F811
    asked = f"?quote_id={over.pk}" if over else ""
    with Tenant():
        from products.dms.sales.models import BankAccount

        bank, _ = BankAccount.all_territories.get_or_create(
            territory_id=enquiry.territory_id, bank_name="B", account_no="1", ifsc_code="I"
        )
    return _as(world["owner"]).post(
        f"{world['base']}/enquiries/{enquiry.pk}/quotations/{asked}",
        {
            "title": "Yearly AMC",
            "type": "AMC",
            "status": "DRAFT",
            "amc_type_id": str(getattr(plan_type, "pk", plan_type)) if plan_type else None,
            "service_interval": "3 Months",
            "from_details": {},
            "to_details": {},
            "selected_bank_id": str(bank.pk),
            "items": [LINE],
            **extra,
        },
        format="json",
    )


def _saved(response):
    assert response.status_code in (200, 201), response.content


def _the(model):
    with Tenant():
        return model.objects.get()


class TestAQuote:
    @pytest.mark.parametrize("which", ["a", "shared"])
    def test_names_its_territorys_or_a_shared_one(self, world, types, which):  # noqa: F811
        _saved(_quote(world, _enquiry(world["a"]), types[which]))
        quote = _the(Quotation)
        assert (quote.amc_type_id, quote.amc_type) == (types[which].pk, types[which].name)
        row = _as(world["owner"]).get(f"{world['base']}/quotations/").json()[0]
        assert (row["amc_type_id"], row["amc_type"]) == (str(types[which].pk), types[which].name)

    def test_any_other_is_refused_in_the_same_words(self, world, types):  # noqa: F811
        enquiry = _enquiry(world["a"])
        refused = [_quote(world, enquiry, t) for t in (types["b"], types["own"], uuid.uuid4())]
        assert [r.status_code for r in refused] == [422, 422, 422]
        assert len({r.json()["detail"] for r in refused}) == 1
        assert _quote(world, enquiry, types["off"]).status_code == 422
        with Tenant():
            assert not Quotation.objects.exists()

    def test_an_amc_needs_one_and_a_standard_takes_none(self, world, types):  # noqa: F811
        enquiry = _enquiry(world["a"])
        assert _quote(world, enquiry, None).status_code == 422
        _saved(_quote(world, enquiry, types["a"], type="STANDARD"))
        quote = _the(Quotation)
        assert (quote.amc_type_id, quote.amc_type) == (None, "")

    def test_renaming_the_type_leaves_the_quote(self, world, types):  # noqa: F811
        _saved(_quote(world, _enquiry(world["a"]), types["a"]))
        _change(types["a"], name="Platinum A")
        assert _the(Quotation).amc_type == "Gold A"

    def test_the_one_it_has_stays_when_no_longer_offered(self, world, types):  # noqa: F811
        enquiry = _enquiry(world["a"])
        _saved(_quote(world, enquiry, types["shared"]))
        quote = _the(Quotation)
        _change(types["shared"], shared=False, is_active=False)
        _saved(_quote(world, enquiry, types["shared"], over=quote, title="Again"))
        assert _the(Quotation).amc_type_id == types["shared"].pk
        # Another quote may not take it.
        assert _quote(world, enquiry, types["shared"]).status_code == 422

    def test_one_written_before_keeps_its_wording_until_a_type_is_picked(
        self, world, types  # noqa: F811
    ):
        enquiry = _enquiry(world["a"])
        _saved(_quote(world, enquiry, types["a"]))
        quote = _the(Quotation)
        _change(quote, amc_type="Comprehensive", amc_type_id=None)
        _saved(_quote(world, enquiry, None, over=quote))
        assert _the(Quotation).amc_type == "Comprehensive"
        _saved(_quote(world, enquiry, types["shared"], over=quote))
        assert _the(Quotation).amc_type == "Sliver"


def _direct(world, plan_type, order_type="AMC"):  # noqa: F811
    with Tenant():
        customer = a_customer(world["a"].pk)
    return _as(world["owner"]).post(
        f"{world['base']}/sales-orders/",
        {
            "customer_id": str(customer.pk),
            "type": order_type,
            "amc_type_id": str(plan_type.pk) if plan_type else None,
            "items": [LINE],
        },
        format="json",
    )


class TestASalesOrder:
    def test_takes_its_quotes_as_it_was_quoted(self, world, types):  # noqa: F811
        enquiry = _enquiry(world["a"])
        _saved(_quote(world, enquiry, types["a"], status="SENT"))
        quote = _the(Quotation)
        _change(types["a"], name="Platinum A", is_active=False)
        _saved(
            _as(world["owner"]).post(
                f"{world['base']}/enquiries/{enquiry.pk}/quotations/{quote.pk}/convert/"
            )
        )
        order = _the(SalesOrder)
        assert (order.amc_type_id, order.amc_type) == (types["a"].pk, "Gold A")

    def test_a_direct_one_follows_the_same_rule(self, world, types):  # noqa: F811
        for refused in (types["b"], types["own"], types["off"], None):
            assert _direct(world, refused).status_code == 422
        made = _direct(world, types["shared"])
        _saved(made)
        assert made.json()["amc_type"] == "Sliver"
        assert made.json()["amc_type_id"] == str(types["shared"].pk)

    def test_a_standard_one_names_none(self, world, types):  # noqa: F811
        _saved(_direct(world, types["shared"], order_type="STANDARD"))
        order = _the(SalesOrder)
        assert (order.amc_type_id, order.amc_type) == (None, "")

    def test_editing_changes_it_by_the_same_rule(self, world, types):  # noqa: F811
        _saved(_direct(world, types["shared"]))
        order = _the(SalesOrder)

        def edit(**body):
            url = f"{world['base']}/sales-orders/{order.pk}/"
            return _as(world["owner"]).patch(url, body, format="json")

        assert edit(amc_type_id=str(types["b"].pk)).status_code == 422
        _saved(edit(amc_type_id=str(types["a"].pk)))
        assert _the(SalesOrder).amc_type == "Gold A"
        # Not mentioned: untouched. Kept: allowed though no longer offered.
        _change(types["a"], is_active=False)
        _saved(edit(notes="Call first"))
        _saved(edit(amc_type_id=str(types["a"].pk)))
        assert _the(SalesOrder).amc_type_id == types["a"].pk


class TestATypeInUse:
    def _delete(self, world, plan_type):  # noqa: F811
        return _as(world["owner"]).delete(
            f"/api/v1/orgs/{world['org'].slug}/dms/amc-types/{plan_type.pk}/"
        )

    def test_is_not_deleted_while_a_quote_or_order_names_it(self, world, types):  # noqa: F811
        _saved(_quote(world, _enquiry(world["a"]), types["shared"]))
        refused = self._delete(world, types["shared"])
        assert refused.status_code == 409
        assert refused.json()["code"] == "amc_type_in_use"
        assert "1 quotation is on Sliver" in refused.json()["detail"]

        _saved(_direct(world, types["shared"]))
        _saved(_direct(world, types["shared"]))
        both = self._delete(world, types["shared"]).json()["detail"]
        assert "1 quotation and 2 sales orders are on Sliver" in both

        with Tenant():
            Quotation.objects.all().delete()
        assert "2 sales orders are on Sliver" in self._delete(
            world, types["shared"]
        ).json()["detail"]

    def test_masters_counts_them(self, world, types):  # noqa: F811
        _saved(_quote(world, _enquiry(world["a"]), types["shared"]))
        _saved(_direct(world, types["shared"]))
        rows = _as(world["owner"]).get(
            f"/api/v1/orgs/{world['org'].slug}/dms/amc-types/"
        ).json()
        counts = {r["name"]: (r["plan_count"], r["sales_count"]) for r in rows}
        assert counts["Sliver"] == (0, 2)
        assert counts["Gold A"] == (0, 0)


class TestTheMigrations:
    """`dms_sales/0053` turns the codes into words; `sms_services/0039` links by name."""

    def _run(self, module, function):
        from django.db import connections

        step = getattr(importlib.import_module(module), function)
        step(django_apps, SimpleNamespace(connection=connections[TEST_TENANT_ALIAS]))

    def test_old_records_find_their_type(self, world, types):  # noqa: F811
        with Tenant():
            shared = AmcPlanType.all_territories.create(
                territory_id=world["root"].pk, name="Comprehensive", shared=True
            )
            own = AmcPlanType.all_territories.create(
                territory_id=world["b"].pk, name="non-comprehensive"
            )
        for _ in range(3):
            _saved(_direct(world, types["shared"]))
        with Tenant():
            by_name, by_territory, unknown = SalesOrder.objects.all()
        _change(by_name, amc_type="COMPREHENSIVE", amc_type_id=None)
        _change(
            by_territory,
            amc_type="NON_COMPREHENSIVE",
            amc_type_id=None,
            territory_id=world["b"].pk,
        )
        # Dealer B's own type is not one Dealer A's order may name.
        _change(unknown, amc_type="NON_COMPREHENSIVE", amc_type_id=None)

        with Tenant():
            sales = "products.dms.sales.migrations.0053_amc_type_of_the_organisation"
            self._run(sales, "codes_to_words")
            self._run(
                "products.sms.site_services.migrations.0039_sales_records_find_their_amc_type",
                "link_by_name",
            )
            stored = {o.pk: (o.amc_type, o.amc_type_id) for o in SalesOrder.objects.all()}
            assert stored == {
                by_name.pk: ("Comprehensive", shared.pk),
                by_territory.pk: ("Non-Comprehensive", own.pk),
                unknown.pk: ("Non-Comprehensive", None),
            }
            self._run(sales, "words_to_codes")
            assert SalesOrder.objects.get(pk=by_name.pk).amc_type == "COMPREHENSIVE"
