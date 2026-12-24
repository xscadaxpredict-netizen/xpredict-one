from __future__ import annotations

from django.db.models import QuerySet

from products.sms.site_services import selectors as service_selectors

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


def asset_choices() -> QuerySet:
    """The installed machines the person may see, by name, for the calculators' picker."""
    return service_selectors.list_assets()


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


