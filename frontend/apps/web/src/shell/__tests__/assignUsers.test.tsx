/**
 * Applications -> an app -> ⋮ -> Assign users (the owner, 2026-11-20): pick
 * people who do not have the app yet, then one role for all of them, in one
 * request. From the row's ⋮ and from the side panel's -- one component.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { ApiError } from "@xpredict/api-client";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import AdminRoutes from "../admin/routes";
import {
  assignUsersToApp,
  fetchApplicationMembers,
  fetchApplications,
  type Application,
} from "../admin/api/applications";
import type * as usersApi from "../admin/api/users";
import { fetchUsers } from "../admin/api/users";
import { fetchRoles } from "../admin/api/roles";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { ADMIN_PANEL_TREE, appAccess, me, membership, ownerMembership, roleCatalogue, adminRoleFor } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

vi.mock("../admin/api/applications", () => ({
  fetchApplications: vi.fn(),
  fetchApplicationMembers: vi.fn(),
  assignUsersToApp: vi.fn(),
  // The positions a DMS assignment needs (position chart step 5, 2026-11-27).
  fetchApplicationPositions: vi.fn(() =>
    Promise.resolve([
    { id: "p-exec", name: "Sales Executive", reports_to: "Sales Manager" },
    { id: "p-mgr", name: "Sales Manager", reports_to: "Owner" },
  ]),
  ),
}));

vi.mock("../admin/api/users", async (importOriginal) => ({
  ...(await importOriginal<typeof usersApi>()),
  fetchUsers: vi.fn(),
}));

vi.mock("../admin/api/roles", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../admin/api/roles")>()),
  fetchRoles: vi.fn(),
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
const mockFetchApps = vi.mocked(fetchApplications);
const mockFetchMembers = vi.mocked(fetchApplicationMembers);
const mockAssign = vi.mocked(assignUsersToApp);
const mockFetchUsers = vi.mocked(fetchUsers);
const mockFetchRoles = vi.mocked(fetchRoles);

const withAdmin = [{ path: "admin/*", element: <AdminRoutes /> }];
const OWNER = { name: "Asha Rao", email: "asha@acme.test" };
const APPS: Application[] = [
  { code: "dms", name: "DMS", active: true, members: 2, owner: OWNER },
  { code: "crm", name: "CRM", active: true, members: 1, owner: OWNER },
];

function user(overrides: Partial<usersApi.OrgUser> & { id: string }): usersApi.OrgUser {
  return {
    first_name: "First",
    last_name: "Last",
    email: `${overrides.id}@acme.test`,
    unit_name: null,
    unit_id: null,
    role: "member",
    admin_role: adminRoleFor(overrides.role ?? "member"),
    status: "active",
    apps: [],
    administers: null,
    territory: null,
    territory_apps: [],
    territory_is_root: false,
    ...overrides,
  };
}

const DMS_HELD: usersApi.UserAppRole = {
  app: "dms",
  role_code: "dms.fleet_viewer",
  role_name: "Fleet viewer",
  status: "active",
};

const PEOPLE = [
  user({ id: "owner", first_name: "Asha", last_name: "Rao", role: "owner", apps: [DMS_HELD] }),
  user({ id: "ravi", first_name: "Ravi", last_name: "Kumar", apps: [DMS_HELD] }),
  user({ id: "meena", first_name: "Meena", last_name: "Iyer" }),
  user({ id: "kiran", first_name: "Kiran", last_name: "Bose", status: "invited" }),
  user({
    id: "deepa",
    first_name: "Deepa",
    last_name: "Nair",
    unit_id: "unit-1",
    unit_name: "Chennai — Guindy",
    territory: { id: "unit-1", name: "Chennai — Guindy" },
    territory_apps: ["dms"],
    apps: [{ ...DMS_HELD, role_code: "dms.manager", role_name: "Manager" }],
  }),
];

beforeEach(() => {
  vi.clearAllMocks();
  window.localStorage.clear();
  useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
  mockFetchMe.mockResolvedValue(me({ memberships: [ownerMembership()] }));
  mockFetchApps.mockResolvedValue(APPS);
  mockFetchMembers.mockResolvedValue([]);
  mockFetchUsers.mockResolvedValue(PEOPLE);
  mockFetchRoles.mockResolvedValue(roleCatalogue());
  mockAssign.mockResolvedValue(undefined);
});

/** Opens Assign users from the row's ⋮ on the Applications list. */
async function openFromRow(appName: string) {
  renderRoute({ path: "/acme-motors/admin/applications", children: withAdmin });
  await screen.findByRole("table");
  fireEvent.keyDown(screen.getByRole("button", { name: `More actions for ${appName}` }), {
    key: "Enter",
  });
  fireEvent.click(within(await screen.findByRole("menu")).getByRole("menuitem", { name: "Assign users" }));
  return screen.findByRole("dialog", { name: "Assign users" });
}

