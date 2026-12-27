"""
The addresses of an app's own Users & Roles, under `/<app>/settings/`: the same
thirteen for every app that has them (`config/urls.py` mounts DMS's and SMS's).
"""

from __future__ import annotations

from django.urls import URLPattern, path

from .app_settings_views import (
    AppInviteRolesView,
    AppInviteTerritoriesView,
    AppPositionChoicesView,
    AppRoleBuilderView,
    AppRoleDetailView,
    AppRoleMoveView,
    AppRolesView,
    AppUserDetailView,
    AppUserInviteLinkView,
    AppUserResendInvitationView,
    AppUserRolesView,
    AppUserStatusView,
    AppUsersView,
)

PAGES = [
    ("users/", AppUsersView, "users"),
    ("users/<str:user_id>/", AppUserDetailView, "user"),
    # A pending person's link and Resend (2026-12-16), before the generic `<action>/`.
    (
        "users/<str:user_id>/resend-invitation/",
        AppUserResendInvitationView,
        "user-resend-invitation",
    ),
    ("users/<str:user_id>/invite-link/", AppUserInviteLinkView, "user-invite-link"),
    ("users/<str:user_id>/roles/", AppUserRolesView, "user-roles"),
    ("users/<str:user_id>/<str:action>/", AppUserStatusView, "user-status"),
    ("invite-roles/", AppInviteRolesView, "invite-roles"),
    # Where Add User may place somebody (TC1, 2026-12-16).
    ("invite-territories/", AppInviteTerritoriesView, "invite-territories"),
    # Users & Roles -> Roles (2026-11-28): the app's own role builder.
    ("roles/", AppRolesView, "roles"),
    ("roles/<str:role_code>/", AppRoleDetailView, "role"),
    ("roles/<str:role_code>/move/", AppRoleMoveView, "role-move"),
    ("role-builder/", AppRoleBuilderView, "role-builder"),
    # The positions Add User / Edit may give (position chart step 5).
    ("position-choices/", AppPositionChoicesView, "position-choices"),
]


def app_settings_urls(app: str) -> list[URLPattern]:
    """Every page of `PAGES` for one app, each asking that app's own permissions."""
    return [
        path(route, view.for_app(app).as_view(), name=f"{app}-settings-{name}")
        for route, view, name in PAGES
    ]
