"""
R4a (the owner, 2026-12-19; 02 "R4 SHAPE"): BANK ACCOUNTS BELONG TO A TERRITORY.

- Who sees which: the owner every one; anybody else those of the territory they
  work at -- not the organisation's, not a ticked one's; nowhere, none.
- A new one goes where its maker works; the owner chooses.
- One default per territory.
- A quote, an invoice and a payment name an account of their OWN territory;
  one already on the quote stays. The form asks for a record's territory with
  `?territory=`, which a ticked territory answers.
- A quote carries the details it prints.
- Delete territory takes its accounts AND its items along.
"""

from __future__ import annotations

import uuid

import pytest

from config.routers import current_tenant_db
from conftest import TEST_TENANT_ALIAS, a_customer, add_dealer
from core.organizations.models import MembershipAppAccess, Territory
from core.permissions.models import AppCode
from products.dms.sales.models import Enquiry, Quotation
from products.shared.models import BankAccount, ProductCatalog
from products.shared.services import banks as bank_services
from shared.base_models import ItemPlace, item_scope, people_scope, territory_scope
from shared.exceptions import InvalidInputError

from .test_items_per_territory import _as, _item, _person, world  # noqa: F401

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])


class Tenant:
    """Read or write the test tenant directly, seeing everything."""

    def __enter__(self):
        self.token = current_tenant_db.set(TEST_TENANT_ALIAS)
        self.scopes = [territory_scope(None), people_scope(None), item_scope(None)]
        for scope in self.scopes:
            scope.__enter__()

    def __exit__(self, *exc):
        for scope in reversed(self.scopes):
            scope.__exit__(*exc)
        current_tenant_db.reset(self.token)


def _bank(territory, name, **extra):
    with Tenant():
        return BankAccount.all_territories.create(
            territory_id=territory.pk if territory else None,
            bank_name=name,
            account_no="1",
            ifsc_code="I",
            **extra,
        )


@pytest.fixture
def banks(world):  # noqa: F811
    return {
        "org": _bank(None, "Head office bank"),
        "a": _bank(world["a"], "Bank A"),
        "b": _bank(world["b"], "Bank B"),
    }


def _names(response):
    assert response.status_code == 200, response.content
    return {row["bank_name"] for row in response.json()}


def _url(world, tail=""):  # noqa: F811
    return f"{world['base']}/banks/{tail}"


def _tick(world, email, place, *ticked):  # noqa: F811
    """Somebody at `place` who also sees the records of `ticked`."""
    user = _person(world["org"], email, place)
    grant = MembershipAppAccess.objects.get(membership__user=user, app_id=AppCode.DMS)
    grant.view_territories.all().delete()  # exactly these, whatever placing ticked
    for territory in ticked:
        grant.view_territories.create(territory=territory)
    return user


NEW = {"bank_name": "New bank", "account_no": "9", "ifsc_code": "X"}


class TestWhoSeesWhich:
    def test_the_owner_sees_every_account_and_whose_it_is(self, world, banks):  # noqa: F811
        response = _as(world["owner"]).get(_url(world))
        assert _names(response) == {"Head office bank", "Bank A", "Bank B"}
        whose = {row["bank_name"]: row["territory_name"] for row in response.json()}
        assert whose == {
            "Head office bank": "Items Org",
            "Bank A": "Dealer A",
            "Bank B": "Dealer B",
        }

    def test_a_territory_sees_only_its_own(self, world, banks):  # noqa: F811
        assert _names(_as(world["asha"]).get(_url(world))) == {"Bank A"}

    def test_the_organisation_sees_only_its_own(self, world, banks):  # noqa: F811
        assert _names(_as(world["olga"]).get(_url(world))) == {"Head office bank"}

    def test_placed_nowhere_sees_none(self, world, banks):  # noqa: F811
        assert _names(_as(world["neel"]).get(_url(world))) == set()

    def test_a_tick_does_not_widen_the_list(self, world, banks):  # noqa: F811
        ravi = _tick(world, "ravi@items.test", world["root"], world["a"])
        assert _names(_as(ravi).get(_url(world))) == {"Head office bank"}

    @pytest.mark.parametrize("whose", ["org", "b"])
    def test_anybody_elses_does_not_exist(self, world, banks, whose):  # noqa: F811
        client = _as(world["asha"])
        one = _url(world, f"{banks[whose].pk}/")
        assert client.patch(one, {"bank_name": "Mine"}, format="json").status_code == 404
        assert client.delete(one).status_code == 404


