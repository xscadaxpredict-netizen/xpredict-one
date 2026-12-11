"""
DMS on the section tree (C79; `permissions/0029`, 2026-11-28): Home, Items,
Sales and the gear's modules. Site Services, Installation & Tech Support,
E-Commerce and Tools are HELD (the owner) -- no sections, permissions unlinked.

WRITTEN OUT, not read from the migration: a test that read the same list it
checks would pass for anything.
"""

from __future__ import annotations

import pytest

from core.permissions.models import AppSection, Permission, Role

pytestmark = pytest.mark.django_db

# Every DMS permission on the tree: code -> (section code, action code).
LINKED = {
    "dms.dashboard.view": ("dashboard", "view"),
    "dms.item.view": ("item", "view"),
    "dms.item.create": ("item", "create"),
    "dms.item.update": ("item", "update"),
    "dms.item.deactivate": ("item", "deactivate"),
    "dms.customer.view": ("customer", "view"),
    "dms.customer.create": ("customer", "create"),
    "dms.customer.update": ("customer", "update"),
    "dms.enquiry.view": ("enquiry", "view"),
    "dms.enquiry.create": ("enquiry", "create"),
    "dms.enquiry.update": ("enquiry", "update"),
    "dms.enquiry.delete": ("enquiry", "delete"),
    "dms.enquiry.add_followup": ("enquiry", "add_followup"),
    "dms.enquiry.edit_followup": ("enquiry", "edit_followup"),
    "dms.enquiry.delete_followup": ("enquiry", "delete_followup"),
    "dms.enquiry.assign": ("enquiry", "assign"),
    "dms.quotation.view": ("quotation", "view"),
    "dms.quotation.create": ("quotation", "create"),
    "dms.quotation.update": ("quotation", "update"),
    "dms.quotation.delete": ("quotation", "delete"),
    "dms.quotation.send": ("quotation", "send"),
    "dms.quotation.download": ("quotation", "download"),
    "dms.quotation.print": ("quotation", "print"),
    "dms.order.view": ("order", "view"),
    "dms.order.confirm": ("order", "confirm"),
    "dms.order.void": ("order", "void"),
    # The sales order flow (`permissions/0030`, 2026-11-28).
    "dms.order.create": ("order", "create"),
    "dms.order.update": ("order", "update"),
    "dms.order.delete": ("order", "delete"),
    "dms.quotation.reject": ("quotation", "reject"),
    # Invoices (`permissions/0035`).
    "dms.invoice.view": ("invoice", "view"),
    "dms.invoice.create": ("invoice", "create"),
    "dms.invoice.void": ("invoice", "void"),
    # Services -> Assets (`permissions/0032`, 2026-12-01).
    "dms.asset.view": ("asset", "view"),
    "dms.asset.create": ("asset", "create"),
    "dms.asset.update": ("asset", "update"),
    "dms.asset.delete": ("asset", "delete"),
    # Services -> Requests (`permissions/0033`, 2026-12-01).
    "dms.request.view": ("request", "view"),
    "dms.request.create": ("request", "create"),
    "dms.request.update": ("request", "update"),
    "dms.request.delete": ("request", "delete"),
    "dms.request.cancel": ("request", "cancel"),
    # Services -> Work Orders (`permissions/0035`, 2026-12-02).
    "dms.work_order.view": ("work_order", "view"),
    "dms.work_order.create": ("work_order", "create"),
    "dms.work_order.update": ("work_order", "update"),
    "dms.work_order.delete": ("work_order", "delete"),
    "dms.work_order.cancel": ("work_order", "cancel"),
    # Services -> Service Appointments (`permissions/0037`, 2026-12-03).
    "dms.service_appointment.view": ("service_appointment", "view"),
    "dms.service_appointment.create": ("service_appointment", "create"),
    "dms.service_appointment.update": ("service_appointment", "update"),
    "dms.service_appointment.delete": ("service_appointment", "delete"),
    "dms.service_appointment.cancel": ("service_appointment", "cancel"),
    # Services -> AMC Plans (`permissions/0038`, 2026-12-04).
    "dms.amc_plan.view": ("amc_plan", "view"),
    "dms.amc_plan.create": ("amc_plan", "create"),
    "dms.amc_plan.update": ("amc_plan", "update"),
    "dms.amc_plan.delete": ("amc_plan", "delete"),
    "dms.amc_plan.cancel": ("amc_plan", "cancel"),
    # Services -> Scheduled Maintenance (`permissions/0039`, 2026-12-07).
    "dms.maintenance_schedule.view": ("maintenance_schedule", "view"),
    "dms.maintenance_schedule.create": ("maintenance_schedule", "create"),
    "dms.maintenance_schedule.update": ("maintenance_schedule", "update"),
    "dms.maintenance_schedule.delete": ("maintenance_schedule", "delete"),
    "dms.maintenance_schedule.cancel": ("maintenance_schedule", "cancel"),
    # Services -> Service Reports (`permissions/0041`, 2026-12-08).
    "dms.service_report.view": ("service_report", "view"),
    "dms.service_report.create": ("service_report", "create"),
    "dms.service_report.update": ("service_report", "update"),
    "dms.service_report.sign": ("service_report", "sign"),
    "dms.service_report.reopen": ("service_report", "reopen"),
    # Purchase -> Purchase Orders (`permissions/0044`, 2026-12-11).
    "dms.purchase_order.view": ("purchase_order", "view"),
    "dms.purchase_order.create": ("purchase_order", "create"),
    "dms.purchase_order.update": ("purchase_order", "update"),
    "dms.purchase_order.delete": ("purchase_order", "delete"),
    "dms.purchase_order.send": ("purchase_order", "send"),
    "dms.purchase_order.cancel": ("purchase_order", "cancel"),
    "dms.techno_commercial.view": ("techno_commercial", "view"),
    "dms.techno_commercial.create": ("techno_commercial", "create"),
    "dms.techno_commercial.update": ("techno_commercial", "update"),
    "dms.techno_commercial.delete": ("techno_commercial", "delete"),
    "dms.techno_commercial.download": ("techno_commercial", "download"),
    "dms.commission.view": ("commission", "view"),
    "dms.commission.record_payout": ("commission", "record_payout"),
    "dms.user.view": ("user", "view"),
    "dms.user.create": ("user", "create"),
    "dms.user.update": ("user", "update"),
    "dms.user.deactivate": ("user", "deactivate"),
    "dms.user.delete": ("user", "delete"),
    "dms.role.view": ("role", "view"),
    "dms.role.create": ("role", "create"),
    "dms.role.update": ("role", "update"),
    "dms.role.delete": ("role", "delete"),
    "dms.territory.view": ("territory", "view"),
    "dms.territory.create": ("territory", "create"),
    "dms.territory.update": ("territory", "update"),
    "dms.territory.set_status": ("territory", "set_status"),
    "dms.territory.delete": ("territory", "delete"),
    "dms.position.view": ("position", "view"),
    "dms.position.create": ("position", "create"),
    "dms.position.update": ("position", "update"),
    "dms.position.delete": ("position", "delete"),
    "dms.sharing.view": ("sharing", "view"),
    "dms.sharing.update": ("sharing", "update"),
    "dms.bank_account.view": ("bank_account", "view"),
    "dms.bank_account.create": ("bank_account", "create"),
    "dms.bank_account.update": ("bank_account", "update"),
    "dms.bank_account.delete": ("bank_account", "delete"),
    # Masters -> AMC Types (`permissions/0040`, 2026-12-07).
    "dms.amc_type.view": ("amc_type", "view"),
    "dms.amc_type.create": ("amc_type", "create"),
    "dms.amc_type.update": ("amc_type", "update"),
    "dms.amc_type.delete": ("amc_type", "delete"),
}

