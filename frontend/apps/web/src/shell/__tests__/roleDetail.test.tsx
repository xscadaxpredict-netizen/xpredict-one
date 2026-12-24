/**
 * A role opened beside the Roles tab (the owner, 2026-11-20, from Zoho's):
 * a custom role's ⋮ (Edit, Delete) on its row, a side panel with Permissions
 * and Users, and the panel's own ⋮ (Assign Users, Edit, Delete). Edit Role and
 * Delete Role work on `admin.role.update` / `delete`; Assign Users is still
 * drawn only. No Clone Role: the owner does not want it.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { ApiError } from "@xpredict/api-client";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import AdminRoutes from "../admin/routes";
import type * as adminsApi from "../admin/api/admins";
import { fetchAdmins } from "../admin/api/admins";
import type * as rolesApi from "../admin/api/roles";
import {
  deletePanelRole,
  fetchPanelRoles,
  fetchRoleBuilder,
  movePanelRole,
  updatePanelRole,
} from "../admin/api/roles";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { ADMIN_PANEL_TREE, ROLE_ORDER, appAccess, me, membership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

vi.mock("../admin/api/roles", async (importOriginal) => ({
  ...(await importOriginal<typeof rolesApi>()),
  fetchPanelRoles: vi.fn(),
  fetchRoleBuilder: vi.fn(),
  updatePanelRole: vi.fn(),
  deletePanelRole: vi.fn(),
  movePanelRole: vi.fn(),
}));

vi.mock("../admin/api/admins", async (importOriginal) => ({
  ...(await importOriginal<typeof adminsApi>()),
  fetchAdmins: vi.fn(),
}));

vi.mock("../hooks/useNotifications", () => ({
  useNotifications: () => ({
    notifications: [],
    readIds: new Set<string>(),
    unreadCount: 0,
    markAsRead: vi.fn(),
    markAllAsRead: vi.fn(),
  }),
}));

const mockFetchMe = vi.mocked(fetchMe);
const mockPanelRoles = vi.mocked(fetchPanelRoles);
const mockBuilder = vi.mocked(fetchRoleBuilder);
const mockAdmins = vi.mocked(fetchAdmins);
const mockUpdate = vi.mocked(updatePanelRole);
const mockDelete = vi.mocked(deletePanelRole);

const withAdmin = [{ path: "admin/*", element: <AdminRoutes /> }];
const ROLES = "/acme-motors/admin/admins-and-roles/roles";

const OWNER: rolesApi.PanelRole = {
  code: "owner",
  name: "Organization Owner",
  summary: "Every permission, by rule.",
  built_in: true,
  users: 1,
  modified_by: null,
  ...ROLE_ORDER,
  grantable: false,
  organisation_only: false,
};
const ORG_ADMIN: rolesApi.PanelRole = {
  code: "admin.org_admin",
  name: "Organization Admin",
  summary: "Runs the organisation.",
  built_in: true,
  users: 1,
  modified_by: null,
  ...ROLE_ORDER,
  grantable: true,
  organisation_only: true,
};
const CUSTOM: rolesApi.PanelRole = {
  code: "admin.custom_abc",
  name: "AU Admin",
  summary: "",
  built_in: false,
  users: 0,
  modified_by: "Anita Fernandes",
  ...ROLE_ORDER,
  grantable: true,
  organisation_only: false,
};

const BUILDER: rolesApi.RoleBuilder = {
  modules: [
    {
      code: "user_management",
      name: "User Management",
      rows: [
        {
          code: "user",
          name: "Users",
          actions: [
            { code: "view", name: "View", kind: "basic", permission: "admin.user.view" },
            { code: "create", name: "Create", kind: "basic", permission: "admin.user.create" },
            { code: "assign_app", name: "Assign app", kind: "special", permission: "admin.user.assign_app" },
          ],
        },
      ],
    },
  ],
  templates: [
    { code: "admin.org_admin", name: "Organization Admin", permissions: ["admin.user.view"] },
    { code: "admin.custom_abc", name: "AU Admin", permissions: ["admin.user.view", "admin.user.assign_app"] },
  ],
};

beforeEach(() => {
  vi.clearAllMocks();
  window.localStorage.clear();
  useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
  mockFetchMe.mockResolvedValue(
    me({
      memberships: [
        membership({
          role: "admin",
          apps: [
            appAccess("dms"),
            appAccess("admin", {
              modules: ADMIN_PANEL_TREE,
              permissions: ["admin.role.view", "admin.role.create", "admin.admin.view"],
            }),
          ],
        }),
      ],
    }),
  );
  mockPanelRoles.mockResolvedValue([OWNER, ORG_ADMIN, CUSTOM]);
  mockBuilder.mockResolvedValue(BUILDER);
  mockAdmins.mockResolvedValue([
    { id: "m-1", first_name: "Asha", last_name: "Rao", email: "asha@acme.test", role: "owner", admin_role: { code: "owner", name: "Organization Owner" }, status: "active", apps_managed: [] },
    { id: "m-2", first_name: "Ravi", last_name: "Kumar", email: "ravi@acme.test", role: "admin", admin_role: { code: "admin.org_admin", name: "Organization Admin" }, status: "active", apps_managed: [] },
  ]);
});

async function openMenu(button: HTMLElement) {
  fireEvent.keyDown(button, { key: "Enter" });
  return screen.findByRole("menu");
}

async function openRole(code: string, name: string) {
  renderRoute({ path: `${ROLES}/${code}`, children: withAdmin });
  return screen.findByRole("complementary", { name });
}

describe("the custom role's ⋮ on its row", () => {
  it("offers Edit, Move and Delete -- no Clone -- greyed without update and delete", async () => {
    renderRoute({ path: ROLES, children: withAdmin });

    const row = await screen.findByRole("row", { name: /AU Admin/ });
    const menu = await openMenu(within(row).getByRole("button", { name: "More actions for AU Admin" }));

    const items = within(menu).getAllByRole("menuitem");
    expect(items.map((item) => item.textContent)).toEqual([
      "Edit Role",
      "Move up",
      "Move down",
      "Delete Role",
    ]);
    for (const item of items) expect(item).toHaveAttribute("aria-disabled", "true");
  });

  it("is not on a built-in role: they cannot be changed", async () => {
    renderRoute({ path: ROLES, children: withAdmin });

    const row = await screen.findByRole("row", { name: /Organization Admin/ });

    expect(within(row).queryByRole("button", { name: /More actions/ })).toBeNull();
  });
});

describe("a role opened beside the list", () => {
  it("opens from its row, with Permissions and Users", async () => {
    renderRoute({ path: ROLES, children: withAdmin });

    fireEvent.click(await screen.findByRole("link", { name: "AU Admin" }));

    const panel = await screen.findByRole("complementary", { name: "AU Admin" });
    expect(within(panel).getAllByRole("tab").map((tab) => tab.textContent)).toEqual([
      "Permissions",
      "Users",
    ]);
  });

  it("says when a role is only for the whole organisation (TB2)", async () => {
    const admin = await openRole("admin.org_admin", "Organization Admin");
    expect(
      within(admin).getByText("Organisation only — never given to a territory admin"),
    ).toBeInTheDocument();
  });

  it("says nothing of the kind for a role a territory admin may hold", async () => {
    const custom = await openRole("admin.custom_abc", "AU Admin");
    expect(within(custom).queryByText(/Organisation only/)).toBeNull();
  });

  it("shows what the role holds, page by page", async () => {
    const panel = await openRole("admin.custom_abc", "AU Admin");

    expect(await within(panel).findByLabelText("View: held")).toBeInTheDocument();
    expect(within(panel).getByLabelText("Assign app: held")).toBeInTheDocument();
    expect(within(panel).getByLabelText("Create: not held")).toBeInTheDocument();
  });

  it("offers Add Description when the role has none", async () => {
    const panel = await openRole("admin.custom_abc", "AU Admin");

    expect(within(panel).getByRole("button", { name: "Add Description" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
  });

  it("has a ⋮ for a custom role: Assign Users, Edit, Move, Delete -- greyed without the rights", async () => {
    const panel = await openRole("admin.custom_abc", "AU Admin");

    const menu = await openMenu(
      within(panel).getByRole("button", { name: "More actions for AU Admin" }),
    );

    const items = within(menu).getAllByRole("menuitem");
    expect(items.map((item) => item.textContent)).toEqual([
      "Assign Users",
      "Edit Role",
      "Move up",
      "Move down",
      "Delete Role",
    ]);
    for (const item of items) expect(item).toHaveAttribute("aria-disabled", "true");
  });

  it("has no ⋮ for a built-in role", async () => {
    const panel = await openRole("admin.org_admin", "Organization Admin");

    expect(within(panel).queryByRole("button", { name: /More actions/ })).toBeNull();
  });

  it("says nobody holds a custom role yet", async () => {
    const panel = await openRole("admin.custom_abc", "AU Admin");

    fireEvent.click(within(panel).getByRole("tab", { name: "Users" }));

    expect(await within(panel).findByText(/Nobody has this role yet/)).toBeInTheDocument();
  });

  it("lists a custom role's own holders, and not under Organization Admin (C89)", async () => {
    mockAdmins.mockResolvedValue([
      { id: "m-2", first_name: "Ravi", last_name: "Kumar", email: "ravi@acme.test", role: "admin", admin_role: { code: "admin.org_admin", name: "Organization Admin" }, status: "active", apps_managed: [] },
      { id: "m-3", first_name: "Meena", last_name: "Iyer", email: "meena@acme.test", role: "custom", admin_role: { code: "admin.custom_abc", name: "AU Admin" }, status: "active", apps_managed: [] },
    ]);
    const panel = await openRole("admin.custom_abc", "AU Admin");
    fireEvent.click(within(panel).getByRole("tab", { name: "Users" }));

    const people = await within(panel).findByRole("list", { name: "People with AU Admin" });
    expect(within(people).getByText("Meena Iyer")).toBeInTheDocument();
    expect(within(people).queryByText("Ravi Kumar")).toBeNull();
  });

  it("lists the organisation admins under Organization Admin", async () => {
    const panel = await openRole("admin.org_admin", "Organization Admin");

    fireEvent.click(within(panel).getByRole("tab", { name: "Users" }));

    const people = await within(panel).findByRole("list", { name: "People with Organization Admin" });
    expect(within(people).getByText("Ravi Kumar")).toBeInTheDocument();
    expect(within(people).queryByText("Asha Rao")).toBeNull();
  });

  it("states the owner's rule instead of a list", async () => {
    const panel = await openRole("owner", "Organization Owner");

    expect(within(panel).getByText(/holds every permission by rule/)).toBeInTheDocument();
  });

  it("says so for a role that is not there", async () => {
    renderRoute({ path: `${ROLES}/admin.custom_gone`, children: withAdmin });

    expect(await screen.findByText(/That role is not in/)).toBeInTheDocument();
  });
});

/** Somebody who may also change and delete roles (Organisation admin holds both). */
function mayChangeRoles() {
  mockFetchMe.mockResolvedValue(
    me({
      memberships: [
        membership({
          role: "admin",
          apps: [
            appAccess("dms"),
            appAccess("admin", {
              modules: ADMIN_PANEL_TREE,
              permissions: [
                "admin.role.view",
                "admin.role.create",
                "admin.role.update",
                "admin.role.delete",
                "admin.admin.view",
              ],
            }),
          ],
        }),
      ],
    }),
  );
}