class TestWhereANewOneGoes:
    def _made(self, response):
        assert response.status_code == 201, response.content
        with Tenant():
            return BankAccount.all_territories.get(pk=response.json()["id"]).territory_id

    def test_where_its_maker_works(self, world):  # noqa: F811
        made = _as(world["asha"]).post(_url(world), NEW, format="json")
        assert self._made(made) == world["a"].pk
        made = _as(world["olga"]).post(_url(world), NEW, format="json")
        assert self._made(made) is None

    def test_the_owner_chooses(self, world):  # noqa: F811
        client = _as(world["owner"])
        at_b = client.post(_url(world), {**NEW, "territory": str(world["b"].pk)}, format="json")
        assert self._made(at_b) == world["b"].pk
        at_root = client.post(
            _url(world), {**NEW, "territory": str(world["root"].pk)}, format="json"
        )
        assert self._made(at_root) is None
        assert self._made(client.post(_url(world), NEW, format="json")) is None

    def test_naming_another_territory_is_not_found(self, world):  # noqa: F811
        body = {**NEW, "territory": str(world["b"].pk)}
        assert _as(world["asha"]).post(_url(world), body, format="json").status_code == 404

    def test_placed_nowhere_has_nowhere_to_file_one(self, world):  # noqa: F811
        response = _as(world["neel"]).post(_url(world), NEW, format="json")
        assert response.status_code == 409
        assert response.json()["code"] == "no_home"

    def test_editing_never_moves_it(self, world, banks):  # noqa: F811
        _as(world["owner"]).patch(
            _url(world, f"{banks['a'].pk}/"), {"territory": str(world["b"].pk)}, format="json"
        )
        with Tenant():
            assert BankAccount.all_territories.get(pk=banks["a"].pk).territory_id == world["a"].pk

    def test_one_default_per_territory(self, world):  # noqa: F811
        old = _bank(world["a"], "Old default", is_default=True)
        other = _bank(world["b"], "B default", is_default=True)
        _as(world["asha"]).post(_url(world), {**NEW, "is_default": True}, format="json")
        with Tenant():
            assert not BankAccount.all_territories.get(pk=old.pk).is_default
            assert BankAccount.all_territories.get(pk=other.pk).is_default


class TestTheFormsPicker:
    def test_a_ticked_territory_answers_with_its_accounts(self, world, banks):  # noqa: F811
        ravi = _tick(world, "ravi@items.test", world["root"], world["a"])
        client = _as(ravi)
        assert _names(client.get(_url(world, f"?territory={world['a'].pk}"))) == {"Bank A"}
        assert client.get(_url(world, f"?territory={world['b'].pk}")).status_code == 404

    def test_the_owner_at_the_root_gets_the_organisations(self, world, banks):  # noqa: F811
        response = _as(world["owner"]).get(_url(world, f"?territory={world['root'].pk}"))
        assert _names(response) == {"Head office bank"}


def _enquiry(territory):
    with Tenant():
        return Enquiry.objects.create(
            enquiry_no=f"ENQ/{uuid.uuid4().hex[:10]}",
            territory_id=territory.pk,
            customer=a_customer(territory.pk),
        )


def _quote_body(bank):
    return {
        "title": "RO plant",
        "quote_no": "Q-1",
        "type": "STANDARD",
        "status": "DRAFT",
        "from_details": {},
        "to_details": {},
        "selected_bank_id": str(getattr(bank, "pk", bank)),
        "items": [
            {
                "description": "Plant",
                "base_price": "100.00",
                "margin": "10.00",
                "gst_rate": "18.00",
                "quantity": 1,
            }
        ],
    }


