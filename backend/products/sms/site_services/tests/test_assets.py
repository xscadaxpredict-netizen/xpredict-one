"""
Assets, step 1 (the owner, 2026-12-01): the record and its rules, services only.

An asset is ONE INSTALLED MACHINE; its item says which product it is. Pinned
here: the item is required and must be an active GOODS item; the serial number
is optional and unique in the organisation (any case, across territories); the
asset is for a company, a contact or both (a contact brings its company; with
both they must match); with no address given it takes the company's shipping
address; the warranty cannot end before installation; the territory wall and
the people test hide other people's assets (404); and Sales refuses to delete
or move a contact an asset names, by name rather than a bare ProtectedError.
"""

from __future__ import annotations

import datetime
import uuid

import pytest
from django.db import IntegrityError

from config.routers import current_tenant_db
from conftest import TEST_TENANT_ALIAS
from products.shared.exceptions import ItemNotForThisTerritoryError
from products.shared.models import Contact, Customer, ItemType, ProductCatalog
from products.shared.services import customers as customer_services
from products.sms.site_services import services
from products.sms.site_services.exceptions import AssetSerialTakenError
from products.sms.site_services.models import Asset, AssetStatus
from shared.base_models import ItemPlace, item_scope, people_scope, territory_scope
from shared.exceptions import ConflictError, InvalidInputError, NotFoundError

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

HERE = uuid.uuid4()
ELSEWHERE = uuid.uuid4()
ME = uuid.uuid4()
COLLEAGUE = uuid.uuid4()


@pytest.fixture(autouse=True)
def tenant():
    """The tenant database, and every territory and person visible unless a test narrows it."""
    token = current_tenant_db.set(TEST_TENANT_ALIAS)
    try:
        with territory_scope(None), people_scope(None):
            yield
    finally:
        current_tenant_db.reset(token)


@pytest.fixture
def world():
    ro = ProductCatalog.all_territories.create(
        shared=True, name="RO Plant 1000 LPH", item_type=ItemType.GOODS
    )
    narang = Customer.all_territories.create(
        territory_id=HERE,
        created_by_user_id=ME,
        name="Narang Plastics",
        shipping_street1="Plot 4",
        shipping_street2="Peenya Industrial Area",
        shipping_city="Bengaluru",
        shipping_state="Karnataka",
        shipping_zip_code="560058",
        shipping_country="India",
        billing_city="Mumbai",
    )
    priya = Contact.all_territories.create(
        territory_id=HERE, created_by_user_id=ME, first_name="Priya", customer=narang
    )
    # An INDIVIDUAL customer (2026-12-01: there are no contacts alone any more).
    walk_in = Customer.all_territories.create(
        territory_id=HERE, created_by_user_id=ME, name="Walk-in Ravi", customer_type="INDIVIDUAL"
    )
    ravi = Contact.all_territories.create(
        territory_id=HERE, created_by_user_id=ME, first_name="Ravi", customer=walk_in,
        is_primary=True,
    )
    return {"ro": ro, "narang": narang, "priya": priya, "walk_in": walk_in, "ravi": ravi}


def _asset(world, **overrides) -> Asset:
    data = {
        "territory_id": HERE,
        "actor_user_id": ME,
        "item_id": world["ro"].id,
        "customer_id": world["narang"].id,
        "name": "Narang RO - Peenya",
    }
    data.update(overrides)
    return services.create_asset(**data)


