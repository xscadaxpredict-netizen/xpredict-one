"""
The seeded catalogue, checked against what C42 actually decided.

These run against a database the test run builds and throws away, so the
migration is genuinely applied -- the rows below were written by
`0002_seed_catalogue`, not by a fixture standing in for it.

WHAT THESE DELIBERATELY DO NOT DO is re-state `catalogue.py` and compare it to
itself. Asserting that the database holds whatever the module says would pass for
any content at all, including an empty list. Every number and every name below is
written out, so the test fails if the catalogue changes without the decision
changing.
"""

from __future__ import annotations

import pytest

from core.permissions.models import AppCode, Permission, Role, RolePermission

pytestmark = pytest.mark.django_db


class TestPermissions:
    def test_there_are_111(self):
        """
        C42 settled on 48, C67 added seven, and C72 piece 1 added three
        (`admin.territory.view/create/update`, `permissions/0009`), and C78 one
        (`admin.organization_info.view`, `permissions/0012`) and one more
        (`admin.application.view`, `permissions/0013`), C79's final list
        thirteen (`0018`), and the app tile's Edit one more
        (`admin.user.edit_app`, `0019`, 2026-11-20), and DMS settings' Users
        page one (`dms.user.view`, `0021`, 2026-11-23, held by no role), and its
        Invite User one (`dms.user.create`, `0022`, 2026-11-24), and its rows'
        Edit, Deactivate and Delete three (`0023`, 2026-11-24), and Territory
        Management's four (`dms.territory.*`, `0024`, 2026-11-24), and its Delete
        (`dms.territory.delete`, `0025`) -- then the Dealers screen's seven went
        (`admin.dealer.*`, `admin.territory.*`, `0026`, 2026-11-25), and the position
        chart's four came (`dms.position.*`, `0027`, 2026-11-25), and `main`'s
        `permissions/0005` withdrew `dms.timer_calculation.delete` with the Timer
        Calculation feature (merged 2026-11-26), and Items' four came
        (`dms.item.*`, `0028`, 2026-11-27, held by no role), and DMS joining the
        section tree twenty-seven (`0029`, 2026-11-28), and Invoices' three
        (`dms.invoice.*`, `0032`, 2026-11-30). A number
        that drifts is a decision nobody made -- which is exactly what this
        assertion is for, and it did its job: the seven codes were added with a
        comment saying the catalogue had grown and this test was not updated
        with them.
        """
        # 122: Services -> Assets' four (`0032`, 2026-12-01).
        # 127: Services -> Requests' five (`0033`, 2026-12-01).
        # 123: Sales -> Contacts' four folded into customers (`0034`, 2026-12-01).
        # 126: Invoices' three (`0035_invoices`).
        # 131: Services -> Work Orders' five (`0035_services_work_orders`).
        # 136: Services -> Service Appointments' five (`0037`).
        # 141: Services -> AMC Plans' five (`0038`).
        # 146: Services -> Scheduled Maintenance's five (`0039`).
        # 150: Masters -> AMC Types' four (`0040`).
        # 155: Services -> Service Reports' five (`0041`, 2026-12-08).
        # 161: Purchase -> Purchase Orders' six (`0044`, 2026-12-11).
        # 162: Territory Management's Assign people (T3, `0046`, 2026-12-14).
        # 160: the position chart moves to the Admin panel (`0048`, 2026-12-17):
        # four `admin.position.*` in, four `dms.position.*` and two
        # `dms.sharing.*` out.
        # 142: the eighteen car-dealer permissions went (`0050`, 2026-12-17).
        # 147: Geography's five (`0052`, 2026-12-22).
        # 168: SMS's fifty-five came and the thirty-four of them that were DMS's
        # Services went (`permissions/0056`, 2026-12-24).
        # 169: starting a visit (`permissions/0058`, 2026-12-26).
        assert Permission.objects.count() == 169

    def test_split_by_app_as_decided(self):
        """
        DMS went 36 -> 43 with C67's seven: two for the reference library
        (manuals, videos), three for tools (marketing material, the calculator
        constants, deleting a saved calculation) and two for store orders.
        Administration went 11 -> 14 with C72's territory three, and to 16 with
        C78's `admin.organization_info.view` and `admin.application.view`, to
        29 with C79's final list and to 30 with `admin.user.edit_app`. DMS went
        to 44 with `dms.user.view` (DMS settings' Users page, `0021`) and 45 with
        `dms.user.create` (its Invite User, `0022`), and 48 with its rows' Edit,
        Deactivate and Delete (`0023`), and 52 with Territory Management's four
        (`0024`), 53 with its Delete (`0025`), 57 with the position chart's four
        (`0027`), 56 when `main`'s `0005` took the timer calculation's, 60 with
        Items' four (`0028`), 87 with the section tree's twenty-seven (`0029`), 97 with
        Invoices' three (`0032`). Each app
        is asserted separately so a change to one cannot quietly reach another.
        """
        # 28: Territory Management's five (T2b, `permissions/0045`, 2026-12-14).
        # 29: its Assign people (T3, `permissions/0046`).
        # 33: Security & Controls -> Position's four (`permissions/0048`).
        # 38: Security & Controls -> Geography's five (`permissions/0052`).
        assert Permission.objects.filter(app_id=AppCode.ADMIN).count() == 38
        # 98: Services -> Assets' four (`0032`, 2026-12-01).
        # 103: Services -> Requests' five (`0033`, 2026-12-01).
        # 99: Sales -> Contacts' four folded into customers (`0034`, 2026-12-01).
        # 102: Invoices' three (`0035_invoices`).
        # 107: Services -> Work Orders' five (`0035_services_work_orders`).
        # 112: Services -> Service Appointments' five (`0037`).
        # 117: Services -> AMC Plans' five (`0038`).
        # 122: Services -> Scheduled Maintenance's five (`0039`).
        # 126: Masters -> AMC Types' four (`0040`).
        # 131: Services -> Service Reports' five (`0041`, 2026-12-08).
        # 137: Purchase -> Purchase Orders' six (`0044`, 2026-12-11).
        # 132: Territory Management's five left for the Admin panel
        # (T2b, `permissions/0045`, 2026-12-14).
        # 126: the position chart's four went to the Admin panel and Sharing's
        # two were retired (`permissions/0048`, 2026-12-17).
        # 108: the eighteen car-dealer permissions went (`0050`, 2026-12-17).
        # 74: the seven Services sub-modules' thirty-four went to SMS (`0056`).
        assert Permission.objects.filter(app_id=AppCode.DMS).count() == 74
        assert Permission.objects.filter(app_id=AppCode.SMS).count() == 56
        assert Permission.objects.filter(app_id=AppCode.CRM).count() == 1

    def test_every_code_is_app_resource_action(self):
        """
        The shape is the contract. A code with the wrong number of segments
        cannot be grouped, and one whose first segment is not its app makes
        `app` a second source of truth that can disagree.
        """
        for permission in Permission.objects.all():
            segments = permission.code.split(".")
            assert len(segments) == 3, permission.code
            assert segments[0] == permission.app_id, permission.code

    def test_export_is_its_own_action_on_five_resources(self):
        """
        Reading twenty rows and downloading fifty thousand are different risks,
        so export is never inherited from view (C42).

        FIVE, NOT FOUR. C42's prose said four and omitted orders, while its own
        enumerated list included `order.export` and the total of 48 depended on
        it. This assertion found the contradiction; the prose was corrected,
        because an order list is exactly the thing somebody downloads.
        """
        exports = set(
            Permission.objects.filter(code__endswith=".export").values_list("code", flat=True)
        )

        # ALL FIVE WENT with the car-dealer template (`permissions/0050`,
        # 2026-12-17): no screen offered a download. A download added later
        # comes back as its own action again.
        assert exports == set()

    def test_scope_is_not_in_any_name(self):
        """
        One permission set, narrowed by `Membership.unit_id` (C42). An earlier
        proposal had `org.person.invite` and `unit.person.invite` as separate
        strings; spelling scope into the name makes two things that must agree.
        """
        codes = Permission.objects.values_list("code", flat=True)

        assert not [code for code in codes if code.startswith(("org.", "unit."))]

    def test_every_permission_carries_display_copy(self):
        """
        The Roles page displays a permission rather than checking one (C28), and
        the frontend never parses a code to make it readable (C19). Empty copy
        there is a blank row on screen.
        """
        assert not Permission.objects.filter(label="").exists()
        assert not Permission.objects.filter(group="").exists()
        assert not Permission.objects.filter(module="").exists()