# The gear's: held by no role, the owner alone (by rule).
OWNER_ONLY = {
    code
    for code, (section, _action) in LINKED.items()
    if section
    in {"item", "user", "role", "territory", "position", "sharing", "bank_account", "amc_type",
        "asset",
        "request", "work_order", "service_appointment", "amc_plan",
        "maintenance_schedule", "service_report"}
}


def tree() -> list[tuple[str, str, str, str | None]]:
    """(level, code, name, parent code), parents first, siblings in order."""
    rows = []

    def walk(parent):
        for section in AppSection.objects.filter(app_id="dms", parent=parent).order_by(
            "display_order"
        ):
            rows.append((section.level, section.code, section.name, parent and parent.code))
            walk(section)

    walk(None)
    return rows


def held(role_code: str) -> set[str]:
    return set(
        Role.objects.get(code=role_code, organization_id__isnull=True).permissions.values_list(
            "code", flat=True
        )
    )


class TestTheTree:
    def test_is_the_sidebars_and_the_gears(self):
        assert tree() == [
            ("module", "home", "Home", None),
            ("sub_module", "dashboard", "Dashboard", "home"),
            ("module", "items", "Items", None),
            ("sub_module", "item", "Items", "items"),
            ("module", "sales", "Sales", None),
            # One Customer with its contact persons (`permissions/0034`, 2026-12-01).
            ("sub_module", "customer", "Customers", "sales"),
            ("sub_module", "enquiry", "Enquiries", "sales"),
            ("sub_module", "quotation", "Quotations", "sales"),
            ("sub_module", "order", "Sales Orders", "sales"),
            ("sub_module", "invoice", "Invoices", "sales"),
            ("sub_module", "techno_commercial", "Techno-Commercial", "sales"),
            ("sub_module", "commission", "Commissions", "sales"),
            # Purchase, after Sales (`permissions/0044`, 2026-12-11).
            ("module", "purchase", "Purchase", None),
            ("sub_module", "purchase_order", "Purchase Orders", "purchase"),
            ("module", "services", "Services", None),
            # Assets, Requests, Work Orders (`permissions/0036`, 2026-12-03).
            ("sub_module", "asset", "Assets", "services"),
            ("sub_module", "request", "Requests", "services"),
            ("sub_module", "work_order", "Work Orders", "services"),
            # Service Appointments, fourth (`permissions/0037`, 2026-12-03).
            ("sub_module", "service_appointment", "Service Appointments", "services"),
            # Service Reports, fifth (`permissions/0041`, 2026-12-08): after the
            # visits they record; AMC Plans and Scheduled Maintenance move down.
            ("sub_module", "service_report", "Service Reports", "services"),
            # AMC Plans, sixth since `permissions/0041` (fifth in `0038`).
            ("sub_module", "amc_plan", "AMC Plans", "services"),
            # Scheduled Maintenance, seventh since `0041` (sixth in `0039`).
            ("sub_module", "maintenance_schedule", "Scheduled Maintenance", "services"),
            ("module", "users_and_roles", "Users & Roles", None),
            ("sub_module", "user", "Users", "users_and_roles"),
            ("sub_module", "role", "Roles", "users_and_roles"),
            ("module", "security_and_controls", "Security & Controls", None),
            ("sub_module", "territory", "Territory Management", "security_and_controls"),
            (
                "sub_module",
                "position_and_sharing",
                "Position and Sharing",
                "security_and_controls",
            ),
            ("tab", "position", "Position", "position_and_sharing"),
            ("tab", "sharing", "Sharing", "position_and_sharing"),
            ("module", "masters", "Masters", None),
            ("sub_module", "bank_account", "Bank Accounts", "masters"),
            # AMC Types, second (`permissions/0040`, 2026-12-07).
            ("sub_module", "amc_type", "AMC Types", "masters"),
        ]

    def test_the_held_modules_have_no_sections(self):
        held_words = {"site_services", "service", "tech_support", "ecommerce", "tools"}
        assert not AppSection.objects.filter(app_id="dms", code__in=held_words).exists()


