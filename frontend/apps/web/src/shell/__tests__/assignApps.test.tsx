/**
 * Assign applications (C83, designed on the canvas "Assign app dialog"):
 * Admin panel → Users → a person → Applications → "+". Two steps in one
 * dialog -- choose apps, then each app's details (its role today) -- and one
 * request that assigns them all.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import type * as usersApi from "../admin/api/users";
import { assignApps, fetchUsers } from "../admin/api/users";
import { fetchRoles } from "../admin/api/roles";
import { UsersScreen } from "../admin/screens/UsersScreen";
import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import { renderRoute } from "./harness";
import { appAccess, me, membership, ownerMembership, roleCatalogue, adminRoleFor } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

vi.mock("../admin/api/users", async (importOriginal) => ({
  ...(await importOriginal<typeof usersApi>()),
  fetchUsers: vi.fn(),
  assignApps: vi.fn(),
}));

// The positions a DMS assignment needs (position chart step 5, 2026-11-27).
vi.mock("../admin/api/applications", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../admin/api/applications")>()),
  fetchApplicationPositions: vi.fn(() =>
    Promise.resolve([
    { id: "p-exec", name: "Sales Executive", reports_to: "Sales Manager" },
    { id: "p-mgr", name: "Sales Manager", reports_to: "Owner" },
  ]),
  ),
}));

vi.mock("../admin/api/roles", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../admin/api/roles")>()),
  fetchRoles: vi.fn(),
}));

const mockFetchMe = vi.mocked(fetchMe);
const mockFetchUsers = vi.mocked(fetchUsers);
const mockAssignApps = vi.mocked(assignApps);
const mockFetchRoles = vi.mocked(fetchRoles);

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

/** Joined with no app -- the usual newcomer since C83. */
const ASHA = user({ id: "asha", first_name: "Asha", last_name: "Pillai" });
/** Holds DMS already: only CRM is left to give. */
const RAVI = user({
  id: "ravi",
  first_name: "Ravi",
  last_name: "Kumar",
  apps: [{ app: "dms", role_code: "dms.fleet_viewer", role_name: "Fleet viewer", status: "active" }],
});
/** Holds everything the organisation subscribes to (DMS and CRM). */
const MEERA = user({
  id: "meera",
  first_name: "Meera",
  last_name: "Nair",
  apps: [
    { app: "dms", role_code: "dms.fleet_viewer", role_name: "Fleet viewer", status: "active" },
    { app: "crm", role_code: "crm.member", role_name: "CRM user", status: "active" },
  ],
});
const KIRAN = user({ id: "kiran", first_name: "Kiran", last_name: "Bose", status: "invited" });
const OWNER = user({ id: "owner", first_name: "Anita", last_name: "Rao", role: "owner" });

const routes = [
  { path: "admin/users", element: <UsersScreen /> },
  { path: "admin/users/:userId", element: <UsersScreen /> },
];

beforeEach(() => {
  vi.clearAllMocks();
  // The owner's organisation subscribes to DMS and CRM; E-commerce is not bought.
  mockFetchMe.mockResolvedValue(me({ memberships: [ownerMembership()] }));
  mockFetchUsers.mockResolvedValue([ASHA, RAVI, MEERA, KIRAN, OWNER]);
  mockFetchRoles.mockResolvedValue(roleCatalogue());
  mockAssignApps.mockImplementation((_org, userId) =>
    Promise.resolve({ ...ASHA, id: userId }),
  );
});

async function openApplications(id: string, name: string) {
  renderRoute({ path: `/acme-motors/admin/users/${id}`, children: routes });
  const panel = await screen.findByRole("complementary", { name });
  fireEvent.click(within(panel).getByRole("tab", { name: "Applications" }));
  return panel;
}

async function openDialog(id: string, name: string) {
  const panel = await openApplications(id, name);
  fireEvent.click(within(panel).getByRole("button", { name: `Assign applications to ${name}` }));
  return screen.findByRole("dialog");
}