class TestRoles:
    def test_ten_built_ins_ship(self):
        """
        DMS Owner and DMS Admin (2026-12-17; the eight old DMS roles went),
        CRM user, the Admin panel's Organisation admin (Q60, `0010`), and an
        Admin for each other working app (`0055`, 2026-12-24, Q146). The
        test database also keeps the eight old DMS roles as TEST-ONLY rows
        (`conftest.legacy_dms_roles`), so they are left out of the count.
        """
        from tests.legacy_dms_roles import LEGACY_DMS_ROLES

        shipped = Role.objects.filter(organization_id__isnull=True).exclude(
            code__in=LEGACY_DMS_ROLES
        )
        assert sorted(shipped.values_list("code", flat=True)) == [
            "accounts.admin",
            "admin.org_admin",
            "crm.member",
            "dms.admin",
            "dms.owner",
            "ecommerce.admin",
            "inventory.admin",
            "procurement.admin",
            "sms.admin",
            "sms.owner",
        ]

    def test_the_other_apps_admins_hold_no_permission_yet(self):
        """None exist for those apps; each app's own join its Admin when built."""
        apps = ["accounts", "inventory", "procurement", "ecommerce"]
        assert not RolePermission.objects.filter(role__app_id__in=apps).exists()
        assert not Permission.objects.filter(app_id__in=apps).exists()

    def test_the_six_dealer_roles_are_the_real_jobs(self):
        """C35/C36: the roles are the jobs people actually hold at a dealership."""
        names = set(Role.objects.filter(level="unit").values_list("name", flat=True))

        assert names == {
            "Manager",
            "System administrator",
            "Sales representative",
            "Service advisor",
            "Technician",
            "Tech support",
        }

    def test_only_the_two_admin_roles_administer(self):
        """
        `administers` is derived from holding any `admin.*` permission (C40), so
        this asserts the derivation AND the grant at once. Manager runs the
        business; System administrator runs the software at a dealership (C36);
        Organisation admin runs the organisation (Q60).
        """
        administering = {role.code for role in Role.objects.all() if role.administers}

        assert administering == {"dms.system_admin", "admin.org_admin"}

    def test_manager_has_no_user_management(self):
        """
        The one most likely to be assumed to administer -- it carried
        `administers` for an hour once, which is why it is pinned here.
        """
        manager = Role.objects.get(code="dms.manager")

        assert not manager.permissions.filter(app_id=AppCode.ADMIN).exists()

    def test_group_operations_is_managers_set_plus_the_organisation_wide_four(self):
        """
        IT USED TO BE MANAGER'S SET EXACTLY, and that was the clearest proof the
        two axes are separate: identical permissions, different `unit_id`,
        completely different reach. C67 ended that equality deliberately.

        The four resources in the difference have no dealership. `UserManual`,
        `MachineVideo`, `MarketingAsset` and `CalculatorSettings` inherit
        `BaseModel`, so there is one copy per organisation and `allowed_territories`
        does not confine them -- a unit-level grant would let one dealership's
        Manager change what every other dealership sees.

        THE ASSERTION IS THE DIFFERENCE, NOT THE COUNTS, which is what makes it
        worth keeping. Adding an organisation-wide code to `_MANAGER` by mistake
        fails here, and so does granting Group operations a dealership-level
        capability Manager does not have. The two numbers would both still add
        up.
        """
        manager = Role.objects.get(code="dms.manager")
        group_ops = Role.objects.get(code="dms.group_operations")

        manager_codes = set(manager.permissions.values_list("code", flat=True))
        group_ops_codes = set(group_ops.permissions.values_list("code", flat=True))

        assert group_ops_codes - manager_codes == {
            "dms.manual.manage",
            "dms.video.manage",
            "dms.marketing_asset.manage",
            "dms.calculator.manage",
        }
        # Nothing the other way: a dealership can do everything the group can,
        # within its own dealership.
        assert manager_codes - group_ops_codes == set()
        assert manager.level == "unit"
        assert group_ops.level == "org"

    def test_fleet_viewer_reads_and_exports_but_writes_nothing(self):
        """
        "Changes nothing" is about writes. Reporting across the group is the
        role's whole purpose, so the exports belong -- and so does reading a
        quotation's PDF or a document by downloading or printing it (`0029`).
        """
        codes = set(
            Role.objects.get(code="dms.fleet_viewer").permissions.values_list("code", flat=True)
        )

        assert codes
        for code in codes:
            assert code.endswith((".view", ".export", ".download", ".print")), code

    def test_system_administrator_can_see_the_app_it_arrives_through(self):
        """
        It is granted THROUGH DMS, so with no DMS permissions the app would open
        on an empty sidebar. Supporting software you cannot see is not a job.
        """
        codes = set(
            Role.objects.get(code="dms.system_admin").permissions.values_list("code", flat=True)
        )

        assert "dms.enquiry.view" in codes
        assert "admin.user.create" in codes

    def test_a_dealer_role_never_grants_dealership_management(self):
        """
        A dealer admin manages PEOPLE at their dealership. Creating or closing
        dealerships is the organisation's job, and no `unit` role may do it.
        """
        for role in Role.objects.filter(level="unit"):
            granted = set(role.permissions.values_list("code", flat=True))
            assert not {code for code in granted if code.startswith("admin.dealer.")}, role.code

    def test_no_dealer_role_can_edit_the_organisations_shared_library(self):
        """
        C67: the four library resources have no `unit_id`, so one copy serves
        every dealership and `allowed_territories` cannot confine an edit to one. A
        unit-level grant lets one dealership change what all of them see.

        THIS FAILED ON EVERY DATABASE BUILT FROM SCRATCH until 2026-11-05, and
        nothing noticed. `0002` imported the live `catalogue.py`, where the
        library codes sit in the `tech-support` module that Tech support's
        `_TICKETS` gathers whole -- so the test database, CI and any new
        machine gave the dealership-level Tech support role
        `dms.manual.manage` and `dms.video.manage`, while production (which ran
        `0002` before those codes existed) did not. Every other test here
        passed throughout: none of them asked this question of Tech support.
        """
        library = {
            "dms.manual.manage",
            "dms.video.manage",
            "dms.marketing_asset.manage",
            "dms.calculator.manage",
        }

        for role in Role.objects.filter(level="unit"):
            granted = set(role.permissions.values_list("code", flat=True))
            assert not granted & library, role.code


