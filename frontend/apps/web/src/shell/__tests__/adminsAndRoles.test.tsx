/**
 * Admin panel -> User Management -> Admins and Roles (C78): tabs Admins, App
 * Admins and Roles, each its own address; the Admins tab filtered by Admin
 * panel role with Admins / Roles / Apps managed; the topbar's box searching
 * whichever tab is open.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { ApiError } from "@xpredict/api-client";

import AdminRoutes from "../admin/routes";
import type { Admin } from "../admin/api/admins";
import { changeAdminRole, fetchAdmins, unassignAdmin } from "../admin/api/admins";
import { fetchApplications } from "../admin/api/applications";
import type * as usersApi from "../admin/api/users";
import { fetchUsers } from "../admin/api/users";
import type { PanelRole } from "../admin/api/roles";
import { fetchPanelRoles } from "../admin/api/roles";
import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import { renderRoute } from "./harness";
import { ROLE_ORDER, appAccess, me, membership, ownerMembership, panelRoleFor } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

// The Admins tab's own endpoint (C79). The Users list is mocked only so a
// test can say it was never asked for.
vi.mock("../admin/api/admins", () => ({
  fetchAdmins: vi.fn(),
  changeAdminRole: vi.fn(),
  unassignAdmin: vi.fn(),
}));

vi.mock("../admin/api/users", async (importOriginal) => ({
  ...(await importOriginal<typeof usersApi>()),
  fetchUsers: vi.fn(),
}));

vi.mock("../admin/api/applications", () => ({
  fetchApplications: vi.fn().mockResolvedValue([
    { code: "dms", name: "DMS", active: true, members: 3, owner: null },
    { code: "crm", name: "CRM", active: true, members: 1, owner: null },
    { code: "ecommerce", name: "E-commerce", active: false, members: 0, owner: null },
  ]),
  fetchApplicationMembers: vi.fn().mockResolvedValue([]),
}));

vi.mock("../admin/api/roles", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../admin/api/roles")>()),
  fetchPanelRoles: vi.fn(),
}));

const mockFetchMe = vi.mocked(fetchMe);
const mockFetchAdmins = vi.mocked(fetchAdmins);
const mockFetchUsers = vi.mocked(fetchUsers);
const mockFetchApplications = vi.mocked(fetchApplications);
const mockFetchPanelRoles = vi.mocked(fetchPanelRoles);
const mockChangeRole = vi.mocked(changeAdminRole);
const mockUnassign = vi.mocked(unassignAdmin);

const withAdmin = [{ path: "admin/*", element: <AdminRoutes /> }];
const BASE = "/acme-motors/admin/admins-and-roles";

/** The apps an admin manages, as `GET /admin/admins/` sends them. */
const MANAGED = [
  { code: "dms", name: "DMS" },
  { code: "crm", name: "CRM" },
];

function admin(overrides: Partial<Admin> & { id: string }): Admin {
  return {
    first_name: "First",
    last_name: "Last",
    email: `${overrides.id}@acme.test`,
    role: "admin",
    admin_role: panelRoleFor(overrides.role ?? "admin"),
    status: "active",
    apps_managed: MANAGED,
    ...overrides,
  };
}

/** What the server sends: the owner and the organisation admins, never a member. */
const ADMINS = [
  admin({ id: "asha", first_name: "Asha", last_name: "Rao", role: "owner" }),
  admin({ id: "ravi", first_name: "Ravi", last_name: "Kumar", role: "admin" }),
];

/** Somebody holding one of the organisation's own Admin panel roles (C89). */
const MEENA = admin({
  id: "meena",
  first_name: "Meena",
  last_name: "Iyer",
  role: "custom",
  admin_role: { code: "admin.custom_app", name: "Application Admin" },
  apps_managed: [],
});

