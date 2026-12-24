"""
DMS's reporting chart, step 2 (2026-11-27): the RULES -- adding, editing
(with Reports to, which moves), deleting, and a person's position on their DMS
grant. The screens are step 4; "required for DMS" switches on in step 5 with
them (the owner, 2026-11-27).

As in `test_position_chart.py`, every refusal is asserted by the rule's NAME
(its error class), so a test cannot pass because another rule refused.
"""

from __future__ import annotations

import pytest
from django.utils import timezone

from conftest import TEST_TENANT_ALIAS
from core.accounts.models import User
from core.organizations.exceptions import (
    AppTakesNoPositionError,
    PositionHasChildrenError,
    PositionHeldError,
    PositionIsTheTopError,
    PositionMoveIntoItselfError,
    PositionNameTakenError,
)
from core.organizations.models import (
    ActivationCode,
    Invitation,
    Membership,
    MembershipAppAccess,
    MembershipStatus,
    Organization,
    Position,
)
from core.organizations.services import (
    accept_invitation,
    add_position,
    delete_position,
    edit_position,
    grant_app_access,
    sign_up,
)
from core.permissions.models import AppCode, Role
from shared.exceptions import InvalidInputError, NotFoundError

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

PASSWORD = "correct horse battery staple"


def make_org(slug: str = "apex") -> Organization:
    return Organization.objects.create(
        name=slug.title(), slug=slug, db_name=f"xpredict_pos_{slug}", db_host="127.0.0.1"
    )


def fresh(position: Position) -> Position:
    return Position.objects.get(pk=position.pk)


def reports_to(position: Position) -> Position:
    """The position this one reports to (its parent), by path."""
    position = fresh(position)
    return Position.objects.get(
        organization=position.organization, path=position.path[: -Position.steplen]
    )


def person(org: Organization, email: str = "ravi@apex.test") -> Membership:
    user = User.objects.create_user(email=email, password="x")
    return Membership.objects.create(user=user, organization=org, status=MembershipStatus.ACTIVE)


def dms_role() -> Role:
    return Role.objects.get(app_id=AppCode.DMS, code="dms.group_operations")


def give_dms(membership: Membership, **extra) -> MembershipAppAccess:
    return grant_app_access(
        membership=membership, app=AppCode.DMS, role=dms_role(), territories=[], **extra
    )


def give_crm(membership: Membership, **extra) -> MembershipAppAccess:
    return grant_app_access(
        membership=membership,
        app=AppCode.CRM,
        role=Role.objects.get(app_id=AppCode.CRM, organization_id__isnull=True),
        territories=[],
        **extra,
    )


class TestAddPosition:
    def test_adds_under_the_organisation_by_default(self):
        org = make_org()

        manager = add_position(organization=org, name="  Sales Manager ")

        assert manager.name == "Sales Manager"
        assert reports_to(manager).is_root is True
        # "Share records with peers" is off unless asked (the owner).
        assert manager.share_with_peers is False

    def test_reports_to_another_position(self):
        org = make_org()
        manager = add_position(organization=org, name="Sales Manager")

        executive = add_position(
            organization=org,
            name="Sales Executive",
            reports_to_id=manager.pk,
            share_with_peers=True,
            description="Field sales",
        )

        assert reports_to(executive).pk == manager.pk
        assert (executive.share_with_peers, executive.description) == (True, "Field sales")

    def test_needs_a_name(self):
        with pytest.raises(InvalidInputError):
            add_position(organization=make_org(), name="   ")

    def test_one_name_per_chart_whatever_the_case(self):
        org = make_org()
        add_position(organization=org, name="Sales Manager")

        with pytest.raises(PositionNameTakenError):
            add_position(organization=org, name="sales manager")

    def test_another_organisations_position_is_not_found(self):
        theirs = add_position(organization=make_org("other"), name="Their Manager")

        with pytest.raises(NotFoundError):
            add_position(organization=make_org(), name="Executive", reports_to_id=theirs.pk)