class TestRecordsNameTheirOwnTerritorysAccount:
    def _save(self, world, enquiry, bank, over=None):  # noqa: F811
        asked = f"?quote_id={over.pk}" if over else ""
        return _as(world["owner"]).post(
            f"{world['base']}/enquiries/{enquiry.pk}/quotations/{asked}",
            _quote_body(bank),
            format="json",
        )

    def test_a_quote_takes_its_territorys_and_carries_the_details(
        self, world, banks  # noqa: F811
    ):
        enquiry = _enquiry(world["a"])
        assert self._save(world, enquiry, banks["a"]).status_code in (200, 201)
        listed = _as(world["owner"]).get(f"{world['base']}/quotations/").json()
        assert listed[0]["bank"]["bank_name"] == "Bank A"

    def test_anothers_or_the_organisations_is_refused_even_from_the_owner(
        self, world, banks  # noqa: F811
    ):
        enquiry = _enquiry(world["a"])
        refused = [self._save(world, enquiry, b) for b in (banks["b"], banks["org"], uuid.uuid4())]
        assert [r.status_code for r in refused] == [422, 422, 422]
        # One answer for all three: it never says another territory's exists.
        assert len({str(r.json()["errors"]) for r in refused}) == 1
        with Tenant():
            assert not Quotation.objects.exists()

    def test_an_account_already_on_the_quote_stays(self, world, banks):  # noqa: F811
        enquiry = _enquiry(world["a"])
        self._save(world, enquiry, banks["a"])
        with Tenant():
            quote = Quotation.objects.get()
            BankAccount.all_territories.filter(pk=banks["a"].pk).update(is_active=False)
        response = self._save(world, enquiry, banks["a"], over=quote)
        assert response.status_code in (200, 201), response.content

    @pytest.mark.parametrize("field", ["bank_account_id", "selected_bank_id"])
    def test_the_check_invoices_and_payments_share(self, world, banks, field):  # noqa: F811
        place = ItemPlace(territory_id=world["a"].pk, root_id=world["root"].pk)
        with Tenant(), item_scope(place):
            mine = bank_services.bank_for_record(banks["a"].pk, world["a"].pk, field=field)
            assert mine.pk == banks["a"].pk
            ours = bank_services.bank_for_record(banks["org"].pk, world["root"].pk, field=field)
            assert ours.pk == banks["org"].pk
            with pytest.raises(InvalidInputError):
                bank_services.bank_for_record(banks["b"].pk, world["a"].pk, field=field)


class TestDeleteTerritoryTakesThemAlong:
    def _delete(self, world, territory, target):  # noqa: F811
        return _as(world["owner"]).delete(
            f"/api/v1/orgs/{world['org'].slug}/admin/territories/{territory.pk}/",
            {"transfer_to": str(target.pk)},
            format="json",
        )

    def test_accounts_and_items_go_to_the_target(self, world):  # noqa: F811
        going = _bank(world["a"], "Bank A", is_default=True)
        _bank(world["b"], "Bank B", is_default=True)
        item = _item(world["a"], name="A pump")
        assert self._delete(world, world["a"], world["b"]).status_code == 204
        with Tenant():
            moved = BankAccount.all_territories.get(pk=going.pk)
            assert (moved.territory_id, moved.is_default) == (world["b"].pk, False)
            assert ProductCatalog.all_territories.get(pk=item.pk).territory_id == world["b"].pk

    def test_to_the_organisation_they_have_no_territory(self, world):  # noqa: F811
        going = _bank(world["a"], "Bank A", is_default=True)
        item = _item(world["a"], name="A pump")
        assert self._delete(world, world["a"], world["root"]).status_code == 204
        with Tenant():
            moved = BankAccount.all_territories.get(pk=going.pk)
            assert (moved.territory_id, moved.is_default) == (None, True)
            arrived = ProductCatalog.all_territories.get(pk=item.pk)
            assert (arrived.territory_id, arrived.shared) == (None, False)

    def test_an_item_name_clash_refuses_and_moves_nothing(self, world):  # noqa: F811
        going = _bank(world["a"], "Bank A")
        _item(world["a"], name="Pump")
        _item(world["b"], name="PUMP")
        response = self._delete(world, world["a"], world["b"])
        assert response.status_code == 409
        assert response.json()["code"] == "item_name_clash_at_target"
        assert Territory.objects.filter(pk=world["a"].pk).exists()
        with Tenant():
            assert BankAccount.all_territories.get(pk=going.pk).territory_id == world["a"].pk

    def test_the_summary_counts_them(self, world):  # noqa: F811
        # Nobody works here, so only its account and item make the target need DMS.
        empty = add_dealer(organization=world["org"], name="Dealer C")
        _bank(empty, "Bank C")
        _item(empty, name="C pump")
        preview = _as(world["owner"]).get(
            f"/api/v1/orgs/{world['org'].slug}/admin/territories/{empty.pk}/delete-preview/"
        )
        assert preview.json()["records"] == 2
        assert preview.json()["apps"] == ["dms"]