function offered(dialog: HTMLElement) {
  const list = within(dialog).getByRole("list", { name: /People who can be given/ });
  return within(list)
    .getAllByRole("checkbox")
    .map((box) => box.closest("label")?.textContent ?? "");
}

describe("choosing people", () => {
  it("offers everybody who does not have the app yet, never the owner", async () => {
    const dialog = await openFromRow("DMS");

    await waitFor(() => {
      expect(offered(dialog)).toHaveLength(2);
    });
    const names = offered(dialog).join(" | ");
    expect(names).toContain("Meena Iyer");
    expect(names).toContain("Kiran Bose");
    // Ravi and Deepa hold DMS already; the owner holds every app by rule.
    expect(names).not.toContain("Ravi Kumar");
    expect(names).not.toContain("Asha Rao");
  });

  it("tags somebody who has not joined yet", async () => {
    const dialog = await openFromRow("DMS");

    const kiran = (await within(dialog).findByText("Kiran Bose")).closest("label");
    expect(kiran).toHaveTextContent("Pending");
  });

  it("greys somebody whose territory does not run the app, saying so (2026-12-16)", async () => {
    const dialog = await openFromRow("CRM");

    const deepa = (await within(dialog).findByText("Deepa Nair")).closest("label");
    expect(deepa).toHaveTextContent("Works at Chennai — Guindy, which doesn't run CRM");
    expect(within(deepa as HTMLElement).getByRole("checkbox")).toBeDisabled();
    // Placed nowhere: offered, the app goes wherever they are placed.
    const meena = (await within(dialog).findByText("Meena Iyer")).closest("label");
    expect(within(meena as HTMLElement).getByRole("checkbox")).toBeEnabled();
  });

  it("offers somebody whose territory runs the app", async () => {
    mockFetchUsers.mockResolvedValue(
      PEOPLE.map((person) =>
        person.id === "deepa" ? { ...person, territory_apps: ["dms", "crm"] } : person,
      ),
    );
    const dialog = await openFromRow("CRM");

    const deepa = (await within(dialog).findByText("Deepa Nair")).closest("label");
    expect(deepa).not.toHaveTextContent("Works at");
    expect(within(deepa as HTMLElement).getByRole("checkbox")).toBeEnabled();
  });

  it("needs somebody chosen before Next", async () => {
    const dialog = await openFromRow("DMS");

    expect(within(dialog).getByRole("button", { name: "Next" })).toBeDisabled();
  });
});

const custom = (code: string, territory_id: string, shared: boolean) => ({
  code,
  name: code,
  app: "dms",
  level: "org" as const,
  summary: "",
  administers: false,
  territory_id,
  shared,
});
/** R2: the catalogue plus a shared, an organisation-only and a South Region role. */
const TERRITORY_ROLES = [
  ...roleCatalogue(),
  custom("dms.c_shared", "t-root", true),
  custom("dms.c_org", "t-root", false),
  custom("dms.c_south", "t-south", false),
];

describe("the one role (R2)", () => {
  const SURESH = user({
    id: "suresh",
    first_name: "Suresh",
    last_name: "Babu",
    territory: { id: "t-south", name: "South Region" },
    territory_apps: ["dms"],
  });

  async function roleChoices(names: RegExp[]) {
    mockFetchRoles.mockResolvedValue(TERRITORY_ROLES);
    mockFetchUsers.mockResolvedValue([...PEOPLE, SURESH]);
    const dialog = await openFromRow("DMS");
    for (const name of names) {
      fireEvent.click(await within(dialog).findByRole("checkbox", { name }));
    }
    fireEvent.click(within(dialog).getByRole("button", { name: /^Next/ }));
    const picker = await within(dialog).findByLabelText("Role in DMS");
    return within(picker).getAllByRole("option").map((o) => o.getAttribute("value"));
  }

  it("offers their territory's roles when they all work there", async () => {
    const values = await roleChoices([/Suresh Babu/]);
    expect(values).toEqual(expect.arrayContaining(["dms.c_shared", "dms.c_south"]));
    expect(values).not.toContain("dms.c_org");
  });

  it("offers only what fits every one of them, and says so", async () => {
    const values = await roleChoices([/Suresh Babu/, /Meena Iyer/]);
    expect(
      screen.getByText(/only roles that fit where every one of them works are offered/),
    ).toBeInTheDocument();
    expect(values).toContain("dms.c_shared");
    expect(values).not.toContain("dms.c_south");
    expect(values).not.toContain("dms.c_org");
  });
});

