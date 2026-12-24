"""
Organization-scoped routes, mounted under /api/v1/orgs/<slug>/.

The slug is consumed by `config.middleware.TenantMiddleware` before any view
runs, so views inherit `OrgScopedAPIView` and read `self.organization` rather
than taking a slug argument (C49).
It still appears in the pattern in `config/urls.py` -- the URL is the only
place the organization is named (C3).
"""

from __future__ import annotations

from django.urls import include, path

from core.organizations.api.geography_views import (
    LocationDetailView,
    LocationsView,
    LocationTerritoriesView,
)
from core.organizations.api.position_views import (
    PositionDetailView,
    PositionPeopleView,
    PositionsView,
)
from core.organizations.api.territory_views import (
    PersonCanSeeView,
    TerritoriesView,
    TerritoryAppsView,
    TerritoryAppView,
    TerritoryCandidatesView,
    TerritoryDeletePreviewView,
    TerritoryDetailView,
    TerritoryPeopleView,
    TerritoryPersonView,
    TerritoryStatusView,
)
from core.organizations.api.views import (
    AdminDetailView,
    AdminsView,
    ApplicationMembersView,
    ApplicationPositionsView,
    ApplicationsView,
    InviteLinkView,
    OrganizationProfileView,
    PanelRoleDetailView,
    PanelRoleMoveView,
    PanelRolesView,
    ProvisioningView,
    ResendInvitationView,
    RoleBuilderView,
    UserAppStatusView,
    UserAppView,
    UserDetailView,
    UserStatusView,
    UsersView,
)

app_name = "organizations"

