"""
DMS'S OWN LIST OF THE CUSTOMERS' MACHINES (the owner, 2026-12-24).

EC Dosing and Feasibility may be for a customer's installed machine. Assets are
SMS's, and SMS's addresses now refuse whoever has not been given SMS -- so DMS
answers the question itself, through the read function SMS offers other apps.
Same rows, chosen by the territories the person sees in DMS, read only, and only
the few facts the two pages use.
"""

from __future__ import annotations

import uuid

import pytest
from rest_framework.test import APIClient

from config.routers import current_tenant_db
from conftest import TEST_TENANT_ALIAS, a_customer, a_dms_position, add_dealer, joined
from core.organizations.models import ActivationCode, Organization, Position
from core.organizations.services import grant_app_access, sign_up
from core.permissions.models import Role
from products.dms.tools import services
from products.dms.tools.models import ECDosingCalculation, FeasibilityReport
from products.shared.models import ProductCatalog
from products.sms.site_services.models import Asset
from shared.base_models import people_scope, territory_scope
from shared.exceptions import NotFoundError

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])


@pytest.fixture
def tenant():
    token = current_tenant_db.set(TEST_TENANT_ALIAS)
    try:
        with territory_scope(None), people_scope(None):
            yield
    finally:
        current_tenant_db.reset(token)


@pytest.fixture
def world(tenant):
    """Two dealers with a machine each, both recorded by a service person who is nobody here."""
    ActivationCode.objects.create(code="CODE-TOOLS")
    result = sign_up(
        activation_code="CODE-TOOLS",
        organization_name="Apex Water",
        email="owner@apex.test",
        password="correct horse battery staple",
    )
    Organization.objects.filter(pk=result.organization.pk).update(db_name=TEST_TENANT_ALIAS)
    org = Organization.objects.get(pk=result.organization.pk)
    delhi = add_dealer(organization=org, name="Delhi Motors")
    pune = add_dealer(organization=org, name="Pune Motors")
    plant = ProductCatalog.all_territories.create(name="RO Plant", shared=True)

    def machine(place, name):
        return Asset.all_territories.create(
            territory_id=place.pk,
            name=name,
            item=plant,
            serial_number=f"SN-{name}",
            customer=a_customer(place.pk, name=f"{name} Plastics"),
            city="Peenya",
            installed_on="2026-06-02",
            notes="Gate code 4411",
            created_by_user_id=uuid.uuid4(),
        )

    return {
        "org": org,
        "delhi": delhi,
        "pune": pune,
        "ours": machine(delhi, "Narang"),
        "theirs": machine(pune, "Kandhan"),
        "base": f"/api/v1/orgs/{org.slug}/dms/tools",
    }


@pytest.fixture
def ravi(world):
    """A salesperson at Delhi: DMS, not SMS."""
    membership = joined(world["org"], "ravi@apex.test")
    grant_app_access(
        membership=membership,
        app="dms",
        role=Role.objects.get(code="dms.sales_representative"),
        territories=[world["delhi"]],
        position=Position.objects.get(pk=a_dms_position(world["org"])),
    )
    client = APIClient()
    client.force_authenticate(user=membership.user)
    return client


class TestTheList:
    def test_the_machines_of_their_territory_whoever_recorded_them(self, world, ravi):
        rows = ravi.get(f"{world['base']}/asset-choices/").json()
        assert [row["name"] for row in rows] == ["Narang"]

    def test_only_what_the_two_pages_use(self, world, ravi):
        """Not its AMC, warranty or notes: those are SMS's."""
        [row] = ravi.get(f"{world['base']}/asset-choices/").json()
        assert row == {
            "id": str(world["ours"].pk),
            "name": "Narang",
            "serial_number": "SN-Narang",
            "party_name": "Narang Plastics",
            "item": {"id": str(world["ours"].item_id), "name": "RO Plant"},
            "address": {
                "street1": "", "street2": "", "city": "Peenya",
                "state": "", "zip_code": "", "country": "",
            },
            "installed_on": "2026-06-02",
        }  # fmt: skip

    def test_while_sms_itself_refuses_them(self, world, ravi):
        assert ravi.get(f"/api/v1/orgs/{world['org'].slug}/sms/assets/").status_code == 403

    def test_nothing_can_be_changed_through_it(self, world, ravi):
        url = f"{world['base']}/asset-choices/"
        for method in (ravi.post, ravi.put, ravi.patch, ravi.delete):
            assert method(url, {"name": "x"}, format="json").status_code == 405
        assert Asset.all_territories.count() == 2

    def test_somebody_without_dms_is_refused(self, world):
        client = APIClient()
        client.force_authenticate(user=joined(world["org"], "new@apex.test").user)
        assert client.get(f"{world['base']}/asset-choices/").status_code == 403


class TestChoosingOne:
    def dosing(self, asset_id):
        return {"title": "Dose", "asset": asset_id, "input_params": {}, "output_params": {}}

    def test_a_calculation_is_for_one_they_may_choose(self, world, ravi):
        made = ravi.post(
            f"{world['base']}/ec-calculations/",
            self.dosing(str(world["ours"].pk)),
            format="json",
        )
        assert made.status_code == 201, made.content
        assert made.json()["asset_name"] == "Narang"

    @pytest.mark.parametrize("which", ["theirs", "nobodys", "nonsense"])
    def test_never_one_out_of_reach(self, world, ravi, which):
        """The same answer for another dealer's machine as for one that never was."""
        asset_id = {
            "theirs": str(world["theirs"].pk), "nobodys": str(uuid.uuid4()), "nonsense": "abc",
        }[which]  # fmt: skip
        refused = ravi.post(
            f"{world['base']}/ec-calculations/", self.dosing(asset_id), format="json"
        )
        assert refused.status_code == 404
        assert refused.json()["detail"] == "Asset not found."
        assert not ECDosingCalculation.all_territories.exists()

    def test_none_is_fine(self, world, ravi):
        made = ravi.post(f"{world['base']}/ec-calculations/", self.dosing(None), format="json")
        assert made.status_code == 201
        assert made.json()["asset"] is None

    def test_a_feasibility_report_the_same(self, world):
        with territory_scope({world["delhi"].pk}):
            with pytest.raises(NotFoundError):
                services.create_feasibility_report(
                    site_name="x", territory_id=world["delhi"].pk, asset_id=world["theirs"].pk
                )
            report = services.create_feasibility_report(
                site_name="x", territory_id=world["delhi"].pk, asset_id=world["ours"].pk
            )
            with pytest.raises(NotFoundError):
                services.update_feasibility_report(report.pk, asset=str(world["theirs"].pk))
        report.refresh_from_db()
        assert report.asset_id == world["ours"].pk

    def test_a_report_keeps_the_machine_it_already_names(self, world):
        """Saved by somebody who saw both; edited by somebody who sees only Delhi."""
        report = FeasibilityReport.objects.create(
            territory_id=world["delhi"].pk, site_name="x", asset=world["theirs"]
        )
        with territory_scope({world["delhi"].pk}):
            services.update_feasibility_report(
                report.pk, asset=str(world["theirs"].pk), project_title="Renamed"
            )
        report.refresh_from_db()
        assert (report.asset_id, report.project_title) == (world["theirs"].pk, "Renamed")
