from __future__ import annotations

from django.db.models import QuerySet

from products.sms.site_services.selectors import assets_for_other_apps

from .feasibility_engine import get_master_template_seed_data
from .models import (
    ECDosingCalculation,
    FeasibilityAttachment,
    FeasibilityReport,
    MarketingAsset,
)


def get_active_feasibility_template(water_type: str | None = None) -> dict:
    """
    Returns standard default proposal content without requiring a separate database table.
    """
    return get_master_template_seed_data()


def get_customer_assets() -> QuerySet:
    """
    The customers' machines EC Dosing and Feasibility may be for (2026-12-24).
    SMS's records, read through the function it offers other apps: nobody
    needs SMS to use Tools, and nothing here can change an asset.
    """
    return assets_for_other_apps()


def get_marketing_assets() -> QuerySet[MarketingAsset]:
    return MarketingAsset.objects.all().order_by("-created_at")


def get_feasibility_reports() -> QuerySet[FeasibilityReport]:
    return FeasibilityReport.objects.all().prefetch_related("attachments").order_by("-created_at")


def get_feasibility_report(report_id: str) -> FeasibilityReport | None:
    return FeasibilityReport.objects.filter(id=report_id).prefetch_related("attachments").first()


def get_feasibility_attachments(report_id: str) -> QuerySet[FeasibilityAttachment]:
    return FeasibilityAttachment.objects.filter(report_id=report_id).order_by("-created_at")


def get_ec_calculations(territory_id: str | None = None) -> QuerySet[ECDosingCalculation]:
    qs = ECDosingCalculation.objects.all().select_related("site")
    if territory_id:
        qs = qs.filter(territory_id=territory_id)
    return qs.order_by("-created_at")


def get_ec_calculation(calculation_id: str) -> ECDosingCalculation | None:
    return ECDosingCalculation.objects.filter(id=calculation_id).select_related("site").first()


