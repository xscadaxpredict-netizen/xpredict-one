from django.urls import path

from .views import (
    DmsInviteRolesView,
    DmsPositionChoicesView,
    DmsPositionDetailView,
    DmsPositionPeopleView,
    DmsPositionsView,
    DmsRoleBuilderView,
    DmsRoleDetailView,
    DmsRolesView,
    DmsTerritoriesView,
    DmsTerritoryDeletePreviewView,
    DmsTerritoryDetailView,
    DmsTerritoryPeopleView,
    DmsTerritoryPersonMoveView,
    DmsTerritoryPersonView,
    DmsTerritoryStatusView,
    DmsUserDetailView,
    DmsUserRolesView,
    DmsUserStatusView,
    DmsUsersView,
)

urlpatterns = [
    path("users/", DmsUsersView.as_view(), name="dms-settings-users"),
    path("users/<str:user_id>/", DmsUserDetailView.as_view(), name="dms-settings-user"),
    path(
        "users/<str:user_id>/roles/",
        DmsUserRolesView.as_view(),
        name="dms-settings-user-roles",
    ),
    path(
        "users/<str:user_id>/<str:action>/",
        DmsUserStatusView.as_view(),
        name="dms-settings-user-status",
    ),
    path("invite-roles/", DmsInviteRolesView.as_view(), name="dms-settings-invite-roles"),
    # Users & Roles -> Roles (2026-11-28): DMS's own role builder.
    path("roles/", DmsRolesView.as_view(), name="dms-settings-roles"),
    path("roles/<str:role_code>/", DmsRoleDetailView.as_view(), name="dms-settings-role"),
    path("role-builder/", DmsRoleBuilderView.as_view(), name="dms-settings-role-builder"),
    # The positions Add User / Edit may give (position chart step 5).
    path(
        "position-choices/",
        DmsPositionChoicesView.as_view(),
        name="dms-settings-position-choices",
    ),
    # Position and Sharing -> Position (2026-11-27, position chart step 3).
    path("positions/", DmsPositionsView.as_view(), name="dms-settings-positions"),
    path(
        "positions/<str:position_id>/",
        DmsPositionDetailView.as_view(),
        name="dms-settings-position",
    ),
    path(
        "positions/<str:position_id>/people/",
        DmsPositionPeopleView.as_view(),
        name="dms-settings-position-people",
    ),
    # Security & Controls -> Territory Management (2026-11-24).
    path("territories/", DmsTerritoriesView.as_view(), name="dms-settings-territories"),
    path(
        "territories/<str:territory_id>/",
        DmsTerritoryDetailView.as_view(),
        name="dms-settings-territory",
    ),
    # Delete territory's summary (2026-11-24), before the generic `<action>/`.
    path(
        "territories/<str:territory_id>/delete-preview/",
        DmsTerritoryDeletePreviewView.as_view(),
        name="dms-settings-territory-delete-preview",
    ),
    # A territory's People tab (2026-11-24), before the generic `<action>/`.
    path(
        "territories/<str:territory_id>/people/",
        DmsTerritoryPeopleView.as_view(),
        name="dms-settings-territory-people",
    ),
    path(
        "territories/<str:territory_id>/people/<str:person_id>/",
        DmsTerritoryPersonView.as_view(),
        name="dms-settings-territory-person",
    ),
    path(
        "territories/<str:territory_id>/people/<str:person_id>/move/",
        DmsTerritoryPersonMoveView.as_view(),
        name="dms-settings-territory-person-move",
    ),
    path(
        "territories/<str:territory_id>/<str:action>/",
        DmsTerritoryStatusView.as_view(),
        name="dms-settings-territory-status",
    ),
]
