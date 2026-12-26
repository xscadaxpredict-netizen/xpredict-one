/**
 * DMS settings -> Users & Roles -> Users (the owner, 2026-11-23): everybody who
 * holds DMS, in the Admin panel's list format, the owner first and always.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { ApiError } from "@xpredict/api-client";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import {
  fetchAppUsers,
  fetchAppInviteLink,
  fetchInviteRoles,
  fetchInviteTerritories,
  fetchPersonRoles,
  inviteAppUser,
  resendAppInvitation,
  removeAppUser,
  setAppUserStatus,
  updateAppUser,
  type AppUser,
} from "../../shared/app-settings/api";
import DmsSettingsRoutes from "../../products/dms/app-settings/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import type * as usersApi from "../admin/api/users";
import type * as territoriesApi from "../../../../../packages/api-client/src/territories/api";
import { appAccess, me, membership, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

vi.mock("../../shared/app-settings/api", () => ({
  fetchAppUsers: vi.fn(),
  fetchInviteRoles: vi.fn(),
  // A pending person's Resend, from DMS's own door (2026-12-16).
  resendAppInvitation: vi.fn().mockResolvedValue(undefined),
  // The link the dialog ends on, from DMS's own door (2026-12-16).
  fetchAppInviteLink: vi.fn().mockResolvedValue({
    link: "http://localhost:5173/invite/token-for-priya",
    expires_at: "2026-12-01T00:00:00Z",
  }),
  // Where Add User may place somebody (TC1): the owner may leave it for later.
  fetchInviteTerritories: vi.fn(() =>
    Promise.resolve({
      required: false,
      territories: [
        { id: "t-org", name: "Acme Motors", kind: "organisation", depth: 0 },
        { id: "t-south", name: "South Region", kind: "dealer", depth: 1 },
      ],
    }),
  ),
  inviteAppUser: vi.fn(),
  fetchPersonRoles: vi.fn(),
  updateAppUser: vi.fn(),
  setAppUserStatus: vi.fn(),
  removeAppUser: vi.fn(),
  // The positions Add User / Edit offer (position chart step 5, 2026-11-27).
  fetchPositionChoices: vi.fn(() =>
    Promise.resolve([
      { id: "p-exec", name: "Sales Executive", reports_to: "Sales Manager" },
      { id: "p-mgr", name: "Sales Manager", reports_to: "Owner" },
    ]),
  ),
}));

// Edit's "Can see records of" reads DMS's tree; the rules stay real. Guindy has
// two branches: Adyar runs DMS, Velachery runs nothing.
vi.mock("../../../../../packages/api-client/src/territories/api", async (importOriginal) => ({
  ...(await importOriginal<typeof territoriesApi>()),
  fetchTerritories: vi.fn().mockResolvedValue([
    {
      id: "root", kind: "organisation", name: "Acme Motors", parent_id: null, is_root: true,
      status: "active", code: null, gstin: "", pan: "", contact_person: "", email: "",
      phone: "", city: "", state: "", postal_code: "", people_count: 0, apps: [{ code: "dms", name: "DMS" }],
    },
    {
      id: "t-guindy", kind: "dealer", name: "Chennai — Guindy", parent_id: "root",
      is_root: false, status: "active", code: null, gstin: "", pan: "", contact_person: "",
      email: "", phone: "", city: "", state: "", postal_code: "", people_count: 1, apps: [{ code: "dms", name: "DMS" }],
    },
    {
      id: "t-adyar", kind: "branch", name: "Adyar", parent_id: "t-guindy", is_root: false,
      status: "active", code: null, gstin: "", pan: "", contact_person: "", email: "",
      phone: "", city: "", state: "", postal_code: "", people_count: 0, apps: [{ code: "dms", name: "DMS" }],
    },
    {
      id: "t-velachery", kind: "branch", name: "Velachery", parent_id: "t-guindy",
      is_root: false, status: "active", code: null, gstin: "", pan: "", contact_person: "",
      email: "", phone: "", city: "", state: "", postal_code: "", people_count: 0, apps: [],
    },
    {
      id: "t-delhi", kind: "dealer", name: "Delhi East", parent_id: "root", is_root: false,
      status: "active", code: null, gstin: "", pan: "", contact_person: "", email: "",
      phone: "", city: "", state: "", postal_code: "", people_count: 1, apps: [{ code: "dms", name: "DMS" }],
    },
    // Runs no app (T3): offered greyed, never chosen.
    {
      id: "t-kochi", kind: "dealer", name: "Kochi", parent_id: "root", is_root: false,
      status: "active", code: null, gstin: "", pan: "", contact_person: "", email: "",
      phone: "", city: "", state: "", postal_code: "", people_count: 0, apps: [],
    },
  ]),
}));

// The Admin panel's door to the link: DMS's Add User must never use it
// (2026-12-16) -- it needs `admin.user.create`, which a territory admin lacks.
vi.mock("../admin/api/users", async (importOriginal) => ({
  ...(await importOriginal<typeof usersApi>()),
  fetchInviteLink: vi.fn().mockRejectedValue(new Error("the Admin panel's door")),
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
const mockFetchAppUsers = vi.mocked(fetchAppUsers);
const mockFetchInviteRoles = vi.mocked(fetchInviteRoles);
const mockInviteAppUser = vi.mocked(inviteAppUser);
const mockFetchPersonRoles = vi.mocked(fetchPersonRoles);
const mockUpdateAppUser = vi.mocked(updateAppUser);
const mockSetAppUserStatus = vi.mocked(setAppUserStatus);
const mockRemoveAppUser = vi.mocked(removeAppUser);

/**
 * The owner as `/me` really sends them: every DMS permission by rule (C72),
 * `dms.user.create` among them. The shared factory lists only a few.
 */