describe("assigning", () => {
  it("sends everybody chosen with the one role", async () => {
    const dialog = await openFromRow("DMS");

    fireEvent.click(await within(dialog).findByRole("checkbox", { name: /Meena Iyer/ }));
    fireEvent.click(within(dialog).getByRole("checkbox", { name: /Kiran Bose/ }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Next (2)" }));

    const picker = await within(dialog).findByLabelText("Role in DMS");
    fireEvent.change(picker, { target: { value: "dms.fleet_viewer" } });
    fireEvent.change(await within(dialog).findByLabelText("Position in DMS"), {
      target: { value: "p-exec" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Assign 2 users" }));

    await waitFor(() => {
      expect(mockAssign).toHaveBeenCalledWith(
        "acme-motors",
        "dms",
        ["meena", "kiran"],
        "dms.fleet_viewer",
        "p-exec",
      );
    });
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
  });

  it("asks a position for CRM too, from the one chart (2026-12-17)", async () => {
    const dialog = await openFromRow("CRM");

    fireEvent.click(await within(dialog).findByRole("checkbox", { name: /Meena Iyer/ }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Next (1)" }));
    fireEvent.change(await within(dialog).findByLabelText("Role in CRM"), {
      target: { value: "crm.member" },
    });
    fireEvent.change(await within(dialog).findByLabelText("Position in CRM"), {
      target: { value: "p-exec" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Assign 1 user" }));

    await waitFor(() => {
      expect(mockAssign).toHaveBeenCalledWith("acme-motors", "crm", ["meena"], "crm.member", "p-exec");
    });
  });

  it("will not send DMS without a position", async () => {
    const dialog = await openFromRow("DMS");

    fireEvent.click(await within(dialog).findByRole("checkbox", { name: /Meena Iyer/ }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Next (1)" }));
    fireEvent.change(await within(dialog).findByLabelText("Role in DMS"), {
      target: { value: "dms.fleet_viewer" },
    });
    await within(dialog).findByLabelText("Position in DMS");
    fireEvent.click(within(dialog).getByRole("button", { name: "Assign 1 user" }));

    expect(await within(dialog).findByText("Choose a position in DMS.")).toBeInTheDocument();
    expect(mockAssign).not.toHaveBeenCalled();
  });

  it("will not send without a role", async () => {
    const dialog = await openFromRow("DMS");

    fireEvent.click(await within(dialog).findByRole("checkbox", { name: /Meena Iyer/ }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Next (1)" }));
    await within(dialog).findByLabelText("Role in DMS");
    fireEvent.click(within(dialog).getByRole("button", { name: "Assign 1 user" }));

    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Choose a role in DMS.");
    expect(mockAssign).not.toHaveBeenCalled();
  });

  it("shows the server's refusal and keeps the dialog open", async () => {
    mockAssign.mockRejectedValue(
      new ApiError({
        type: "about:blank",
        title: "Conflict",
        status: 409,
        detail: "This person already has that app. Change their role from its tile instead.",
        code: "app_already_held",
        trace_id: "t-1",
      }),
    );
    const dialog = await openFromRow("DMS");

    fireEvent.click(await within(dialog).findByRole("checkbox", { name: /Meena Iyer/ }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Next (1)" }));
    fireEvent.change(await within(dialog).findByLabelText("Role in DMS"), {
      target: { value: "dms.fleet_viewer" },
    });
    fireEvent.change(await within(dialog).findByLabelText("Position in DMS"), {
      target: { value: "p-exec" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Assign 1 user" }));

    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "This person already has that app.",
    );
  });
});

describe("where it is offered", () => {
  /*
   * The menu and the dialog are portals, and React bubbles their clicks up to
   * the row -- which opens the app's panel underneath. The actions cell stops
   * them.
   */
  it("does not open the app's panel from the row", async () => {
    const dialog = await openFromRow("DMS");

    fireEvent.click(await within(dialog).findByRole("checkbox", { name: /Meena Iyer/ }));
    // Let a navigation, if one was triggered, finish.
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 50));
    });

    // The DOM, not roles: the open dialog hides the page behind it from
    // screen readers, so a role query would miss an opened row either way.
    expect(document.querySelector("tr[data-open]")).toBeNull();
  });

  it("is also in the side panel's ⋮", async () => {
    renderRoute({ path: "/acme-motors/admin/applications/dms", children: withAdmin });
    const panel = await screen.findByRole("complementary", { name: "DMS" });

    fireEvent.keyDown(within(panel).getByRole("button", { name: "More actions for DMS" }), {
      key: "Enter",
    });
    fireEvent.click(
      within(await screen.findByRole("menu")).getByRole("menuitem", { name: "Assign users" }),
    );

    expect(await screen.findByRole("dialog", { name: "Assign users" })).toBeInTheDocument();
  });

  it("is greyed without admin.user.assign_app", async () => {
    mockFetchMe.mockResolvedValue(
      me({
        memberships: [
          membership({
            role: "admin",
            apps: [
              appAccess("dms"),
              appAccess("admin", {
                modules: ADMIN_PANEL_TREE,
                permissions: ["admin.application.view", "admin.user.view"],
              }),
            ],
          }),
        ],
      }),
    );
    renderRoute({ path: "/acme-motors/admin/applications", children: withAdmin });
    await screen.findByRole("table");

    fireEvent.keyDown(screen.getByRole("button", { name: "More actions for DMS" }), {
      key: "Enter",
    });

    expect(
      within(await screen.findByRole("menu")).getByRole("menuitem", { name: "Assign users" }),
    ).toHaveAttribute("aria-disabled", "true");
  });
});