class TestModulesAreDerived:
    def test_a_role_sees_exactly_the_modules_it_has_permissions_in(self):
        """
        Module visibility is derived, never stored (C42). There is one list, so
        a role cannot see an empty screen or hold buttons on a page it cannot
        reach -- and this is the test that would fail if a `modules` column ever
        appeared and started to disagree.
        """
        sales_rep = Role.objects.get(code="dms.sales_representative")

        modules = set(sales_rep.permissions.values_list("module", flat=True))

        # `home`: the Dashboard, every DMS role's since `0029`.
        assert modules == {"home", "sales"}

    def test_the_system_administrator_sees_users_and_the_dms_modules(self):
        modules = set(
            Role.objects.get(code="dms.system_admin").permissions.values_list("module", flat=True)
        )

        assert modules == {"users", "home", "sales", "tech-support"}

    def test_every_module_is_reachable_by_somebody(self):
        """
        A module nobody can see is a screen nobody can open.

        TWO WAYS TO REACH ONE, which is what this test had to learn. A role
        grants most of them. But `dealers` and `roles` are granted by NO role at
        all — organisation administrators hold every `admin.*` permission through
        STANDING, not through an `AppAccess` row (C40, C42), so nothing in the
        role map mentions them.

        That is not a gap in the seed; it is the design. It does mean the rule
        lives in the `/me` builder rather than in these tables, so this test is
        where it is written down.
        """
        all_modules = set(Permission.objects.values_list("module", flat=True))

        by_role = {
            module
            for role in Role.objects.all()
            for module in role.permissions.values_list("module", flat=True)
        }
        by_standing = set(
            Permission.objects.filter(app_id=AppCode.ADMIN).values_list("module", flat=True)
        )
        # A THIRD WAY since DMS settings (2026-11-23/24): the owner holds every
        # permission by rule, and DMS settings' are held by NO role until the
        # app-admin role is designed (Q63). Named, not derived, so a module
        # nobody can reach still fails here unless somebody decides it is the
        # owner's alone. (`users` is also the Admin panel's module name.)
        # Items too (2026-11-27), until DMS roles are re-mapped (C73 hold).
        # Masters -> Bank Accounts too (`0029`), like the rest of the gear.
        # Services -> Assets too (`0032`, 2026-12-01): the owner alone at first.
        # Purchase too (`0044`, 2026-12-11): its own permissions, owner only.
        # `territories` went to the Admin panel (T2b): held by Organisation admin there.
        # `positions` went to the Admin panel too (`0048`, 2026-12-17).
        by_owner_alone = {"items", "masters", "services", "purchase"}

        assert all_modules == by_role | by_standing | by_owner_alone

    def test_roles_belong_to_the_organisation_admin_alone(self):
        """
        Pinned explicitly, because it is the surprising half of the rule above:
        no APP role may read the role catalogue. That is the organisation's own
        job, and a dealer admin never gets it. (Dealerships were here too until
        the Dealers screen went, 2026-11-25.)

        This said "standing alone" until C72 step 2c: the admin standing became
        Administration's "Organisation admin" role (Q60), which is now the one
        role that reaches them.
        """
        reaching = {
            role.code
            for role in Role.objects.all()
            if role.permissions.filter(module="roles").exists()
        }

        assert reaching == {"admin.org_admin"}