class TestThePermissions:
    def test_every_linked_one_is_this_list(self):
        linked = {
            p.code: (p.section.code, p.action_id)
            for p in Permission.objects.filter(
                app_id="dms", section__isnull=False
            ).select_related("section")
        }

        assert linked == LINKED

    def test_the_held_modules_and_the_dead_codes_stay_unlinked(self):
        unlinked = set(
            Permission.objects.filter(app_id="dms", section__isnull=True).values_list(
                "code", flat=True
            )
        )

        assert {
            "dms.jobcard.view",
            "dms.appointment.view",
            "dms.ticket.view",
            "dms.manual.manage",
            "dms.store_order.create",
            "dms.calculator.manage",
            "dms.enquiry.close",
            "dms.quotation.approve",
        } <= unlinked
        assert not unlinked & set(LINKED)


class TestWhoHoldsThem:
    """Switching the checks to these codes changes nothing for any built-in role."""

    def test_the_gears_are_held_by_no_role(self):
        for role in Role.objects.filter(app_id="dms"):
            assert not held(role.code) & OWNER_ONLY, role.code

    def test_every_dms_role_sees_the_dashboard(self):
        for role in Role.objects.filter(app_id="dms", organization_id__isnull=True):
            assert "dms.dashboard.view" in held(role.code), role.code

    def test_a_sales_rep_keeps_what_their_checks_opened(self):
        rep = held("dms.sales_representative")

        assert {
            "dms.enquiry.add_followup",
            "dms.enquiry.edit_followup",
            "dms.enquiry.delete_followup",
            "dms.quotation.send",
            "dms.quotation.download",
            "dms.quotation.print",
            "dms.commission.view",
            "dms.techno_commercial.view",
            "dms.techno_commercial.create",
            "dms.techno_commercial.update",
            "dms.techno_commercial.download",
        } <= rep
        # Nothing a rep could not do before: confirming, deleting, paying out.
        assert not {
            "dms.enquiry.delete",
            "dms.quotation.delete",
            "dms.order.confirm",
            "dms.order.void",
            "dms.commission.record_payout",
            "dms.techno_commercial.delete",
        } & rep

    def test_a_manager_holds_every_sales_permission(self):
        sales = {code for code, (section, _a) in LINKED.items() if section in {
            "customer", "enquiry", "quotation", "order", "invoice",
            "techno_commercial", "commission",
        }}

        assert sales <= held("dms.manager")
        assert sales <= held("dms.group_operations")

    def test_the_fleet_viewer_still_changes_nothing(self):
        for code in held("dms.fleet_viewer"):
            assert code.endswith((".view", ".export", ".download", ".print")), code
