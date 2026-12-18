from django.apps import AppConfig


class SiteServicesConfig(AppConfig):
    """SMS Services: assets, requests, work orders, appointments, reports, AMC, maintenance."""

    name = "products.sms.site_services"
    # Unique across the whole project. Django app labels are global, so every
    # module is prefixed with its product --- "sales" alone would collide the
    # moment another product grows a sales module.
    #
    #
    # RENAMED FROM "dms_site_services" ON 2026-12-16 (the owner: Services lives
    # in SMS only). Django names the tables and records the migrations by
    # label, so existing tenant databases are moved in place by
    # `core.organizations.tenancy.apply_label_renames()` -- which
    # `migrate_all_tenants` and provisioning run BEFORE migrating. Without it
    # Django would build new, empty `sms_services_*` tables beside the old ones.
    label = "sms_services"

    def ready(self) -> None:
        # Connects the signal receivers in handlers.py (none since the old Site
        # Services' visits went, 2026-12-16). Imported for that effect.
        from . import handlers  # noqa: F401