class TestNewAsset:
    def test_is_one_machine_of_an_item_for_a_customer(self, world):
        asset = _asset(
            world,
            serial_number=" RO1K-2411-0042 ",
            installed_on=datetime.date(2027, 1, 12),
            warranty_expires_on=datetime.date(2028, 1, 11),
            notes="Roof-top",
        )
        asset.refresh_from_db()
        assert asset.item == world["ro"]
        assert asset.customer == world["narang"]
        assert asset.serial_number == "RO1K-2411-0042"
        assert asset.status == AssetStatus.ACTIVE
        assert asset.territory_id == HERE
        assert asset.created_by_user_id == ME
        assert asset.party_name == "Narang Plastics"

    def test_a_name_is_required(self, world):
        with pytest.raises(InvalidInputError):
            _asset(world, name="  ")

    def test_the_item_is_required(self, world):
        with pytest.raises(InvalidInputError):
            _asset(world, item_id=None)

    def test_a_service_item_is_not_a_machine(self, world):
        visit = ProductCatalog.all_territories.create(
            shared=True,
            name="Service visit", item_type=ItemType.SERVICE, unit=""
        )
        with pytest.raises(InvalidInputError):
            _asset(world, item_id=visit.id)

    def test_an_inactive_item_is_refused(self, world):
        world["ro"].is_active = False
        world["ro"].save()
        with pytest.raises(InvalidInputError):
            _asset(world)

    def test_an_unknown_item_is_not_found(self, world):
        with pytest.raises(NotFoundError):
            _asset(world, item_id=uuid.uuid4())

    def test_the_warranty_cannot_end_before_installation(self, world):
        with pytest.raises(InvalidInputError):
            _asset(
                world,
                installed_on=datetime.date(2027, 1, 12),
                warranty_expires_on=datetime.date(2027, 1, 11),
            )

    def test_the_database_refuses_it_too(self, world):
        asset = _asset(world)
        asset.installed_on = datetime.date(2027, 1, 12)
        asset.warranty_expires_on = datetime.date(2027, 1, 11)
        with pytest.raises(IntegrityError):
            asset.save()


class TestSerialNumber:
    def test_is_optional_and_many_assets_may_have_none(self, world):
        first = _asset(world, serial_number="")
        second = _asset(world, name="Second", serial_number=None)
        assert first.serial_number is None
        assert second.serial_number is None

    def test_is_unique_in_any_case(self, world):
        _asset(world, serial_number="RO1K-0042")
        with pytest.raises(AssetSerialTakenError):
            _asset(world, name="Copy", serial_number="ro1k-0042")

    def test_is_unique_across_territories_even_one_you_cannot_see(self, world):
        other = Customer.all_territories.create(territory_id=ELSEWHERE, name="Other")
        services.create_asset(
            territory_id=ELSEWHERE,
            actor_user_id=COLLEAGUE,
            item_id=world["ro"].id,
            customer_id=other.id,
            name="Theirs",
            serial_number="RO1K-0042",
        )
        # Items: every one on purpose (R3) -- this is about serials, not items.
        with territory_scope(frozenset({HERE})), people_scope(frozenset({ME})), item_scope(None):
            with pytest.raises(AssetSerialTakenError):
                _asset(world, serial_number="RO1K-0042")

    def test_keeping_its_own_serial_is_not_a_clash(self, world):
        asset = _asset(world, serial_number="RO1K-0042")
        services.update_asset(asset_id=asset.id, actor_user_id=ME, serial_number="RO1K-0042")


class TestTheCustomer:
    def test_a_customer_is_required(self, world):
        with pytest.raises(InvalidInputError):
            _asset(world, customer_id=None)

    def test_may_be_an_individuals(self, world):
        asset = _asset(world, customer_id=world["walk_in"].id, contact_id=world["ravi"].id)
        assert asset.customer == world["walk_in"]
        assert asset.party_name == "Walk-in Ravi"

    def test_a_contact_person_picked_alone_brings_its_customer(self, world):
        asset = _asset(world, customer_id=None, contact_id=world["priya"].id)
        assert asset.customer == world["narang"]

    def test_the_contact_must_be_one_of_the_customers_people(self, world):
        with pytest.raises(InvalidInputError):
            _asset(world, contact_id=world["ravi"].id)

    def test_the_database_refuses_an_asset_for_nobody(self, world):
        asset = _asset(world)
        asset.customer_id = None
        with pytest.raises(IntegrityError):
            asset.save()


class TestTheAddress:
    def test_with_none_given_it_is_the_companys_shipping_address(self, world):
        asset = _asset(world)
        assert (asset.street1, asset.street2, asset.city) == (
            "Plot 4",
            "Peenya Industrial Area",
            "Bengaluru",
        )
        assert (asset.state, asset.zip_code, asset.country) == ("Karnataka", "560058", "India")

    def test_an_address_given_is_kept_as_given(self, world):
        asset = _asset(world, street1="Unit 2", city="Hosur")
        assert (asset.street1, asset.street2, asset.city, asset.zip_code) == (
            "Unit 2",
            "",
            "Hosur",
            "",
        )

    def test_a_customer_with_no_shipping_address_gives_none(self, world):
        asset = _asset(world, customer_id=world["walk_in"].id)
        assert asset.city == ""