function realOwner() {
  const owner = ownerMembership();
  return {
    ...owner,
    apps: owner.apps.map((app) =>
      app.key === "dms"
        ? {
            ...app,
            permissions: [
              ...app.permissions,
              "dms.user.view",
              "dms.user.create",
              "dms.user.update",
              "dms.user.deactivate",
              "dms.user.delete",
            ],
          }
        : app,
    ),
  };
}

/** Built-in roles (no territory, R2): they fit anywhere, so every picker offers them. */
const BUILT_IN = { territory_id: null, shared: false, grantable: true, below_yours: true };

const ROLES = [
  { code: "dms.group_operations", name: "Group operations", summary: "Runs every dealership.", ...BUILT_IN },
  {
    code: "dms.fleet_viewer",
    name: "Fleet viewer",
    summary: "Reads every dealership. Changes nothing.",
    ...BUILT_IN,
  },
];

const screens = [{ path: "dms/settings/*", element: <DmsSettingsRoutes /> }];
const PAGE = "/acme-motors/dms/settings/users";

function person(overrides: Partial<AppUser>): AppUser {
  return {
    id: "m-1",
    first_name: "",
    last_name: "",
    email: "someone@acme.test",
    is_owner: false,
    role: { code: "dms.manager", name: "Manager" },
    territories: [],
    places: [],
    can_see: [],
    status: "active",
    access_status: "active",
    position: null,
    below_yours: true,
    is_you: false,
    ...overrides,
  };
}

const PEOPLE: AppUser[] = [
  person({
    id: "owner",
    first_name: "Asha",
    last_name: "Rao",
    email: "asha@acme.test",
    is_owner: true,
    below_yours: false,
    role: null,
    access_status: null,
  }),
  person({
    id: "nish",
    first_name: "Nishanth",
    last_name: "K",
    email: "nish@acme.test",
    role: { code: "dms.sales_representative", name: "Sales representative" },
    territories: ["Chennai — Guindy"],
    places: [{ id: "t-guindy", name: "Chennai — Guindy" }],
    position: { id: "p-exec", name: "Sales Executive" },
  }),
  person({
    id: "off",
    first_name: "Ravi",
    last_name: "S",
    email: "ravi@acme.test",
    territories: ["Delhi East"],
    places: [{ id: "t-delhi", name: "Delhi East" }],
    status: "inactive",
    access_status: "disabled",
  }),
  person({
    id: "inv",
    first_name: "Priya",
    last_name: "M",
    email: "priya@acme.test",
    role: { code: "dms.technician", name: "Technician" },
    status: "pending",
    access_status: null,
    position: { id: "p-exec", name: "Sales Executive" },
  }),
];

function rows() {
  // The first row is the headings.
  return screen.getAllByRole("row").slice(1);
}

function cellsOf(row: HTMLElement) {
  return within(row)
    .getAllByRole("cell")
    .map((cell) => cell.textContent);
}

beforeEach(() => {
  mockFetchMe.mockReset();
  mockFetchAppUsers.mockReset();
  mockFetchInviteRoles.mockReset();
  mockInviteAppUser.mockReset();
  mockFetchPersonRoles.mockReset();
  mockUpdateAppUser.mockReset();
  mockSetAppUserStatus.mockReset();
  mockRemoveAppUser.mockReset();
  mockFetchInviteRoles.mockResolvedValue(ROLES);
  window.localStorage.clear();
  useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
  mockFetchMe.mockResolvedValue(me({ memberships: [realOwner()] }));
});