class TestEditPosition:
    def test_changes_the_details(self):
        org = make_org()
        manager = add_position(organization=org, name="Sales Manager")

        edited = edit_position(
            position=manager, name="Sales Head", description="Leads sales", share_with_peers=True
        )

        assert (edited.name, edited.description, edited.share_with_peers) == (
            "Sales Head",
            "Leads sales",
            True,
        )
        # Reports to left out: it stays where it was.
        assert reports_to(edited).is_root is True

    def test_reports_to_moves_it_and_everything_under_it(self):
        org = make_org()
        north = add_position(organization=org, name="North Head")
        manager = add_position(organization=org, name="Sales Manager")
        executive = add_position(organization=org, name="Executive", reports_to_id=manager.pk)

        edit_position(position=manager, reports_to_id=north.pk)

        assert reports_to(manager).pk == north.pk
        assert reports_to(executive).pk == manager.pk
        assert fresh(executive).path.startswith(fresh(north).path)

    def test_reports_to_none_moves_it_to_the_top(self):
        org = make_org()
        manager = add_position(organization=org, name="Sales Manager")
        executive = add_position(organization=org, name="Executive", reports_to_id=manager.pk)

        edit_position(position=executive, reports_to_id=None)

        assert reports_to(executive).is_root is True

    def test_never_under_itself(self):
        org = make_org()
        manager = add_position(organization=org, name="Sales Manager")

        with pytest.raises(PositionMoveIntoItselfError):
            edit_position(position=manager, reports_to_id=manager.pk)

    def test_never_under_a_position_below_it(self):
        org = make_org()
        manager = add_position(organization=org, name="Sales Manager")
        executive = add_position(organization=org, name="Executive", reports_to_id=manager.pk)

        with pytest.raises(PositionMoveIntoItselfError):
            edit_position(position=manager, reports_to_id=executive.pk)

    def test_a_refused_move_saves_nothing(self):
        org = make_org()
        manager = add_position(organization=org, name="Sales Manager")
        executive = add_position(organization=org, name="Executive", reports_to_id=manager.pk)

        with pytest.raises(PositionMoveIntoItselfError):
            edit_position(position=manager, name="Renamed", reports_to_id=executive.pk)

        assert fresh(manager).name == "Sales Manager"

    def test_the_name_stays_unique(self):
        org = make_org()
        add_position(organization=org, name="Sales Manager")
        other = add_position(organization=org, name="Service Manager")

        with pytest.raises(PositionNameTakenError):
            edit_position(position=other, name="SALES MANAGER")
        # Its own name, unchanged, is fine.
        assert edit_position(position=other, name="Service Manager").name == "Service Manager"

    def test_the_top_is_not_edited(self):
        top = Position.objects.root_for(make_org())

        with pytest.raises(PositionIsTheTopError):
            edit_position(position=top, name="Head Office")


class TestDeletePosition:
    def test_deletes_an_unused_position(self):
        org = make_org()
        manager = add_position(organization=org, name="Sales Manager")

        delete_position(position=manager)

        assert not Position.objects.filter(pk=manager.pk).exists()
        # The top's count of positions under it follows (the tree manager's delete).
        assert Position.objects.root_for(org).numchild == 0

    def test_refused_while_positions_report_to_it(self):
        org = make_org()
        manager = add_position(organization=org, name="Sales Manager")
        add_position(organization=org, name="Executive", reports_to_id=manager.pk)

        with pytest.raises(PositionHasChildrenError):
            delete_position(position=manager)

    def test_refused_while_somebody_holds_it(self):
        org = make_org()
        manager = add_position(organization=org, name="Sales Manager")
        give_dms(person(org), position=manager)

        with pytest.raises(PositionHeldError) as caught:
            delete_position(position=manager)

        assert (caught.value.people, caught.value.invitations) == (1, 0)

    def test_somebody_holding_it_in_two_apps_counts_once(self):
        """People, not grants (2026-12-17): DMS and CRM are one person."""
        org = make_org()
        manager = add_position(organization=org, name="Sales Manager")
        membership = person(org)
        give_dms(membership, position=manager)
        give_crm(membership, position=manager)

        with pytest.raises(PositionHeldError) as caught:
            delete_position(position=manager)

        assert (caught.value.people, caught.value.invitations) == (1, 0)

    def test_refused_while_a_pending_invitation_gives_it(self):
        org = make_org()
        manager = add_position(organization=org, name="Sales Manager")
        invitation = Invitation.objects.create(
            organization=org,
            email="new@apex.test",
            token="t" * 64,
            expires_at=timezone.now() + timezone.timedelta(days=7),
        )
        invitation.app_grants.create(app_id=AppCode.DMS, role=dms_role(), position=manager)

        with pytest.raises(PositionHeldError) as caught:
            delete_position(position=manager)

        assert (caught.value.people, caught.value.invitations) == (0, 1)

    def test_the_top_is_never_deleted(self):
        top = Position.objects.root_for(make_org())

        with pytest.raises(PositionIsTheTopError):
            delete_position(position=top)