urlpatterns = [
    path("provisioning/", ProvisioningView.as_view(), name="provisioning"),
    # ---------------------------------------------------------------------
    # Administration (C17). An app whose modules are owned by different
    # Django apps, so the prefix is assembled here rather than each module
    # knowing where it is mounted: `users` belongs to this app,
    # `roles` to `core.permissions`.
    #
    # EVERY ROUTE ENDS IN A SLASH, and that is not a style preference.
    # `APPEND_SLASH` is on, so a slashless GET quietly 301s and a slashless
    # POST raises -- which means a frontend calling `/admin/users` would have
    # rendered the list perfectly and 500ed on every button. The URLs in
    # `shell/admin/api/*.ts` were written without them and were corrected to
    # match; it is the same failure shape as the missing CSRF header, where
    # the reads worked and only the writes were broken.
    # ---------------------------------------------------------------------
    path("admin/organization/", OrganizationProfileView.as_view(), name="organization"),
    path("admin/applications/", ApplicationsView.as_view(), name="applications"),
    # The positions Assign applications / Assign users / Edit may give (step 5).
    path(
        "admin/applications/<str:app_code>/positions/",
        ApplicationPositionsView.as_view(),
        name="application-positions",
    ),
    path(
        "admin/applications/<str:app_code>/members/",
        ApplicationMembersView.as_view(),
        name="application-members",
    ),
    # The Roles tab (C78). Not `admin/roles/`: that is the role catalogue the
    # invite and edit forms' pickers read, owned by `core.permissions`.
    path("admin/panel-roles/", PanelRolesView.as_view(), name="panel-roles"),
    # Edit Role (PUT) and Delete Role (DELETE): the organisation's own roles only.
    path(
        "admin/panel-roles/<str:role_code>/",
        PanelRoleDetailView.as_view(),
        name="panel-role-detail",
    ),
    # Move up / Move down in the order (2026-12-23).
    path(
        "admin/panel-roles/<str:role_code>/move/",
        PanelRoleMoveView.as_view(),
        name="panel-role-move",
    ),
    # New Role's grid: the section tree and the roles to copy from (C72 piece 5).
    path("admin/role-builder/", RoleBuilderView.as_view(), name="role-builder"),
    # The Admins tab (C78), on its own permission (C79).
    path("admin/admins/", AdminsView.as_view(), name="admins"),
    # Manage Roles (PUT) and Unassign (DELETE) on one admin's row.
    path("admin/admins/<str:person_id>/", AdminDetailView.as_view(), name="admin-detail"),
    path("admin/users/", UsersView.as_view(), name="users"),
    path("admin/users/<str:user_id>/", UserDetailView.as_view(), name="user-detail"),
    # BEFORE the activate/deactivate route below, which would otherwise match
    # this too -- Django takes the first pattern that fits, so a generic
    # `<str:action>` placed first would swallow every sibling action and hand
    # "resend-invitation" to the status view as a status.
    path(
        "admin/users/<str:user_id>/resend-invitation/",
        ResendInvitationView.as_view(),
        name="user-resend-invitation",
    ),
    # Assign applications (C83) is GONE (the owner, 2026-12-22): apps are
    # given by placing somebody in a territory. `apps/` alone matches nothing.
    # "Can see records of" (T4), before the generic `<app>/<action>/`.
    path(
        "admin/users/<str:user_id>/apps/<str:app>/can-see/",
        PersonCanSeeView.as_view(),
        name="user-app-can-see",
    ),
    # The app tile (the owner, 2026-11-20): Edit (PUT) and Unassign (DELETE)
    # on one app, and Disable / Enable as their own actions.
    path(
        "admin/users/<str:user_id>/apps/<str:app>/",
        UserAppView.as_view(),
        name="user-app",
    ),
    path(
        "admin/users/<str:user_id>/apps/<str:app>/<str:action>/",
        UserAppStatusView.as_view(),
        name="user-app-status",
    ),
    # BEFORE the <str:action> route too, and for the same reason: a generic
    # trailing segment placed first swallows every sibling.
    path(
        "admin/users/<str:user_id>/invite-link/",
        InviteLinkView.as_view(),
        name="user-invite-link",
    ),
    # One route, two actions, because the rule is currently symmetrical --- the
    # view says what would split them. The view also refuses any other verb,
    # rather than treating an unrecognised one as "deactivate", which is what
    # a bare else would do.
    path(
        "admin/users/<str:user_id>/<str:action>/",
        UserStatusView.as_view(),
        name="user-status",
    ),
    # INVITATIONS, NOT USERS, and the URL says so (C51). Inviting creates an
    # `Invitation`, never a membership -- the person may not have an account at
    # all -- so posting to /users/ would name a row this request does not make.
    path("admin/invitations/", UsersView.as_view(), name="invitations"),
    # Security & Controls -> Territory Management (T2b, 2026-12-14; moved from
    # DMS settings): the organisation's one territory tree.
    path("admin/territories/", TerritoriesView.as_view(), name="territories"),
    path(
        "admin/territories/<str:territory_id>/",
        TerritoryDetailView.as_view(),
        name="territory",
    ),
    # Delete territory's summary, before the generic `<action>/`.
    path(
        "admin/territories/<str:territory_id>/delete-preview/",
        TerritoryDeletePreviewView.as_view(),
        name="territory-delete-preview",
    ),
    # Apps per territory (T3): Switch on / Switch off, before `<action>/`.
    path(
        "admin/territories/<str:territory_id>/apps/",
        TerritoryAppsView.as_view(),
        name="territory-apps",
    ),
    path(
        "admin/territories/<str:territory_id>/apps/<str:app>/",
        TerritoryAppView.as_view(),
        name="territory-app",
    ),
    # A territory's People tab, before the generic `<action>/`; candidates
    # before `<person_id>/`, which would otherwise take the word.
    path(
        "admin/territories/<str:territory_id>/people/",
        TerritoryPeopleView.as_view(),
        name="territory-people",
    ),
    path(
        "admin/territories/<str:territory_id>/people/candidates/",
        TerritoryCandidatesView.as_view(),
        name="territory-candidates",
    ),
    path(
        "admin/territories/<str:territory_id>/people/<str:person_id>/",
        TerritoryPersonView.as_view(),
        name="territory-person",
    ),
    path(
        "admin/territories/<str:territory_id>/<str:action>/",
        TerritoryStatusView.as_view(),
        name="territory-status",
    ),
    # Security & Controls -> Position (the owner, 2026-12-17; moved from DMS
    # settings): the organisation's one position chart.
    # Security & Controls -> Geography (the owner, 2026-12-22): the organisation's
    # map, to which every territory is assigned.
    path("admin/geography/", LocationsView.as_view(), name="locations"),
    path("admin/geography/<str:location_id>/", LocationDetailView.as_view(), name="location"),
    path(
        "admin/geography/<str:location_id>/territories/",
        LocationTerritoriesView.as_view(),
        name="location-territories",
    ),
    path("admin/positions/", PositionsView.as_view(), name="positions"),
    path("admin/positions/<str:position_id>/", PositionDetailView.as_view(), name="position"),
    path(
        "admin/positions/<str:position_id>/people/",
        PositionPeopleView.as_view(),
        name="position-people",
    ),
    path("admin/", include("core.permissions.api.urls")),
]