function rowNames(dialog: HTMLElement) {
  const list = within(dialog).getByRole("list", { name: /can be given/ });
  return within(list)
    .queryAllByRole("checkbox")
    .map((box) => box.closest("label")?.textContent ?? "");
}

describe("step 1: choosing applications", () => {
  it("lists only apps the organisation subscribes to that the person lacks", async () => {
    const dialog = await openDialog("ravi", "Ravi Kumar");

    const rows = rowNames(dialog);
    expect(rows).toHaveLength(1);
    expect(rows[0]).toMatch(/CRM/);
    // Not E-commerce (not bought), not DMS (held), never the Admin panel.
    expect(dialog).not.toHaveTextContent(/E-commerce/);
  });

  it("greys an app their territory does not run, saying where they work", async () => {
    // One territory per person (2026-12-16): a new app goes where they work.
    mockFetchUsers.mockResolvedValue([
      {
        ...RAVI,
        territory: { id: "south", name: "South Region" },
        territory_apps: ["dms"],
      },
    ]);
    const dialog = await openDialog("ravi", "Ravi Kumar");

    expect(dialog).toHaveTextContent(/Works at South Region\. A new app goes there/);
    const crm = within(dialog).getByRole("checkbox", { name: /CRM/ });
    expect(crm).toBeDisabled();
    expect(crm.closest("label")).toHaveTextContent("Doesn't run at South Region");
    expect(within(dialog).getByRole("button", { name: "CRM details" })).toBeDisabled();
  });

  it("offers every app to somebody placed nowhere, saying so", async () => {
    const dialog = await openDialog("ravi", "Ravi Kumar");

    expect(dialog).toHaveTextContent(/Not placed yet — their apps go wherever they are placed/);
    expect(within(dialog).getByRole("checkbox", { name: /CRM/ })).toBeEnabled();
  });

  it("searches the apps by name", async () => {
    const dialog = await openDialog("asha", "Asha Pillai");

    fireEvent.change(within(dialog).getByRole("searchbox"), { target: { value: "crm" } });

    expect(rowNames(dialog)).toHaveLength(1);
    expect(rowNames(dialog)[0]).toMatch(/CRM/);
  });

  it("says so when nothing is left to assign", async () => {
    const dialog = await openDialog("meera", "Meera Nair");

    expect(dialog).toHaveTextContent(/already has every app Acme Motors subscribes to/);
    expect(within(dialog).queryByRole("button", { name: /^Assign/ })).not.toBeInTheDocument();
  });

  it("tells a pending person's assigner the apps wait on the invitation", async () => {
    const dialog = await openDialog("kiran", "Kiran Bose");

    expect(dialog).toHaveTextContent(/has not joined yet/);
    expect(within(dialog).getByText("Pending")).toBeInTheDocument();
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

describe("step 2: one app's details", () => {
  it("offers only the DMS roles that fit where they work (R2)", async () => {
    mockFetchRoles.mockResolvedValue(TERRITORY_ROLES);
    mockFetchUsers.mockResolvedValue([
      { ...ASHA, territory: { id: "t-south", name: "South Region" }, territory_apps: ["dms"] },
    ]);
    const dialog = await openDialog("asha", "Asha Pillai");

    fireEvent.click(within(dialog).getByRole("checkbox", { name: /DMS/ }));
    expect(
      await within(dialog).findByText(
        "DMS goes where Asha Pillai works, South Region. Roles offered: built-in, shared, and South Region's own.",
      ),
    ).toBeInTheDocument();

    const picker = await within(dialog).findByLabelText("Role in DMS");
    const values = within(picker).getAllByRole("option").map((o) => o.getAttribute("value"));
    expect(values).toEqual(expect.arrayContaining(["dms.manager", "dms.c_shared", "dms.c_south"]));
    expect(values).not.toContain("dms.c_org");
  });

  it("offers somebody placed nowhere a built-in or a shared role only (R2)", async () => {
    mockFetchRoles.mockResolvedValue(TERRITORY_ROLES);
    const dialog = await openDialog("asha", "Asha Pillai");

    fireEvent.click(within(dialog).getByRole("checkbox", { name: /DMS/ }));
    expect(
      await within(dialog).findByText(
        "Asha Pillai works at no territory yet, so only built-in and shared roles fit. Once they are placed, Edit gives that territory's own roles.",
      ),
    ).toBeInTheDocument();

    const picker = await within(dialog).findByLabelText("Role in DMS");
    const values = within(picker).getAllByRole("option").map((o) => o.getAttribute("value"));
    expect(values).toContain("dms.c_shared");
    expect(values).not.toContain("dms.c_org");
    expect(values).not.toContain("dms.c_south");
  });

  it("opens when an app is ticked, offering every DMS role (only app roles)", async () => {
    const dialog = await openDialog("asha", "Asha Pillai");

    fireEvent.click(within(dialog).getByRole("checkbox", { name: /DMS/ }));

    const picker = await within(dialog).findByLabelText("Role in DMS");
    const options = within(picker).getAllByRole("option").map((o) => o.textContent);
    expect(options[0]).toBe("Select a role…");
    expect(options).toEqual(expect.arrayContaining(["Fleet viewer", "Group operations", "Manager"]));
    expect(within(dialog).getByText("Information needed to assign this app.")).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "Create a new role" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
  });

  it("will not finish without a role", async () => {
    const dialog = await openDialog("asha", "Asha Pillai");
    fireEvent.click(within(dialog).getByRole("checkbox", { name: /DMS/ }));
    await within(dialog).findByLabelText("Role in DMS");

    fireEvent.click(within(dialog).getByRole("button", { name: "Done" }));

    expect(await within(dialog).findByText("Choose a role for DMS.")).toBeInTheDocument();
  });

  it("returns to the list with the app ticked and its role shown", async () => {
    const dialog = await openDialog("asha", "Asha Pillai");
    fireEvent.click(within(dialog).getByRole("checkbox", { name: /DMS/ }));
    fireEvent.change(await within(dialog).findByLabelText("Role in DMS"), {
      target: { value: "dms.group_operations" },
    });
    fireEvent.change(await within(dialog).findByLabelText("Position in DMS"), {
      target: { value: "p-exec" },
    });

    fireEvent.click(within(dialog).getByRole("button", { name: "Done" }));

    expect(within(dialog).getByRole("checkbox", { name: /DMS/ })).toBeChecked();
    expect(within(dialog).getByText("Role: Group operations")).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "Assign 1 app" })).toBeEnabled();
  });

  it("leaves the app unticked when they go back without finishing", async () => {
    const dialog = await openDialog("asha", "Asha Pillai");
    fireEvent.click(within(dialog).getByRole("checkbox", { name: /DMS/ }));
    await within(dialog).findByLabelText("Role in DMS");

    fireEvent.click(within(dialog).getByRole("button", { name: "Back to applications" }));

    expect(within(dialog).getByRole("checkbox", { name: /DMS/ })).not.toBeChecked();
    expect(within(dialog).getByRole("button", { name: /^Assign/ })).toBeDisabled();
  });

  it("preselects an app's only role", async () => {
    const dialog = await openDialog("asha", "Asha Pillai");

    fireEvent.click(within(dialog).getByRole("checkbox", { name: /CRM/ }));

    expect(await within(dialog).findByLabelText("Role in CRM")).toHaveValue("crm.member");
  });
});

describe("assigning", () => {
  it("sends every chosen app with its role in one request", async () => {
    const dialog = await openDialog("asha", "Asha Pillai");

    fireEvent.click(within(dialog).getByRole("checkbox", { name: /DMS/ }));
    fireEvent.change(await within(dialog).findByLabelText("Role in DMS"), {
      target: { value: "dms.fleet_viewer" },
    });
    fireEvent.change(await within(dialog).findByLabelText("Position in DMS"), {
      target: { value: "p-mgr" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Done" }));
    fireEvent.click(within(dialog).getByRole("checkbox", { name: /CRM/ }));
    await within(dialog).findByLabelText("Role in CRM");
    // Every app but the Admin panel takes a position (2026-12-17), from the one chart.
    fireEvent.change(await within(dialog).findByLabelText("Position in CRM"), {
      target: { value: "p-mgr" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Done" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Assign 2 apps" }));

    await waitFor(() => {
      expect(mockAssignApps).toHaveBeenCalledTimes(1);
    });
    expect(mockAssignApps).toHaveBeenCalledWith("acme-motors", "asha", [
      { app: "dms", role: "dms.fleet_viewer", position: "p-mgr" },
      { app: "crm", role: "crm.member", position: "p-mgr" },
    ]);
  });

  it("needs a position for CRM too before Done", async () => {
    const dialog = await openDialog("asha", "Asha Pillai");
    fireEvent.click(within(dialog).getByRole("checkbox", { name: /CRM/ }));
    await within(dialog).findByLabelText("Position in CRM");

    fireEvent.click(within(dialog).getByRole("button", { name: "Done" }));

    expect(await within(dialog).findByText("Choose a position for CRM.")).toBeInTheDocument();
  });

  it("needs a position for DMS before Done", async () => {
    const dialog = await openDialog("asha", "Asha Pillai");
    fireEvent.click(within(dialog).getByRole("checkbox", { name: /DMS/ }));
    fireEvent.change(await within(dialog).findByLabelText("Role in DMS"), {
      target: { value: "dms.group_operations" },
    });
    await within(dialog).findByLabelText("Position in DMS");

    fireEvent.click(within(dialog).getByRole("button", { name: "Done" }));

    expect(await within(dialog).findByText("Choose a position for DMS.")).toBeInTheDocument();
    expect(within(dialog).queryByLabelText("Position in CRM")).not.toBeInTheDocument();
  });

  it("unticking takes an app back out", async () => {
    const dialog = await openDialog("asha", "Asha Pillai");
    fireEvent.click(within(dialog).getByRole("checkbox", { name: /CRM/ }));
    await within(dialog).findByLabelText("Role in CRM");
    fireEvent.change(await within(dialog).findByLabelText("Position in CRM"), {
      target: { value: "p-mgr" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Done" }));

    fireEvent.click(within(dialog).getByRole("checkbox", { name: /CRM/ }));

    expect(within(dialog).getByRole("button", { name: /^Assign/ })).toBeDisabled();
  });
});

describe("the Admin panel tile", () => {
  // Named as the Admins and Roles tabs name them: the owner administers the
  // organisation too, and read "Organisation admin" here before.
  it("calls the owner the Organization Owner", async () => {
    mockFetchUsers.mockResolvedValue([{ ...OWNER, administers: "organisation" }]);
    const panel = await openApplications("owner", "Anita Rao");

    const tiles = within(panel).getByRole("list", { name: "Anita Rao's applications" });
    expect(within(tiles).getByText("Organization Owner")).toBeInTheDocument();
    expect(within(tiles).queryByText("Organization Admin")).toBeNull();
  });

  it("calls an organisation admin the Organization Admin", async () => {
    mockFetchUsers.mockResolvedValue([{ ...ASHA, role: "admin", administers: "organisation" }]);
    const panel = await openApplications("asha", "Asha Pillai");

    const tiles = within(panel).getByRole("list", { name: "Asha Pillai's applications" });
    expect(within(tiles).getByText("Organization Admin")).toBeInTheDocument();
  });
});

describe("who sees the +", () => {
  it("is not on the owner's panel: they hold every app by rule", async () => {
    const panel = await openApplications("owner", "Anita Rao");

    expect(within(panel).queryByRole("button", { name: /Assign applications/ })).toBeNull();
  });

  it("is not offered without admin.user.assign_app", async () => {
    mockFetchMe.mockResolvedValue(
      me({
        memberships: [
          membership({
            role: "admin",
            apps: [
              appAccess("dms"),
              appAccess("admin", {
                modules: [{ code: "user_management", sub_modules: [{ code: "user", tabs: [] }] }],
                permissions: ["admin.user.view", "admin.user.update"],
              }),
            ],
          }),
        ],
      }),
    );

    const panel = await openApplications("asha", "Asha Pillai");

    expect(within(panel).queryByRole("button", { name: /Assign applications/ })).toBeNull();
  });
});