class TestEditAsset:
    def test_changes_only_what_is_given(self, world):
        asset = _asset(world, serial_number="A-1", notes="Keep")
        services.update_asset(
            asset_id=asset.id, actor_user_id=COLLEAGUE, status=AssetStatus.INACTIVE, city="Hosur"
        )
        asset.refresh_from_db()
        assert asset.status == AssetStatus.INACTIVE
        assert asset.city == "Hosur"
        assert asset.street1 == "Plot 4"
        assert (asset.serial_number, asset.notes) == ("A-1", "Keep")
        assert asset.updated_by_user_id == COLLEAGUE

    def test_an_unknown_status_is_refused(self, world):
        asset = _asset(world)
        with pytest.raises(InvalidInputError):
            services.update_asset(asset_id=asset.id, actor_user_id=ME, status="BROKEN")

    def test_changing_the_contact_rechecks_the_customer(self, world):
        asset = _asset(world)
        with pytest.raises(InvalidInputError):
            services.update_asset(
                asset_id=asset.id, actor_user_id=ME, contact_id=world["ravi"].id
            )

    def test_cannot_be_left_for_nobody(self, world):
        asset = _asset(world)
        with pytest.raises(InvalidInputError):
            services.update_asset(asset_id=asset.id, actor_user_id=ME, customer_id=None)

    def test_the_serial_may_be_cleared(self, world):
        asset = _asset(world, serial_number="A-1")
        services.update_asset(asset_id=asset.id, actor_user_id=ME, serial_number="")
        asset.refresh_from_db()
        assert asset.serial_number is None

    def test_moving_onto_another_assets_serial_is_refused(self, world):
        _asset(world, serial_number="A-1")
        second = _asset(world, name="Second", serial_number="A-2")
        with pytest.raises(AssetSerialTakenError):
            services.update_asset(asset_id=second.id, actor_user_id=ME, serial_number="a-1")


class TestWhoSeesIt:
    def test_another_territorys_asset_is_not_found(self, world):
        asset = _asset(world)
        with territory_scope(frozenset({ELSEWHERE})), people_scope(frozenset({ME})):
            with pytest.raises(NotFoundError):
                services.update_asset(asset_id=asset.id, actor_user_id=ME, notes="x")

    def test_a_colleagues_asset_is_not_found(self, world):
        asset = _asset(world, actor_user_id=COLLEAGUE)
        with territory_scope(frozenset({HERE})), people_scope(frozenset({ME})):
            with pytest.raises(NotFoundError):
                services.delete_asset(asset_id=asset.id)
        assert Asset.all_territories.filter(id=asset.id).exists()

    def test_your_own_is_deleted(self, world):
        asset = _asset(world)
        with territory_scope(frozenset({HERE})), people_scope(frozenset({ME})):
            services.delete_asset(asset_id=asset.id)
        assert not Asset.all_territories.filter(id=asset.id).exists()


class TestContactPersonsAnAssetNames:
    def test_cannot_be_removed_from_their_customer(self, world):
        _asset(world, customer_id=world["walk_in"].id, contact_id=world["ravi"].id)
        with pytest.raises(ConflictError) as refused:
            customer_services.update_customer(
                customer_id=world["walk_in"].id, actor_user_id=ME, contact_persons=[]
            )
        assert refused.value.code == "contact_has_assets"

    def test_a_person_no_asset_names_is_removed(self, world):
        _asset(world, customer_id=world["walk_in"].id)
        customer_services.update_customer(
            customer_id=world["walk_in"].id, actor_user_id=ME, contact_persons=[]
        )
        assert not Contact.all_territories.filter(id=world["ravi"].id).exists()


class TestTheItemFitsTheAsset:
    """R3 (the owner, 2026-12-18): an asset is a copy of an item of its territory."""

    def test_another_territorys_item_is_refused_even_for_the_owner(self, world):
        theirs = ProductCatalog.all_territories.create(
            territory_id=ELSEWHERE, name="Elsewhere RO", item_type=ItemType.GOODS
        )
        root = uuid.uuid4()
        with item_scope(ItemPlace(root, root, sees_everything=True)):
            with pytest.raises(ItemNotForThisTerritoryError):
                _asset(world, item_id=theirs.id)

    def test_its_own_territorys_item_is_taken(self, world):
        ours = ProductCatalog.all_territories.create(
            territory_id=HERE, name="Here RO", item_type=ItemType.GOODS
        )
        root = uuid.uuid4()
        with item_scope(ItemPlace(root, root, sees_everything=True)):
            assert _asset(world, item_id=ours.id).item_id == ours.id