describe("DMS users", () => {
  it("lists everybody who holds DMS, the owner first as Owner, everywhere", async () => {
    mockFetchAppUsers.mockResolvedValue(PEOPLE);

    renderRoute({ path: PAGE, children: screens });

    expect(await screen.findByText("Asha Rao")).toBeInTheDocument();
    const [owner, nish, ravi, priya] = rows();

    expect(within(owner!).getByText("Owner", { selector: "span" })).toBeInTheDocument();
    expect(cellsOf(owner!)).toEqual(["Owner", "All", "Active", ""]);
    expect(cellsOf(nish!)).toEqual(["Sales representative", "Chennai — Guindy", "Active", ""]);
    expect(cellsOf(ravi!)).toEqual(["Manager", "Delhi East", "Inactive", ""]);
    // Pending: not placed yet, so no territory.
    expect(cellsOf(priya!)).toEqual(["Technician", "—", "Pending", ""]);
    expect(screen.getByText("4 users")).toBeInTheDocument();
  });

  it("filters by status", async () => {
    mockFetchAppUsers.mockResolvedValue(PEOPLE);

    renderRoute({ path: PAGE, children: screens });
    await screen.findByText("Asha Rao");

    fireEvent.change(screen.getByRole("combobox", { name: "Show" }), {
      target: { value: "pending" },
    });

    expect(rows()).toHaveLength(1);
    expect(screen.getByText("Priya M")).toBeInTheDocument();
    expect(screen.getByText("1 user")).toBeInTheDocument();

    fireEvent.change(screen.getByRole("combobox", { name: "Show" }), {
      target: { value: "inactive" },
    });
    expect(screen.getByText("Ravi S")).toBeInTheDocument();
    expect(screen.queryByText("Asha Rao")).not.toBeInTheDocument();
  });

  it("is searched from the topbar, by name or email", async () => {
    mockFetchAppUsers.mockResolvedValue(PEOPLE);

    renderRoute({ path: PAGE, children: screens });
    await screen.findByText("Asha Rao");

    const search = screen.getByPlaceholderText("Search users");
    fireEvent.change(search, { target: { value: "nish@" } });
    expect(rows()).toHaveLength(1);
    expect(screen.getByText("Nishanth K")).toBeInTheDocument();

    fireEvent.change(search, { target: { value: "nobody" } });
    expect(screen.getByText("No users match “nobody”.")).toBeInTheDocument();
  });


  it("says so, with a retry, when the list cannot load", async () => {
    mockFetchAppUsers.mockRejectedValue(new Error("boom"));

    renderRoute({ path: PAGE, children: screens });

    expect(await screen.findByText("Could not load users")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /try again|retry/i })).toBeInTheDocument();
  });
});