const ROLES: PanelRole[] = [
  {
    code: "owner",
    name: "Organization Owner",
    summary: "Every permission, by rule.",
    built_in: true,
    users: 1,
    modified_by: null,
    ...ROLE_ORDER,
    grantable: false,
    organisation_only: false,
  },
  {
    code: "admin.org_admin",
    name: "Organization Admin",
    summary: "Runs the organisation.",
    built_in: true,
    users: 1,
    modified_by: null,
    ...ROLE_ORDER,
    grantable: true,
    organisation_only: false,
  },
];

function names() {
  return screen
    .queryAllByRole("rowheader")
    .map((cell) => within(cell).getByRole("link").textContent);
}

function topbarSearch() {
  return screen.getByRole("searchbox", { name: "Search" });
}

beforeEach(() => {
  vi.clearAllMocks();
  mockFetchMe.mockResolvedValue(me({ memberships: [ownerMembership()] }));
  mockFetchAdmins.mockResolvedValue(ADMINS);
  mockFetchPanelRoles.mockResolvedValue(ROLES);
});

describe("the tabs", () => {
  it("are Admins, App Admins and Roles, opening on Admins", async () => {
    renderRoute({ path: BASE, children: withAdmin });
    await screen.findByRole("table");

    const tabs = screen.getAllByRole("tab");
    expect(tabs.map((tab) => tab.textContent)).toEqual(["Admins", "App Admins", "Roles"]);
    expect(tabs[0]).toHaveAttribute("aria-selected", "true");
    expect(tabs[2]).toHaveAttribute("href", `${BASE}/roles`);
  });

  it("grey out App Admins: no link, and pressing it goes nowhere", async () => {
    const { router } = renderRoute({ path: BASE, children: withAdmin });
    await screen.findByRole("table");

    const appAdmins = screen.getByRole("tab", { name: "App Admins" });
    expect(appAdmins).toHaveAttribute("aria-disabled", "true");
    expect(appAdmins).not.toHaveAttribute("href");

    fireEvent.click(appAdmins);
    expect(router.state.location.pathname).toBe(BASE);
  });

  it("open on the tab their address names, as after a refresh", async () => {
    renderRoute({ path: `${BASE}/roles`, children: withAdmin });

    expect(await screen.findByRole("columnheader", { name: "Role Name" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Roles" })).toHaveAttribute("aria-selected", "true");
  });

  it("send the old Roles address to the Roles tab", async () => {
    const { router } = renderRoute({ path: "/acme-motors/admin/roles", children: withAdmin });

    await screen.findByRole("columnheader", { name: "Role Name" });
    expect(router.state.location.pathname).toBe(`${BASE}/roles`);
  });

  it("send App Admins' old address to Admins", async () => {
    const { router } = renderRoute({ path: `${BASE}/app-admins`, children: withAdmin });

    await screen.findByRole("table");
    expect(router.state.location.pathname).toBe(BASE);
    expect(screen.getByRole("tab", { name: "Admins" })).toHaveAttribute("aria-selected", "true");
  });
});

describe("the Admins tab", () => {
  it("reads its own endpoint, never the Users list", async () => {
    renderRoute({ path: BASE, children: withAdmin });
    await screen.findByRole("table");

    expect(mockFetchAdmins).toHaveBeenCalledWith("acme-motors");
    expect(mockFetchUsers).not.toHaveBeenCalled();
  });

  it("lists the owner and the organisation admins, never a member", async () => {
    renderRoute({ path: BASE, children: withAdmin });
    await screen.findByRole("table");

    expect(names()).toEqual(["Asha Rao", "Ravi Kumar"]);
    expect(screen.getAllByRole("columnheader").map((th) => th.textContent)).toEqual([
      "Admins",
      "Roles",
      "Apps managed",
      "Actions",
    ]);
    const owner = screen.getByRole("row", { name: /Asha Rao/ });
    expect(within(owner).getByText("Organization Owner")).toBeInTheDocument();
    expect(within(owner).getByText("All")).toBeInTheDocument();
    const admin = screen.getByRole("row", { name: /Ravi Kumar/ });
    expect(within(admin).getByText("Organization Admin")).toBeInTheDocument();
  });

  it("filters by Admin panel role", async () => {
    renderRoute({ path: BASE, children: withAdmin });
    await screen.findByRole("table");
    const filter = screen.getByRole("combobox", { name: "Show" });

    expect(within(filter).getAllByRole("option").map((o) => o.textContent)).toEqual([
      "All admins",
      "Organization Owner",
      "Organization Admin",
      "Custom roles",
    ]);

    fireEvent.change(filter, { target: { value: "owner" } });
    expect(names()).toEqual(["Asha Rao"]);

    fireEvent.change(filter, { target: { value: "admin" } });
    expect(names()).toEqual(["Ravi Kumar"]);
  });

  it("names a custom role's holder by that role, managing no app (C89)", async () => {
    mockFetchAdmins.mockResolvedValue([...ADMINS, MEENA]);
    renderRoute({ path: BASE, children: withAdmin });
    await screen.findByRole("table");

    const row = screen.getByRole("row", { name: /Meena Iyer/ });
    expect(within(row).getByText("Application Admin")).toBeInTheDocument();
    expect(within(row).queryByText("Organization Admin")).toBeNull();
    expect(within(row).getByLabelText("No apps")).toBeInTheDocument();

    fireEvent.change(screen.getByRole("combobox", { name: "Show" }), {
      target: { value: "custom" },
    });
    expect(names()).toEqual(["Meena Iyer"]);
    fireEvent.change(screen.getByRole("combobox", { name: "Show" }), {
      target: { value: "admin" },
    });
    expect(names()).toEqual(["Ravi Kumar"]);
  });

  it("has an Assign Admin button on the filter's row, greyed out", async () => {
    renderRoute({ path: BASE, children: withAdmin });
    await screen.findByRole("table");

    const assign = screen.getByRole("button", { name: "Assign Admin" });
    expect(assign).toHaveAttribute("aria-disabled", "true");
    expect(assign.parentElement).toContainElement(screen.getByRole("combobox", { name: "Show" }));
  });

  it("links each admin to their own panel", async () => {
    renderRoute({ path: BASE, children: withAdmin });
    await screen.findByRole("table");

    expect(screen.getByRole("link", { name: "Ravi Kumar" })).toHaveAttribute(
      "href",
      `${BASE}/admin/ravi`,
    );
  });
});

describe("the topbar search follows the tab", () => {
  it("searches admins by name or email on Admins", async () => {
    renderRoute({ path: BASE, children: withAdmin });
    await screen.findByRole("table");

    expect(topbarSearch()).toHaveAttribute("placeholder", "Search admins");
    fireEvent.change(topbarSearch(), { target: { value: "ravi@" } });
    expect(names()).toEqual(["Ravi Kumar"]);

    fireEvent.change(topbarSearch(), { target: { value: "nishanth" } });
    expect(screen.getByText("No admins match “nishanth”.")).toBeInTheDocument();
  });

  it("searches roles on Roles", async () => {
    renderRoute({ path: `${BASE}/roles`, children: withAdmin });
    await screen.findByRole("columnheader", { name: "Role Name" });

    expect(topbarSearch()).toHaveAttribute("placeholder", "Search roles");
    fireEvent.change(topbarSearch(), { target: { value: "owner" } });

    expect(screen.getByText("Organization Owner")).toBeInTheDocument();
    expect(screen.queryByText("Organization Admin")).not.toBeInTheDocument();
  });

  it("shows a built-in role in the screens' words, and the organisation's own as it was written", async () => {
    mockFetchPanelRoles.mockResolvedValue([
      { ...ROLES[1]!, summary: "Runs the organisation: its people and territories." },
      { ...ROLES[1]!, code: "admin.c1", name: "Territory Admin", built_in: false, summary: "Our territories" },
    ]);
    renderRoute({ path: `${BASE}/roles`, children: withAdmin });

    expect(await screen.findByText("Runs the organisation: its people and businesses.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Territory Admin" })).toBeInTheDocument();
    expect(screen.getByText("Our territories")).toBeInTheDocument();
  });

  it("empties when the tab changes", async () => {
    const { router } = renderRoute({ path: BASE, children: withAdmin });
    await screen.findByRole("table");
    fireEvent.change(topbarSearch(), { target: { value: "ravi" } });

    await act(() => router.navigate(`${BASE}/roles`));
    await screen.findByRole("columnheader", { name: "Role Name" });

    expect(topbarSearch()).toHaveValue("");
  });
});


describe("the ⋮ on an admin", () => {
  it("offers Manage Roles and Unassign, greyed without the rights to them", async () => {
    renderRoute({ path: BASE, children: withAdmin });
    await screen.findByRole("table");

    fireEvent.keyDown(screen.getByRole("button", { name: "More actions for Ravi Kumar" }), {
      key: "Enter",
    });
    const menu = await screen.findByRole("menu");

    const items = within(menu).getAllByRole("menuitem");
    expect(items.map((item) => item.textContent)).toEqual(["Manage Roles", "Unassign"]);
    for (const item of items) {
      expect(item).toHaveAttribute("aria-disabled", "true");
    }
  });

  it("is not on the owner's row", async () => {
    renderRoute({ path: BASE, children: withAdmin });
    await screen.findByRole("table");

    expect(
      screen.queryByRole("button", { name: "More actions for Asha Rao" }),
    ).not.toBeInTheDocument();
  });

  it("does not open the admin's panel", async () => {
    const { router } = renderRoute({ path: BASE, children: withAdmin });
    await screen.findByRole("table");

    fireEvent.click(screen.getByRole("button", { name: "More actions for Ravi Kumar" }));

    expect(router.state.location.pathname).toBe(BASE);
  });
});

describe("an admin opened beside the list", () => {
  it("opens when the row is clicked, at its own address", async () => {
    const { router } = renderRoute({ path: BASE, children: withAdmin });
    await screen.findByRole("table");

    fireEvent.click(screen.getByRole("row", { name: /Ravi Kumar/ }));

    const panel = await screen.findByRole("complementary", { name: "Ravi Kumar" });
    expect(router.state.location.pathname).toBe(`${BASE}/admin/ravi`);
    expect(within(panel).getByRole("heading", { name: "Ravi Kumar" })).toBeInTheDocument();
    expect(within(panel).getByText("ravi@acme.test")).toBeInTheDocument();
    expect(
      within(panel).getByRole("button", { name: "More actions for Ravi Kumar" }),
    ).toBeInTheDocument();
  });

  it("has Applications working and Groups greyed out", async () => {
    renderRoute({ path: `${BASE}/admin/ravi`, children: withAdmin });
    const panel = await screen.findByRole("complementary", { name: "Ravi Kumar" });

    const tabs = within(panel).getAllByRole("tab");
    expect(tabs.map((tab) => tab.textContent)).toEqual(["Applications", "Groups"]);
    expect(tabs[0]).toHaveAttribute("aria-selected", "true");
    expect(tabs[1]).toHaveAttribute("aria-disabled", "true");
  });

  it("lists every active app as managed", async () => {
    renderRoute({ path: `${BASE}/admin/ravi`, children: withAdmin });
    const panel = await screen.findByRole("complementary", { name: "Ravi Kumar" });

    const apps = await within(panel).findByRole("list", { name: "Apps Ravi Kumar manages" });
    const names = within(apps)
      .getAllByRole("listitem")
      .map((item) => item.querySelector("span + div span")?.textContent);
    expect(names).toEqual(["DMS", "CRM"]);
    expect(within(panel).getByText(/As an organization admin, manages every app/)).toBeInTheDocument();
  });

  it("takes the apps from the row, never from the Applications endpoint", async () => {
    // That endpoint needs `admin.application.view`, which the Admins tab does not (C79).
    renderRoute({ path: `${BASE}/admin/ravi`, children: withAdmin });
    const panel = await screen.findByRole("complementary", { name: "Ravi Kumar" });
    await within(panel).findByRole("list", { name: "Apps Ravi Kumar manages" });

    expect(mockFetchApplications).not.toHaveBeenCalled();
  });

  it("never says a custom role's holder manages every app (C89)", async () => {
    mockFetchAdmins.mockResolvedValue([...ADMINS, MEENA]);
    renderRoute({ path: `${BASE}/admin/meena`, children: withAdmin });
    const panel = await screen.findByRole("complementary", { name: "Meena Iyer" });

    expect(within(panel).getByText(/Holds the Application Admin role: manages no app/)).toBeInTheDocument();
    expect(within(panel).queryByText(/manages every app/)).toBeNull();
    expect(within(panel).queryByRole("list", { name: /manages/ })).toBeNull();
  });

  it("says the owner manages everything, and has no ⋮", async () => {
    renderRoute({ path: `${BASE}/admin/asha`, children: withAdmin });
    const panel = await screen.findByRole("complementary", { name: "Asha Rao" });

    expect(within(panel).getByText(/As the owner, manages every app/)).toBeInTheDocument();
    expect(within(panel).queryByRole("button", { name: /More actions/ })).not.toBeInTheDocument();
  });

  it("stays open while the list is searched", async () => {
    renderRoute({ path: `${BASE}/admin/ravi`, children: withAdmin });
    await screen.findByRole("complementary", { name: "Ravi Kumar" });

    fireEvent.change(topbarSearch(), { target: { value: "asha" } });

    expect(names()).toEqual(["Asha Rao"]);
    expect(screen.getByRole("complementary", { name: "Ravi Kumar" })).toBeInTheDocument();
    expect(topbarSearch()).toHaveAttribute("placeholder", "Search admins");
  });

  it("closes back to the list", async () => {
    const { router } = renderRoute({ path: `${BASE}/admin/ravi`, children: withAdmin });
    await screen.findByRole("complementary", { name: "Ravi Kumar" });

    fireEvent.click(screen.getByRole("button", { name: "Close details" }));

    expect(router.state.location.pathname).toBe(BASE);
  });

  it("says so for somebody who is not an admin", async () => {
    renderRoute({ path: `${BASE}/admin/nish`, children: withAdmin });

    expect(await screen.findByText(/That person is not an admin here/)).toBeInTheDocument();
    expect(screen.queryByRole("complementary")).not.toBeInTheDocument();
  });
});

describe("each tab follows its own section (C79)", () => {
  function holdingTabs(tabs: string[], permissions: string[]) {
    return me({
      memberships: [
        membership({
          role: "member",
          apps: [
            appAccess("admin", {
              modules: [
                { code: "user_management", sub_modules: [{ code: "admins_and_roles", tabs }] },
              ],
              permissions,
            }),
          ],
        }),
      ],
    });
  }

  function tabNames() {
    return screen.getAllByRole("tab").map((tab) => tab.textContent);
  }

  it("shows only Roles to somebody holding only its view, and sends them there", async () => {
    mockFetchMe.mockResolvedValue(holdingTabs(["role"], ["admin.role.view"]));

    const { router } = renderRoute({ path: BASE, children: withAdmin });

    await screen.findByRole("columnheader", { name: "Role Name" });
    expect(router.state.location.pathname).toBe(`${BASE}/roles`);
    expect(tabNames()).toEqual(["Roles"]);
  });

  it("keeps somebody without Roles' view off the Roles tab", async () => {
    // `admin.admin.view` ALONE: no `admin.user.view`, and the Admins tab still loads.
    mockFetchMe.mockResolvedValue(holdingTabs(["admin"], ["admin.admin.view"]));

    const { router } = renderRoute({ path: `${BASE}/roles`, children: withAdmin });

    await screen.findByRole("columnheader", { name: "Admins" });
    expect(router.state.location.pathname).toBe(BASE);
    expect(tabNames()).toEqual(["Admins"]);
    expect(mockFetchPanelRoles).not.toHaveBeenCalled();
  });

  it("says so, without bouncing, when only a greyed-out tab is theirs", async () => {
    mockFetchMe.mockResolvedValue(holdingTabs(["app_admin"], ["admin.app_admin.view"]));

    const { router } = renderRoute({ path: BASE, children: withAdmin });

    expect(await screen.findByText("Nothing here is ready for you yet.")).toBeInTheDocument();
    expect(router.state.location.pathname).toBe(BASE);
    expect(screen.getByRole("tab", { name: "App Admins" })).toHaveAttribute("aria-disabled", "true");
  });
});

/* ---- Manage Roles and Unassign (the owner, 2026-11-23) ------------------- */

/** Somebody who may manage admins: the tab, both acts, and the roles to judge them by. */
function mayManageAdmins(email = "anita.f@acmemotors.in") {
  mockFetchMe.mockResolvedValue(
    me({
      email,
      memberships: [
        membership({
          role: "admin",
          apps: [
            appAccess("admin", {
              modules: [
                {
                  code: "user_management",
                  sub_modules: [{ code: "admins_and_roles", tabs: ["admin", "role"] }],
                },
              ],
              permissions: [
                "admin.admin.view",
                "admin.admin.assign_admin",
                "admin.admin.unassign_admin",
                "admin.role.view",
              ],
            }),
          ],
        }),
      ],
    }),
  );
}

const APP_ADMIN_ROLE: PanelRole = {
  code: "admin.custom_app",
  name: "Application Admin",
  summary: "",
  built_in: false,
  users: 0,
  modified_by: "Asha Rao",
  ...ROLE_ORDER,
  grantable: true,
  organisation_only: false,
};

async function adminMenu(name: string) {
  await screen.findByRole("table");
  fireEvent.keyDown(screen.getByRole("button", { name: `More actions for ${name}` }), {
    key: "Enter",
  });
  return screen.findByRole("menu");
}

async function liveItem(menu: HTMLElement, name: string) {
  await waitFor(() =>
    expect(within(menu).getByRole("menuitem", { name })).not.toHaveAttribute("aria-disabled"),
  );
  return within(menu).getByRole("menuitem", { name });
}

describe("Manage Roles and Unassign", () => {
  beforeEach(() => {
    mayManageAdmins();
    mockFetchPanelRoles.mockResolvedValue([...ROLES, APP_ADMIN_ROLE]);
  });

  it("are live for somebody who may manage admins", async () => {
    renderRoute({ path: BASE, children: withAdmin });

    const menu = await adminMenu("Ravi Kumar");

    await liveItem(menu, "Manage Roles");
    await liveItem(menu, "Unassign");
  });

  it("are greyed on your own row", async () => {
    mayManageAdmins("ravi@acme.test");
    renderRoute({ path: BASE, children: withAdmin });

    const menu = await adminMenu("Ravi Kumar");

    for (const name of ["Manage Roles", "Unassign"]) {
      expect(within(menu).getByRole("menuitem", { name })).toHaveAttribute("aria-disabled", "true");
    }
    expect(menu).toHaveTextContent("You cannot change your own admin role.");
  });

  it("are greyed on somebody whose role is more than you hold", async () => {
    mockFetchPanelRoles.mockResolvedValue([
      ROLES[0]!,
      { ...ROLES[1]!, grantable: false, organisation_only: false },
      APP_ADMIN_ROLE,
    ]);
    renderRoute({ path: BASE, children: withAdmin });

    const menu = await adminMenu("Ravi Kumar");

    expect(await within(menu).findByText("Their role is more than you hold.")).toBeInTheDocument();
    expect(within(menu).getByRole("menuitem", { name: "Unassign" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
  });

  it("are greyed on somebody whose role is not below yours", async () => {
    mockFetchPanelRoles.mockResolvedValue([
      ROLES[0]!,
      { ...ROLES[1]!, grantable: false, below_yours: false },
      APP_ADMIN_ROLE,
    ]);
    renderRoute({ path: BASE, children: withAdmin });

    const menu = await adminMenu("Ravi Kumar");

    expect(await within(menu).findByText("Their role is not below your role.")).toBeInTheDocument();
    expect(within(menu).getByRole("menuitem", { name: "Manage Roles" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
  });

  it("Manage Roles starts on their current role and sends the new one", async () => {
    mockChangeRole.mockResolvedValue(ADMINS);
    const { router } = renderRoute({ path: BASE, children: withAdmin });
    const menu = await adminMenu("Ravi Kumar");

    fireEvent.click(await liveItem(menu, "Manage Roles"));
    const dialog = await screen.findByRole("dialog", { name: "Manage Roles" });
    const select = within(dialog).getByRole("combobox", { name: /Role/ });
    await within(select).findByRole("option", { name: "Application Admin" });
    expect(select).toHaveValue("admin.org_admin");
    expect(within(dialog).getByRole("button", { name: "Save" })).toBeDisabled();

    fireEvent.change(select, { target: { value: "admin.custom_app" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));

    await waitFor(() =>
      expect(mockChangeRole).toHaveBeenCalledWith("acme-motors", "ravi", "admin.custom_app"),
    );
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    // Clicks inside the dialog (a portal) never opened the row's panel (C87).
    expect(router.state.location.pathname).toBe(BASE);
  });

  it("Unassign asks first, then takes the role away", async () => {
    mockUnassign.mockResolvedValue([ADMINS[0]!]);
    renderRoute({ path: BASE, children: withAdmin });
    const menu = await adminMenu("Ravi Kumar");

    fireEvent.click(await liveItem(menu, "Unassign"));
    const dialog = await screen.findByRole("dialog", { name: "Unassign Ravi Kumar" });
    expect(dialog).toHaveTextContent(
      "Are you sure you want to unassign the admin role from Ravi Kumar?",
    );
    fireEvent.click(within(dialog).getByRole("button", { name: "Yes, Unassign" }));

    await waitFor(() => expect(mockUnassign).toHaveBeenCalledWith("acme-motors", "ravi"));
  });

  it("shows the server's refusal inside the dialog", async () => {
    mockUnassign.mockRejectedValue(
      new ApiError({
        type: "about:blank",
        title: "Forbidden",
        status: 403,
        detail: "Their role grants more than you hold, so you cannot change it.",
        code: "role_beyond_own_access",
        trace_id: "t-1",
      }),
    );
    renderRoute({ path: BASE, children: withAdmin });
    const menu = await adminMenu("Ravi Kumar");
    fireEvent.click(await liveItem(menu, "Unassign"));
    const dialog = await screen.findByRole("dialog", { name: "Unassign Ravi Kumar" });

    fireEvent.click(within(dialog).getByRole("button", { name: "Yes, Unassign" }));

    expect(await within(dialog).findByRole("alert")).toHaveTextContent("more than you hold");
  });

  it("never asks for the roles without the Roles tab's view", async () => {
    mockFetchMe.mockResolvedValue(
      me({
        memberships: [
          membership({
            role: "member",
            apps: [
              appAccess("admin", {
                modules: [
                  {
                    code: "user_management",
                    sub_modules: [{ code: "admins_and_roles", tabs: ["admin"] }],
                  },
                ],
                permissions: ["admin.admin.view", "admin.admin.unassign_admin"],
              }),
            ],
          }),
        ],
      }),
    );
    renderRoute({ path: BASE, children: withAdmin });

    const menu = await adminMenu("Ravi Kumar");

    expect(within(menu).getByRole("menuitem", { name: "Unassign" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    expect(menu).toHaveTextContent("Managing admins needs the Roles tab's view too.");
    expect(mockFetchPanelRoles).not.toHaveBeenCalled();
  });
});

// --- Territory admins (TB2, 2026-12-16) -----------------------------------------------

function orgUser(id: string, first: string, territory: { id: string; name: string }): usersApi.OrgUser {
  return {
    id,
    first_name: first,
    last_name: "S",
    email: `${id}@acme.test`,
    unit_name: null,
    unit_id: null,
    role: "member",
    admin_role: { code: "admin.custom_app", name: "Application Admin" },
    status: "active",
    apps: [],
    administers: "territory",
    territory,
    territory_apps: ["admin", "dms"],
    territory_is_root: false,
    why_not: null,
  };
}

const SOUTH = { id: "south", name: "South Region" };
const DEALER = { id: "d1", name: "Dealer-01" };
const PEER = admin({ id: "meena", first_name: "Meena", last_name: "S", role: "custom", admin_role: { code: "admin.custom_app", name: "Application Admin" }, apps_managed: [] });
const BELOW = admin({ id: "kumar", first_name: "Kumar", last_name: "S", role: "custom", admin_role: { code: "admin.custom_app", name: "Application Admin" }, apps_managed: [] });

describe("a territory admin's Admins tab (TB2)", () => {
  beforeEach(() => {
    mockFetchMe.mockResolvedValue(
      me({
        memberships: [
          membership({
            role: "member",
            territory_admin: true,
            territory: SOUTH,
            apps: [
              appAccess("admin", {
                modules: [
                  {
                    code: "user_management",
                    sub_modules: [{ code: "admins_and_roles", tabs: ["admin", "role"] }],
                  },
                ],
                permissions: [
                  "admin.admin.view",
                  "admin.admin.assign_admin",
                  "admin.admin.unassign_admin",
                  "admin.role.view",
                  "admin.user.view",
                ],
              }),
            ],
          }),
        ],
      }),
    );
    mockFetchAdmins.mockResolvedValue([PEER, BELOW]);
    mockFetchPanelRoles.mockResolvedValue([...ROLES, APP_ADMIN_ROLE]);
    mockFetchUsers.mockResolvedValue([orgUser("meena", "Meena", SOUTH), orgUser("kumar", "Kumar", DEALER)]);
  });

  it("greys another admin at their own territory, saying why", async () => {
    renderRoute({ path: BASE, children: withAdmin });
    const menu = await adminMenu("Meena S");

    await waitFor(() =>
      expect(menu).toHaveTextContent(
        "Only somebody above you can change another admin at your business.",
      ),
    );
    expect(within(menu).getByRole("menuitem", { name: "Unassign" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
  });

  it("leaves an admin below them theirs to change", async () => {
    renderRoute({ path: BASE, children: withAdmin });
    const menu = await adminMenu("Kumar S");

    await liveItem(menu, "Unassign");
  });
});

describe("Manage Roles below the organisation (TB2)", () => {
  it("greys a role that is only for the whole organisation", async () => {
    mayManageAdmins();
    mockFetchAdmins.mockResolvedValue([BELOW]);
    mockFetchPanelRoles.mockResolvedValue([
      ...ROLES.map((r) => (r.code === "admin.org_admin" ? { ...r, organisation_only: true } : r)),
      APP_ADMIN_ROLE,
    ]);
    mockFetchUsers.mockResolvedValue([orgUser("kumar", "Kumar", DEALER)]);
    renderRoute({ path: BASE, children: withAdmin });

    fireEvent.click(await liveItem(await adminMenu("Kumar S"), "Manage Roles"));
    const dialog = await screen.findByRole("dialog");

    await waitFor(() =>
      expect(
        within(dialog).getByRole("option", {
          name: "Organization Admin — only for the whole organisation",
        }),
      ).toBeDisabled(),
    );
  });
});