class TestTheSeedCanBeRunAgain:
    """
    MySQL cannot roll a failed migration back (C39), so "run it again" has to be
    safe. A seed that only works on an empty table cannot recover from a partial
    failure, and the recovery is the whole reason this matters.
    """

    @staticmethod
    def _seed():
        """
        Call the migration's own function, not a copy of it --- with the models
        AS THEY WERE AT 0002, which is what Django hands a migration.

        Passing today's registry instead worked until C71 made `app` a foreign
        key: 0002 writes `app="admin"`, which the historical CharField takes and
        today's ForeignKey refuses. Re-running a migration means re-running it
        against its own schema, so that is what this does.
        """
        import importlib

        from django.db import connection
        from django.db.migrations.loader import MigrationLoader

        state = MigrationLoader(connection).project_state(("permissions", "0002_seed_catalogue"))
        module = importlib.import_module("core.permissions.migrations.0002_seed_catalogue")
        module.seed(state.apps, None)

    def test_running_it_again_changes_nothing(self):
        """
        EXCEPT THE RENAMED ROWS, BY DESIGN. `0002` still knows the Admin
        panel's people permissions by their old names (renamed by `0017` and
        `0018`, C79), so re-running it writes those names again. Django never
        re-runs an applied migration; this test does, and the codes it may add
        are exactly those -- and the Dealers screen's four, which `0002` seeded
        and `0026` removed with the screen (2026-11-25).
        """
        before = set(Permission.objects.values_list("code", flat=True))
        roles = Role.objects.count()

        self._seed()

        after = set(Permission.objects.values_list("code", flat=True))
        assert after - before <= {
            "admin.person.view",
            "admin.person.invite",
            "admin.person.update",
            "admin.person.remove",
            "admin.person.set_status",
            "admin.person.resend_invitation",
            "admin.dealer.view",
            "admin.dealer.create",
            "admin.dealer.update",
            "admin.dealer.set_status",
            # And the car-dealer ones `0002` seeded and `0050` removed (2026-12-17).
            "dms.appointment.view",
            "dms.appointment.create",
            "dms.appointment.update",
            "dms.appointment.cancel",
            "dms.jobcard.view",
            "dms.jobcard.create",
            "dms.jobcard.update",
            "dms.jobcard.close",
            "dms.jobcard.export",
            "dms.vehicle.view",
            "dms.vehicle.create",
            "dms.vehicle.update",
            "dms.enquiry.export",
            "dms.quotation.export",
            "dms.order.export",
            "dms.ticket.export",
            "dms.store_order.create",
            "dms.store_order.manage",
        }
        assert before <= after
        assert Role.objects.count() == roles

    def test_it_repairs_a_half_applied_run(self):
        """
        The case this exists for: the migration died part way and left a role
        short of its grants. Running it again must restore them rather than
        leave the role quietly less able than the catalogue says.
        """
        sales_rep = Role.objects.get(code="dms.sales_representative")
        sales_rep.permissions.remove(Permission.objects.get(code="dms.enquiry.create"))

        assert not sales_rep.permissions.filter(code="dms.enquiry.create").exists()

        self._seed()

        assert sales_rep.permissions.filter(code="dms.enquiry.create").exists()

    def test_it_withdraws_a_grant_the_catalogue_no_longer_makes(self):
        """
        The other direction, and the one a seed usually forgets: narrowing a
        role has to take the old permission away. Without this, re-running
        leaves a capability the catalogue says was removed.
        """
        technician = Role.objects.get(code="dms.technician")
        technician.permissions.add(Permission.objects.get(code="admin.user.delete"))

        self._seed()

        assert not technician.permissions.filter(code="admin.user.delete").exists()