describe("Add User", () => {
  async function openDialog() {
    mockFetchAppUsers.mockResolvedValue(PEOPLE);
    renderRoute({ path: PAGE, children: screens });
    await screen.findByText("Asha Rao");
    fireEvent.click(screen.getByRole("button", { name: /Add User/ }));
    return screen.findByRole("dialog", { name: "Add user" });
  }

  it("places them at the territory chosen (TC1)", async () => {
    mockInviteAppUser.mockResolvedValue({
      ...PEOPLE[1]!,
      id: "inv-priya",
      email: "priya@acme.test",
      status: "pending",
    });
    const dialog = await openDialog();
    await within(dialog).findByRole("option", { name: "Fleet viewer" });
    await within(dialog).findByRole("option", { name: "South Region (Dealer)" });

    fill(dialog);
    fireEvent.change(within(dialog).getByLabelText("Territory"), { target: { value: "t-south" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Add user" }));

    await waitFor(() =>
      expect(mockInviteAppUser).toHaveBeenCalledWith(
        "acme-motors",
        "dms",
        expect.objectContaining({ territory: "t-south" }),
      ),
    );
  });

  it("makes somebody narrower than the organisation choose one (TC1)", async () => {
    vi.mocked(fetchInviteTerritories).mockResolvedValueOnce({
      required: true,
      territories: [{ id: "t-south", name: "South Region", kind: "dealer", depth: 0 }],
    });
    const dialog = await openDialog();
    await within(dialog).findByRole("option", { name: "Select a territory…" });

    fill(dialog);
    fireEvent.click(within(dialog).getByRole("button", { name: "Add user" }));

    expect(
      await within(dialog).findByText("Choose the territory where they will work."),
    ).toBeInTheDocument();
    expect(mockInviteAppUser).not.toHaveBeenCalled();
  });

  function fill(dialog: HTMLElement, role = "dms.fleet_viewer", position = "p-mgr") {
    fireEvent.change(within(dialog).getByLabelText("First name"), { target: { value: "Priya" } });
    fireEvent.change(within(dialog).getByLabelText("Last name"), { target: { value: "M" } });
    fireEvent.change(within(dialog).getByLabelText("Email"), {
      target: { value: "priya@acme.test" },
    });
    fireEvent.change(within(dialog).getByLabelText("Role in DMS"), { target: { value: role } });
    fireEvent.change(within(dialog).getByLabelText("Position in DMS"), {
      target: { value: position },
    });
  }

  it("offers DMS's organisation-level roles, each with what it does", async () => {
    const dialog = await openDialog();

    const picker = within(dialog).getByLabelText("Role in DMS");
    await within(dialog).findByRole("option", { name: "Group operations" });
    expect(
      within(picker)
        .getAllByRole("option")
        .map((option) => option.textContent),
    ).toEqual(["Select a role…", "Group operations", "Fleet viewer"]);

    fireEvent.change(picker, { target: { value: "dms.fleet_viewer" } });
    expect(
      within(dialog).getByText("Reads every dealership. Changes nothing."),
    ).toBeInTheDocument();
  });

  it("narrows the roles to the territory chosen, and clears one that no longer fits (R2)", async () => {
    mockFetchInviteRoles.mockResolvedValue([
      ...ROLES,
      { code: "dms.c_shared", name: "Field Sales", summary: "Shared.", territory_id: "t-org", shared: true, grantable: true, below_yours: true },
      { code: "dms.c_org", name: "Head Office Desk", summary: "Org.", territory_id: "t-org", shared: false, grantable: true, below_yours: true },
      { code: "dms.c_south", name: "South Lead", summary: "South.", territory_id: "t-south", shared: false, grantable: true, below_yours: true },
    ]);
    const dialog = await openDialog();
    const picker = within(dialog).getByLabelText("Role in DMS");
    await within(dialog).findByRole("option", { name: "Field Sales" });
    await within(dialog).findByRole("option", { name: "South Region (Dealer)" });
    const offered = () =>
      within(picker)
        .getAllByRole("option")
        .map((option) => option.textContent);

    // No territory yet: a built-in or a shared role only.
    expect(offered()).toEqual(["Select a role…", "Group operations", "Fleet viewer", "Field Sales"]);

    fireEvent.change(within(dialog).getByLabelText("Territory"), { target: { value: "t-south" } });
    expect(offered()).toContain("South Lead");
    expect(offered()).not.toContain("Head Office Desk");
    fill(dialog, "dms.c_south");

    fireEvent.change(within(dialog).getByLabelText("Territory"), { target: { value: "t-org" } });
    expect(offered()).toContain("Head Office Desk");
    expect(offered()).not.toContain("South Lead");
    // The South role is CLEARED, not just hidden: saving now asks for a role.
    fireEvent.click(within(dialog).getByRole("button", { name: "Add user" }));
    expect(await within(dialog).findByText("Choose a role.")).toBeInTheDocument();
    expect(mockInviteAppUser).not.toHaveBeenCalled();
  });

  it("greys the roles you may not give, saying why (2026-12-23)", async () => {
    mockFetchInviteRoles.mockResolvedValue([
      { ...ROLES[0]!, name: "DMS Admin", grantable: false, below_yours: false },
      { ...ROLES[1]!, code: "dms.c_strong", name: "Strong", grantable: false },
      ROLES[1]!,
    ]);
    const dialog = await openDialog();

    expect(
      await within(dialog).findByRole("option", { name: "DMS Admin — not below your role" }),
    ).toBeDisabled();
    expect(within(dialog).getByRole("option", { name: "Strong — more than you hold" })).toBeDisabled();
    expect(within(dialog).getByRole("option", { name: "Fleet viewer" })).toBeEnabled();
  });

  it("sends the person and the role, never the app, then shows the link", async () => {
    mockInviteAppUser.mockResolvedValue({
      id: "inv-priya",
      first_name: "Priya",
      last_name: "M",
      email: "priya@acme.test",
      is_owner: false,
      role: { code: "dms.fleet_viewer", name: "Fleet viewer" },
      territories: [],
      places: [],
      can_see: [],
      status: "pending",
      access_status: null,
      position: null,
      below_yours: true,
      is_you: false,
    });
    const dialog = await openDialog();
    await within(dialog).findByRole("option", { name: "Fleet viewer" });
    await within(dialog).findByRole("option", { name: "Sales Manager" });

    fill(dialog);
    fireEvent.click(within(dialog).getByRole("button", { name: "Add user" }));

    expect(await screen.findByRole("heading", { name: "User added" })).toBeInTheDocument();
    expect(mockInviteAppUser).toHaveBeenCalledWith("acme-motors", "dms", {
      first_name: "Priya",
      last_name: "M",
      email: "priya@acme.test",
      role: "dms.fleet_viewer",
      position: "p-mgr",
      // Left for later: the owner is organisation-wide (TC1).
      territory: null,
    });
    await waitFor(() => {
      expect(screen.getByLabelText("Invitation link")).toHaveValue(
        "http://localhost:5173/invite/token-for-priya",
      );
    });
    // From DMS's own door, never the Admin panel's (2026-12-16).
    expect(vi.mocked(fetchAppInviteLink)).toHaveBeenCalledWith("acme-motors", "dms", expect.any(String));
  });

  it("asks for a position before sending anything", async () => {
    const dialog = await openDialog();
    await within(dialog).findByRole("option", { name: "Sales Manager" });

    fill(dialog, "dms.fleet_viewer", "");
    fireEvent.click(within(dialog).getByRole("button", { name: "Add user" }));

    expect(await within(dialog).findByText("Choose a position.")).toBeInTheDocument();
    expect(mockInviteAppUser).not.toHaveBeenCalled();
  });

  it("asks for a role before sending anything", async () => {
    const dialog = await openDialog();
    await within(dialog).findByRole("option", { name: "Fleet viewer" });

    fill(dialog, "");
    fireEvent.click(within(dialog).getByRole("button", { name: "Add user" }));

    expect(await within(dialog).findByText("Choose a role.")).toBeInTheDocument();
    expect(mockInviteAppUser).not.toHaveBeenCalled();
  });

  it("says what the server refused, and keeps the form", async () => {
    mockInviteAppUser.mockRejectedValue(
      new ApiError({
        type: "about:blank",
        title: "Conflict",
        status: 409,
        detail: "Somebody in this organisation already uses that address.",
        code: "person_email_taken",
        trace_id: "t-1",
      }),
    );
    const dialog = await openDialog();
    await within(dialog).findByRole("option", { name: "Fleet viewer" });

    fill(dialog);
    fireEvent.click(within(dialog).getByRole("button", { name: "Add user" }));

    expect(
      await within(dialog).findByText("Somebody in this organisation already uses that address."),
    ).toBeInTheDocument();
    expect(within(dialog).getByLabelText("Email")).toHaveValue("priya@acme.test");
  });

  it("is greyed out for somebody who may see the list but not add", async () => {
    mockFetchMe.mockResolvedValue(
      me({
        memberships: [
          membership({
            role: "owner",
            apps: [appAccess("dms", { permissions: ["dms.user.view"] })],
          }),
        ],
      }),
    );
    mockFetchAppUsers.mockResolvedValue(PEOPLE);

    renderRoute({ path: PAGE, children: screens });
    await screen.findByText("Asha Rao");

    expect(screen.getByRole("button", { name: /Add User/ })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
  });
});

/* ---- A row's ⋮ and the person's panel (2026-11-24) ---------------------------- */

const DEALER_ROLES = [
  { code: "dms.manager", name: "Manager", summary: "Runs one dealership.", ...BUILT_IN },
  { code: "dms.technician", name: "Technician", summary: "Does the service work.", ...BUILT_IN },
];

/** The ⋮ menu's items for one person, as Radix draws them once it opens. */
async function openMenu(name: string) {
  // Enter, as the Admin panel's Users tests open it: jsdom has no pointer events
  // for Radix's menu to listen to.
  fireEvent.keyDown(screen.getByRole("button", { name: `More actions for ${name}` }), {
    key: "Enter",
  });
  return screen.findByRole("menu");
}

function item(menu: HTMLElement, label: string) {
  return within(menu).getByRole("menuitem", { name: label });
}

async function showList() {
  mockFetchAppUsers.mockResolvedValue(PEOPLE);
  const rendered = renderRoute({ path: PAGE, children: screens });
  await screen.findByText("Asha Rao");
  return rendered;
}

describe("a row's ⋮", () => {
  it("offers Edit, Deactivate and Delete on somebody who holds DMS", async () => {
    await showList();

    const menu = await openMenu("Nishanth K");

    expect(item(menu, "Edit")).not.toHaveAttribute("aria-disabled");
    expect(item(menu, "Deactivate")).not.toHaveAttribute("aria-disabled");
    expect(item(menu, "Delete")).not.toHaveAttribute("aria-disabled");
  });

  it("offers Activate on somebody whose DMS is switched off", async () => {
    await showList();

    const menu = await openMenu("Ravi S");

    expect(item(menu, "Activate")).toBeInTheDocument();
  });

  it("greys out everything on the owner, and says why", async () => {
    await showList();

    const menu = await openMenu("Asha Rao");

    for (const label of ["Edit", "Deactivate", "Delete"]) {
      expect(item(menu, label)).toHaveAttribute("aria-disabled", "true");
    }
    expect(within(menu).getByText(/holds every app by default/)).toBeInTheDocument();
  });

  it("greys out Deactivate on somebody pending, who has no DMS yet", async () => {
    await showList();

    const menu = await openMenu("Priya M");

    expect(item(menu, "Deactivate")).toHaveAttribute("aria-disabled", "true");
    expect(item(menu, "Edit")).not.toHaveAttribute("aria-disabled");
    expect(item(menu, "Delete")).not.toHaveAttribute("aria-disabled");
  });

  it("greys out everybody whose role is not below yours, and says why (2026-12-23)", async () => {
    mockFetchAppUsers.mockResolvedValue([PEOPLE[0]!, { ...PEOPLE[1]!, below_yours: false }]);
    renderRoute({ path: PAGE, children: screens });
    await screen.findByText("Asha Rao");

    const menu = await openMenu("Nishanth K");

    for (const label of ["Edit", "Deactivate", "Delete"]) {
      expect(item(menu, label)).toHaveAttribute("aria-disabled", "true");
    }
    expect(menu).toHaveTextContent("Their role is not below yours, so you cannot change them.");
  });

  it("leaves you only Edit on your own row, for your name (2026-12-23)", async () => {
    const you = { ...PEOPLE[1]!, below_yours: false, is_you: true };
    mockFetchAppUsers.mockResolvedValue([PEOPLE[0]!, you]);
    mockFetchPersonRoles.mockResolvedValue(ROLES);
    mockUpdateAppUser.mockResolvedValue(you);
    renderRoute({ path: PAGE, children: screens });
    await screen.findByText("Asha Rao");

    const menu = await openMenu("Nishanth K");
    for (const label of ["Deactivate", "Delete"]) {
      expect(item(menu, label)).toHaveAttribute("aria-disabled", "true");
    }
    expect(menu).toHaveTextContent("Only your name is yours to change here.");
    fireEvent.click(item(menu, "Edit"));

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).queryByRole("combobox")).not.toBeInTheDocument();
    expect(within(dialog).getByLabelText("Role in DMS")).toHaveValue("Sales representative");
    expect(within(dialog).queryByText("Can see records of")).not.toBeInTheDocument();
    fireEvent.change(within(dialog).getByLabelText(/First name/), { target: { value: "Nish" } });
    await waitFor(() =>
      expect(within(dialog).getByRole("button", { name: "Save changes" })).toBeEnabled(),
    );
    fireEvent.click(within(dialog).getByRole("button", { name: "Save changes" }));

    // The rest goes back exactly as it is; what they see is not sent at all.
    await waitFor(() =>
      expect(mockUpdateAppUser).toHaveBeenCalledWith("acme-motors", "dms", "nish", {
        first_name: "Nish",
        last_name: "K",
        email: "nish@acme.test",
        role: "dms.sales_representative",
        position: "p-exec",
      }),
    );
  });

  it("greys out each act this person may not do", async () => {
    mockFetchMe.mockResolvedValue(
      me({
        memberships: [
          membership({
            role: "owner",
            apps: [appAccess("dms", { permissions: ["dms.user.view"] })],
          }),
        ],
      }),
    );
    await showList();

    const menu = await openMenu("Nishanth K");

    for (const label of ["Edit", "Deactivate", "Delete"]) {
      expect(item(menu, label)).toHaveAttribute("aria-disabled", "true");
    }
  });

  it("Deactivate switches their DMS off", async () => {
    mockSetAppUserStatus.mockResolvedValue({
      ...PEOPLE[1]!,
      status: "inactive",
      access_status: "disabled",
    });
    await showList();

    fireEvent.click(item(await openMenu("Nishanth K"), "Deactivate"));

    await waitFor(() =>
      expect(mockSetAppUserStatus).toHaveBeenCalledWith("acme-motors", "dms", "nish", "deactivate"),
    );
  });

  it("says so when the server refuses a Deactivate", async () => {
    mockSetAppUserStatus.mockRejectedValue(
      new ApiError({
        type: "about:blank",
        title: "Conflict",
        status: 409,
        detail: "That cannot be done right now.",
        code: "conflict",
        trace_id: "t-1",
      }),
    );
    await showList();

    fireEvent.click(item(await openMenu("Nishanth K"), "Deactivate"));

    expect(await screen.findByText("That cannot be done right now.")).toBeInTheDocument();
  });

  it("Delete asks first, then takes DMS away", async () => {
    mockRemoveAppUser.mockResolvedValue(undefined);
    await showList();

    fireEvent.click(item(await openMenu("Nishanth K"), "Delete"));
    const dialog = await screen.findByRole("dialog", { name: "Remove Nishanth K from DMS?" });
    expect(within(dialog).getByText(/They stay in the organisation/)).toBeInTheDocument();
    expect(mockRemoveAppUser).not.toHaveBeenCalled();

    fireEvent.click(within(dialog).getByRole("button", { name: "Remove from DMS" }));

    await waitFor(() => expect(mockRemoveAppUser).toHaveBeenCalledWith("acme-motors", "dms", "nish"));
  });
});

describe("Edit", () => {
  async function openEdit(name = "Nishanth K") {
    await showList();
    fireEvent.click(item(await openMenu(name), "Edit"));
    return screen.findByRole("dialog", { name: "Edit user" });
  }

  it("starts from what is saved, and offers the roles that fit them", async () => {
    // Their role LAST: while the list loaded, the box once fell back to the
    // first option and showed a role they do not hold (found in the browser).
    mockFetchPersonRoles.mockResolvedValue([
      ...DEALER_ROLES,
      { code: "dms.sales_representative", name: "Sales representative", summary: "Sells.", ...BUILT_IN },
    ]);
    const dialog = await openEdit();

    expect(within(dialog).getByLabelText(/First name/)).toHaveValue("Nishanth");
    expect(within(dialog).getByLabelText(/Email/)).toHaveAttribute("readonly");
    await within(dialog).findByRole("option", { name: "Manager" });
    expect(within(dialog).getByLabelText("Role in DMS")).toHaveValue("dms.sales_representative");
    expect(mockFetchPersonRoles).toHaveBeenCalledWith("acme-motors", "dms", "nish");
  });

  it("sends their details and the new role", async () => {
    mockFetchPersonRoles.mockResolvedValue([
      { code: "dms.sales_representative", name: "Sales representative", summary: "Sells.", ...BUILT_IN },
      ...DEALER_ROLES,
    ]);
    mockUpdateAppUser.mockResolvedValue(PEOPLE[1]!);
    const dialog = await openEdit();
    await within(dialog).findByRole("option", { name: "Manager" });

    fireEvent.change(within(dialog).getByLabelText(/Last name/), { target: { value: "Kumar" } });
    fireEvent.change(within(dialog).getByLabelText("Role in DMS"), {
      target: { value: "dms.manager" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save changes" }));

    await waitFor(() =>
      expect(mockUpdateAppUser).toHaveBeenCalledWith("acme-motors", "dms", "nish", {
        first_name: "Nishanth",
        last_name: "Kumar",
        email: "nish@acme.test",
        role: "dms.manager",
        // Their position, as saved (step 5): Edit starts on it.
        position: "p-exec",
        // What they can see beside where they work (T4b), unchanged: nothing
        // ticked. Never where they work: Edit cannot move anybody (2026-12-15).
        can_see: [],
      }),
    );
  });

  it("shows where they work read only, and says where it is changed (2026-12-15)", async () => {
    mockFetchPersonRoles.mockResolvedValue(ROLES);
    const dialog = await openEdit();
    await within(dialog).findByRole("list", { name: "Can see records of" });

    const territory = within(dialog).getByLabelText("Territory");
    expect(territory).toHaveValue("Chennai — Guindy");
    expect(territory).toHaveAttribute("readonly");
    expect(
      within(dialog).getByText(
        "Changed in the Admin panel: Territory Management → the territory's People tab.",
      ),
    ).toBeInTheDocument();
    expect(within(dialog).queryByLabelText("Add a place")).not.toBeInTheDocument();
  });

  it("sends what they can see: only under their own territory, their place locked", async () => {
    mockFetchPersonRoles.mockResolvedValue([
      { code: "dms.sales_representative", name: "Sales representative", summary: "Sells.", ...BUILT_IN },
    ]);
    mockUpdateAppUser.mockResolvedValue(PEOPLE[1]!);
    const dialog = await openEdit();
    const list = await within(dialog).findByRole("list", { name: "Can see records of" });

    // Never beside their territory (Delhi East, Kochi) nor above it (Acme Motors).
    expect(
      within(list)
        .getAllByRole("checkbox")
        .map((box) => box.closest("label")?.textContent),
    ).toEqual([
      "Chennai — Guindy (Dealer)Their place",
      "Adyar (Branch)",
      "Velachery (Branch)— doesn't run DMS",
    ]);
    expect(within(list).getByRole("checkbox", { name: /Chennai — Guindy/ })).toBeDisabled();
    expect(within(list).getByRole("checkbox", { name: /^Velachery/ })).toBeDisabled();
    fireEvent.click(within(list).getByRole("checkbox", { name: /^Adyar/ }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Save changes" }));

    await waitFor(() =>
      expect(mockUpdateAppUser).toHaveBeenCalledWith(
        "acme-motors",
        "dms",
        "nish",
        expect.objectContaining({ can_see: ["t-adyar"] }),
      ),
    );
    expect(mockUpdateAppUser.mock.calls[0]![3]).not.toHaveProperty("territories");
  });

  it("lets go of a tick from before the rule when saving (beside their territory)", async () => {
    mockFetchPersonRoles.mockResolvedValue([
      { code: "dms.sales_representative", name: "Sales representative", summary: "Sells.", ...BUILT_IN },
    ]);
    mockUpdateAppUser.mockResolvedValue(PEOPLE[1]!);
    mockFetchAppUsers.mockResolvedValue(
      PEOPLE.map((person) =>
        person.id === "nish"
          ? {
              ...person,
              can_see: [
                { id: "t-adyar", name: "Adyar" },
                { id: "t-delhi", name: "Delhi East" },
              ],
            }
          : person,
      ),
    );
    // Not `openEdit()`: its list helper resets the people to PEOPLE.
    renderRoute({ path: PAGE, children: screens });
    await screen.findByText("Asha Rao");
    fireEvent.click(item(await openMenu("Nishanth K"), "Edit"));
    const dialog = await screen.findByRole("dialog", { name: "Edit user" });
    await within(dialog).findByRole("list", { name: "Can see records of" });

    fireEvent.click(within(dialog).getByRole("button", { name: "Save changes" }));

    await waitFor(() =>
      expect(mockUpdateAppUser).toHaveBeenCalledWith(
        "acme-motors",
        "dms",
        "nish",
        expect.objectContaining({ can_see: ["t-adyar"] }),
      ),
    );
  });

  it("says somebody pending is placed once they join, and sends no places", async () => {
    mockFetchPersonRoles.mockResolvedValue(ROLES);
    mockUpdateAppUser.mockResolvedValue(PEOPLE[3]!);
    const dialog = await openEdit("Priya M");
    await within(dialog).findByRole("option", { name: "Fleet viewer" });

    expect(within(dialog).getByLabelText("Territory")).toHaveValue("Placed once they have joined");
    fireEvent.change(within(dialog).getByLabelText("Role in DMS"), {
      target: { value: "dms.fleet_viewer" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save changes" }));

    await waitFor(() => expect(mockUpdateAppUser).toHaveBeenCalled());
    expect(mockUpdateAppUser.mock.calls[0]![3]).not.toHaveProperty("territories");
  });

  it("changes their position (the owner, 2026-11-27: in Edit)", async () => {
    mockFetchPersonRoles.mockResolvedValue([
      { code: "dms.sales_representative", name: "Sales representative", summary: "Sells.", ...BUILT_IN },
    ]);
    mockUpdateAppUser.mockResolvedValue(PEOPLE[1]!);
    const dialog = await openEdit();
    const position = await within(dialog).findByLabelText("Position in DMS");
    expect(position).toHaveValue("p-exec");

    fireEvent.change(position, { target: { value: "p-mgr" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save changes" }));

    await waitFor(() =>
      expect(mockUpdateAppUser).toHaveBeenCalledWith(
        "acme-motors",
        "dms",
        "nish",
        expect.objectContaining({ position: "p-mgr" }),
      ),
    );
  });

  it("saves their current role when only their name changes", async () => {
    mockFetchPersonRoles.mockResolvedValue([
      ...DEALER_ROLES,
      { code: "dms.sales_representative", name: "Sales representative", summary: "Sells.", ...BUILT_IN },
    ]);
    mockUpdateAppUser.mockResolvedValue(PEOPLE[1]!);
    const dialog = await openEdit();
    await within(dialog).findByRole("option", { name: "Manager" });

    fireEvent.change(within(dialog).getByLabelText(/Last name/), { target: { value: "Kumar" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save changes" }));

    await waitFor(() =>
      expect(mockUpdateAppUser).toHaveBeenCalledWith(
        "acme-motors",
        "dms",
        "nish",
        expect.objectContaining({ role: "dms.sales_representative" }),
      ),
    );
  });

  it("offers only roles you may give, and the one they hold (2026-12-23)", async () => {
    mockFetchPersonRoles.mockResolvedValue([
      { ...DEALER_ROLES[0]!, grantable: false, below_yours: false },
      { ...DEALER_ROLES[1]!, code: "dms.sales_representative", name: "Sales representative", grantable: false },
    ]);
    const dialog = await openEdit();

    expect(
      await within(dialog).findByRole("option", { name: "Manager — not below your role" }),
    ).toBeDisabled();
    expect(within(dialog).getByRole("option", { name: "Sales representative" })).toBeEnabled();
  });

  it("lets a pending person's address be corrected", async () => {
    mockFetchPersonRoles.mockResolvedValue(ROLES);
    const dialog = await openEdit("Priya M");

    expect(within(dialog).getByLabelText(/Email/)).not.toHaveAttribute("readonly");
  });
});

describe("a pending person's link (2026-12-16)", () => {
  it("shows and resends it through DMS's own doors", async () => {
    await showList();
    fireEvent.click(screen.getByText("Priya M"));
    const panel = await screen.findByRole("complementary", { name: "Priya M" });

    fireEvent.click(within(panel).getByRole("button", { name: "Show link" }));
    expect(await within(panel).findByLabelText("Invitation link")).toHaveValue(
      "http://localhost:5173/invite/token-for-priya",
    );
    expect(vi.mocked(fetchAppInviteLink)).toHaveBeenCalledWith("acme-motors", "dms", "inv");

    fireEvent.click(within(panel).getByRole("button", { name: "Resend" }));
    await waitFor(() =>
      expect(vi.mocked(resendAppInvitation)).toHaveBeenCalledWith("acme-motors", "dms", "inv"),
    );
  });

  it("is greyed for somebody whose role is not below yours: the link joins as them", async () => {
    mockFetchAppUsers.mockResolvedValue([PEOPLE[0]!, { ...PEOPLE[3]!, below_yours: false }]);
    renderRoute({ path: `${PAGE}/inv`, children: screens });
    const panel = await screen.findByRole("complementary", { name: "Priya M" });

    for (const button of within(panel).getAllByRole("button", { name: /link|resend/i })) {
      expect(
        button.hasAttribute("disabled") || button.getAttribute("aria-disabled") === "true",
      ).toBe(true);
    }
  });

  it("is not offered for somebody who has joined", async () => {
    await showList();
    fireEvent.click(screen.getByText("Nishanth K"));
    const panel = await screen.findByRole("complementary", { name: "Nishanth K" });

    expect(within(panel).queryByRole("button", { name: "Show link" })).toBeNull();
  });
});

describe("the person's panel", () => {
  it("opens beside the list with one tab, Basic Info", async () => {
    const { router } = await showList();

    fireEvent.click(screen.getByText("Nishanth K"));

    const panel = await screen.findByRole("complementary", { name: "Nishanth K" });
    expect(router.state.location.pathname).toBe("/acme-motors/dms/settings/users/nish");
    expect(within(panel).getAllByRole("tab").map((tab) => tab.textContent)).toEqual([
      "Basic Info",
    ]);
    const facts = within(panel).getByRole("tabpanel");
    expect(within(facts).getByText("Sales representative")).toBeInTheDocument();
    expect(within(facts).getByText("Chennai — Guindy")).toBeInTheDocument();
    expect(within(facts).getByText("Active")).toBeInTheDocument();
    expect(within(facts).getByText("nish@acme.test")).toBeInTheDocument();
  });

  it("shows the owner as Owner, everywhere", async () => {
    mockFetchAppUsers.mockResolvedValue(PEOPLE);
    renderRoute({ path: `${PAGE}/owner`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "Asha Rao" });
    const facts = within(panel).getByRole("tabpanel");
    expect(within(facts).getByText("Owner")).toBeInTheDocument();
    expect(within(facts).getByText("All")).toBeInTheDocument();
  });

  it("says so when the address names somebody who no longer holds DMS", async () => {
    mockFetchAppUsers.mockResolvedValue(PEOPLE);
    renderRoute({ path: `${PAGE}/gone`, children: screens });

    expect(await screen.findByText(/no longer holds DMS/)).toBeInTheDocument();
  });
});