function item(menu: HTMLElement, name: string) {
  return within(menu).getByRole("menuitem", { name });
}

describe("Edit Role and Delete Role", () => {
  beforeEach(mayChangeRoles);

  it("are live with the rights; Assign Users stays greyed", async () => {
    const panel = await openRole("admin.custom_abc", "AU Admin");

    const menu = await openMenu(
      within(panel).getByRole("button", { name: "More actions for AU Admin" }),
    );

    expect(item(menu, "Edit Role")).not.toHaveAttribute("aria-disabled");
    expect(item(menu, "Delete Role")).not.toHaveAttribute("aria-disabled");
    expect(item(menu, "Assign Users")).toHaveAttribute("aria-disabled", "true");
  });

  it("Edit Role opens New Role's page filled in, without Copy permissions from", async () => {
    const panel = await openRole("admin.custom_abc", "AU Admin");
    const menu = await openMenu(
      within(panel).getByRole("button", { name: "More actions for AU Admin" }),
    );

    fireEvent.click(item(menu, "Edit Role"));

    expect(await screen.findByRole("heading", { name: "Edit Role" })).toBeInTheDocument();
    expect(screen.getByLabelText(/Role name/)).toHaveValue("AU Admin");
    expect(screen.queryByLabelText("Copy permissions from")).toBeNull();
    expect(await screen.findByLabelText("View Users")).toBeChecked();
    expect(screen.getByLabelText("Create Users")).not.toBeChecked();
  });

  it("saves the edit and goes back to the role's panel", async () => {
    mockUpdate.mockResolvedValue({ ...CUSTOM, name: "AU Lead" });
    renderRoute({ path: `${ROLES}/admin.custom_abc/edit`, children: withAdmin });

    const name = await screen.findByLabelText(/Role name/);
    fireEvent.change(name, { target: { value: "AU Lead" } });
    fireEvent.click(await screen.findByLabelText("Create Users"));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(mockUpdate).toHaveBeenCalledTimes(1));
    const [, code, body] = mockUpdate.mock.calls[0] ?? [];
    expect(code).toBe("admin.custom_abc");
    expect(body?.name).toBe("AU Lead");
    expect(new Set(body?.permissions)).toEqual(
      new Set(["admin.user.view", "admin.user.assign_app", "admin.user.create"]),
    );
    expect(await screen.findByRole("complementary", { name: "AU Admin" })).toBeInTheDocument();
  });

  it("will not edit a built-in role, even by its address", async () => {
    renderRoute({ path: `${ROLES}/admin.org_admin/edit`, children: withAdmin });

    expect(await screen.findByText("Built-in roles cannot be changed.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
  });

  it("Delete Role asks first, then deletes and closes the panel", async () => {
    mockDelete.mockResolvedValue(undefined);
    const { router } = renderRoute({ path: `${ROLES}/admin.custom_abc`, children: withAdmin });
    const panel = await screen.findByRole("complementary", { name: "AU Admin" });
    const menu = await openMenu(
      within(panel).getByRole("button", { name: "More actions for AU Admin" }),
    );

    fireEvent.click(item(menu, "Delete Role"));
    const dialog = await screen.findByRole("dialog", { name: "Delete AU Admin" });
    expect(dialog).toHaveTextContent("Are you sure you want to delete this role?");
    mockPanelRoles.mockResolvedValue([OWNER, ORG_ADMIN]);
    fireEvent.click(within(dialog).getByRole("button", { name: "Yes, Delete" }));

    await waitFor(() => expect(mockDelete).toHaveBeenCalledTimes(1));
    expect(mockDelete.mock.calls[0]?.[1]).toBe("admin.custom_abc");
    // Off the deleted role's address -- not left on "That role is not in …".
    await waitFor(() => expect(router.state.location.pathname).toBe(ROLES));
    await waitFor(() => expect(screen.queryByText(/That role is not in/)).toBeNull());
    expect(screen.queryByRole("complementary", { name: "AU Admin" })).toBeNull();
  });

  it("shows why a held role cannot be deleted, and keeps the dialog open", async () => {
    mockDelete.mockRejectedValue(
      new ApiError({
        type: "about:blank",
        title: "Conflict",
        status: 409,
        detail: "AU Admin is held by 2 people (1 pending). Take the role away from them first.",
        code: "role_in_use",
        trace_id: "t-1",
      }),
    );
    renderRoute({ path: ROLES, children: withAdmin });
    const row = await screen.findByRole("row", { name: /AU Admin/ });
    const menu = await openMenu(within(row).getByRole("button", { name: "More actions for AU Admin" }));

    fireEvent.click(item(menu, "Delete Role"));
    const dialog = await screen.findByRole("dialog", { name: "Delete AU Admin" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Yes, Delete" }));

    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "AU Admin is held by 2 people (1 pending).",
    );
    expect(screen.getByRole("dialog", { name: "Delete AU Admin" })).toBeInTheDocument();
  });
});

it("greys Move without the right to edit roles, wherever the role stands", async () => {
  mockPanelRoles.mockResolvedValue([
    OWNER,
    ORG_ADMIN,
    { ...CUSTOM, can_move_up: true, can_move_down: true },
  ]);
  const panel = await openRole("admin.custom_abc", "AU Admin");

  const menu = await openMenu(
    within(panel).getByRole("button", { name: "More actions for AU Admin" }),
  );

  expect(item(menu, "Move up")).toHaveAttribute("aria-disabled", "true");
  expect(item(menu, "Move down")).toHaveAttribute("aria-disabled", "true");
});

describe("the order (the owner, 2026-12-23)", () => {
  beforeEach(mayChangeRoles);

  const HELPDESK: rolesApi.PanelRole = {
    ...CUSTOM,
    code: "admin.custom_help",
    name: "Helpdesk",
    order: 3,
    can_move_up: true,
  };

  async function menuOf(name: string) {
    const row = await screen.findByRole("row", { name: new RegExp(name) });
    return openMenu(within(row).getByRole("button", { name: `More actions for ${name}` }));
  }

  it("Move up sends the role up, and the list is read again", async () => {
    mockPanelRoles.mockResolvedValue([OWNER, ORG_ADMIN, CUSTOM, HELPDESK]);
    vi.mocked(movePanelRole).mockResolvedValue([]);
    renderRoute({ path: ROLES, children: withAdmin });
    const menu = await menuOf("Helpdesk");
    // Last in the list: nowhere lower to go.
    expect(item(menu, "Move down")).toHaveAttribute("aria-disabled", "true");

    mockPanelRoles.mockResolvedValue([OWNER, ORG_ADMIN, HELPDESK, CUSTOM]);
    fireEvent.click(item(menu, "Move up"));

    await waitFor(() =>
      expect(movePanelRole).toHaveBeenCalledWith("acme-motors", "admin.custom_help", "up"),
    );
    await waitFor(() =>
      expect(
        screen.getAllByRole("rowheader").map((cell) => within(cell).getByRole("link").textContent),
      ).toEqual(["Organization Owner", "Organization Admin", "Helpdesk", "AU Admin"]),
    );
  });

  it("says why when a role could not be moved", async () => {
    mockPanelRoles.mockResolvedValue([OWNER, ORG_ADMIN, CUSTOM, HELPDESK]);
    vi.mocked(movePanelRole).mockRejectedValue(
      new ApiError({
        type: "about:blank",
        title: "Forbidden",
        status: 403,
        detail: "A role cannot move above your own.",
        code: "role_not_below_yours",
        trace_id: "t-1",
      }),
    );
    renderRoute({ path: ROLES, children: withAdmin });

    fireEvent.click(item(await menuOf("Helpdesk"), "Move up"));

    expect(await screen.findByRole("alert")).toHaveTextContent("A role cannot move above your own.");
  });

  it("greys everything on a role not below yours, saying why", async () => {
    mockPanelRoles.mockResolvedValue([
      OWNER,
      ORG_ADMIN,
      { ...CUSTOM, below_yours: false, editable: false, grantable: false },
    ]);
    const panel = await openRole("admin.custom_abc", "AU Admin");

    const menu = await openMenu(
      within(panel).getByRole("button", { name: "More actions for AU Admin" }),
    );

    for (const entry of within(menu).getAllByRole("menuitem")) {
      expect(entry).toHaveAttribute("aria-disabled", "true");
    }
    expect(menu).toHaveTextContent("You can give and change only roles below your own.");
  });

  it("will not edit a role not below yours, even by its address", async () => {
    mockPanelRoles.mockResolvedValue([OWNER, ORG_ADMIN, { ...CUSTOM, editable: false }]);
    renderRoute({ path: `${ROLES}/admin.custom_abc/edit`, children: withAdmin });

    expect(
      await screen.findByText("You can change only a role below your own."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
  });
});