class TestAPersonsPosition:
    def test_given_with_dms(self):
        org = make_org()
        manager = add_position(organization=org, name="Sales Manager")

        grant = give_dms(person(org), position=manager)

        assert grant.position_id == manager.pk

    def test_left_out_a_new_grant_has_none_until_step_5(self):
        org = make_org()

        grant = give_dms(person(org))

        assert grant.position_id is None

    def test_left_out_an_existing_grant_keeps_its_own(self):
        """Moving somebody between territories never loses their place on the chart."""
        org = make_org()
        manager = add_position(organization=org, name="Sales Manager")
        membership = person(org)
        give_dms(membership, position=manager)

        grant = give_dms(membership)

        assert MembershipAppAccess.objects.get(pk=grant.pk).position_id == manager.pk

    def test_changed_and_taken_away(self):
        org = make_org()
        manager = add_position(organization=org, name="Sales Manager")
        executive = add_position(organization=org, name="Executive", reports_to_id=manager.pk)
        membership = person(org)
        give_dms(membership, position=manager)

        assert give_dms(membership, position=executive).position_id == executive.pk
        assert give_dms(membership, position=None).position_id is None

    def test_nobody_is_placed_at_the_top(self):
        org = make_org()
        top = Position.objects.root_for(org)

        with pytest.raises(PositionIsTheTopError):
            give_dms(person(org), position=top)

    def test_another_organisations_position_is_not_found(self):
        theirs = add_position(organization=make_org("other"), name="Their Manager")

        with pytest.raises(NotFoundError):
            give_dms(person(make_org()), position=theirs)

    def test_every_app_takes_one_from_the_same_chart(self):
        """One chart per organisation (2026-12-17): CRM's people are placed on it too."""
        org = make_org()
        lead = add_position(organization=org, name="CRM Lead")

        grant = give_crm(person(org), position=lead)

        assert grant.position_id == lead.pk

    def test_the_admin_panel_takes_none(self):
        org = make_org()
        manager = add_position(organization=org, name="Sales Manager")
        membership = person(org)

        with pytest.raises(AppTakesNoPositionError):
            grant_app_access(
                membership=membership,
                app=AppCode.ADMIN,
                role=Role.objects.get(code="admin.org_admin"),
                territories=[],
                position=manager,
            )

        assert not MembershipAppAccess.objects.filter(membership=membership).exists()

    def test_a_refused_position_writes_no_grant(self):
        org = make_org()
        top = Position.objects.root_for(org)
        membership = person(org)

        with pytest.raises(PositionIsTheTopError):
            give_dms(membership, position=top)

        assert not MembershipAppAccess.objects.filter(membership=membership).exists()


class TestAnInvitationsPosition:
    def test_the_person_joins_in_the_position_the_invitation_gives(self):
        ActivationCode.objects.create(code="CODE-POS")
        founded = sign_up(
            activation_code="CODE-POS",
            organization_name="Pos Motors",
            email="owner@pos.test",
            password=PASSWORD,
        )
        org = founded.organization
        manager = add_position(organization=org, name="Sales Manager")
        invitation = Invitation.objects.create(
            organization=org,
            email="joiner@pos.test",
            first_name="Join",
            last_name="Er",
            token="pos-token",
            expires_at=timezone.now() + timezone.timedelta(days=7),
        )
        invitation.app_grants.create(app_id=AppCode.DMS, role=dms_role(), position=manager)

        accepted = accept_invitation(token="pos-token", password=PASSWORD)

        grant = MembershipAppAccess.objects.get(membership=accepted.membership, app_id=AppCode.DMS)
        assert grant.position_id == manager.pk
        # And now somebody holds it: delete refuses by name.
        with pytest.raises(PositionHeldError):
            delete_position(position=manager)
