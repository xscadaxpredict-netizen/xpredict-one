from django.urls import path

from .views import (
    DmsInviteRolesView,
    DmsInviteTerritoriesView,
    DmsPositionChoicesView,
    DmsPositionDetailView,
    DmsPositionPeopleView,
    DmsPositionsView,
    DmsRoleBuilderView,
    DmsRoleDetailView,
    DmsRolesView,
    DmsUserDetailView,
    DmsUserInviteLinkView,
    DmsUserResendInvitationView,
    DmsUserRolesView,
    DmsUserStatusView,
    DmsUsersView,
)

urlpatterns = [
    path("users/", DmsUsersView.as_view(), name="dms-settings-users"),
    path("users/<str:user_id>/", DmsUserDetailView.as_view(), name="dms-settings-user"),
    # A pending person's link and Resend (2026-12-16), before the generic `<action>/`.
    path(
        "users/<str:user_id>/resend-invitation/",
        DmsUserResendInvitationView.as_view(),
        name="dms-settings-user-resend-invitation",
    ),
    path(
        "users/<str:user_id>/invite-link/",
        DmsUserInviteLinkView.as_view(),
        name="dms-settings-user-invite-link",
    ),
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
    # Where Add User may place somebody (TC1, 2026-12-16).
    path(
        "invite-territories/",
        DmsInviteTerritoriesView.as_view(),
        name="dms-settings-invite-territories",
    ),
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
]
