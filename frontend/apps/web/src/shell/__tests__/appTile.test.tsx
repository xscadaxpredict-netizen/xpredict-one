/**
 * The app tile's Edit | Disable | Unassign (the owner, 2026-11-20, as Zoho's):
 * Admin panel -> Users -> a person -> Applications -> one app.
 *
 *   Edit      -- a dialog with the app's role, roles that fit where they sit.
 *   Disable   -- asks first; the tile then says "Disabled" and offers Enable.
 *   Unassign  -- asks first; the app goes.
 *
 * Each on its own permission. The owner's tiles and the Admin panel tile stay
 * greyed, and a pending person's app cannot be disabled.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { ApiError } from "@xpredict/api-client";

import type * as usersApi from "../admin/api/users";
import { changeAppRole, fetchUsers, setAppStatus, unassignApp } from "../admin/api/users";
import { fetchRoles } from "../admin/api/roles";
import { UsersScreen } from "../admin/screens/UsersScreen";
import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import { renderRoute } from "./harness";
import { ADMIN_PANEL_TREE, appAccess, me, membership, roleCatalogue, adminRoleFor } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

vi.mock("../admin/api/users", async (importOriginal) => ({
  ...(await importOriginal<typeof usersApi>()),
  fetchUsers: vi.fn(),
  changeAppRole: vi.fn(),
  setAppStatus: vi.fn(),
  unassignApp: vi.fn(),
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
const mockChangeAppRole = vi.mocked(changeAppRole);
const mockSetAppStatus = vi.mocked(setAppStatus);
const mockUnassignApp = vi.mocked(unassignApp);
const mockFetchRoles = vi.mocked(fetchRoles);

const ALL_THREE = ["admin.user.edit_app", "admin.user.disable_app", "admin.user.unassign_app"];

/** An organisation admin holding exactly these Admin panel permissions. */
function adminWith(permissions: string[]) {
  return me({
    memberships: [
      membership({
        role: "admin",
        apps: [
          appAccess("dms"),
          appAccess("admin", {
            modules: ADMIN_PANEL_TREE,
            permissions: ["admin.user.view", ...permissions],
          }),
        ],
      }),
    ],
  });
}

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
    why_not: null,
    ...overrides,
  };
}

const DMS_GROUP_OPS: usersApi.UserAppRole = {
  app: "dms",
  role_code: "dms.group_operations",
  role_name: "Group operations",
  status: "active",
};

/** Organisation-wide, holding DMS. */
const RAVI = user({ id: "ravi", first_name: "Ravi", last_name: "Kumar", apps: [DMS_GROUP_OPS] });
/** At a dealership, holding DMS there. */
const DEEPA = user({
  id: "deepa",
  first_name: "Deepa",
  last_name: "Nair",
  unit_id: "unit-1",
  unit_name: "Chennai — Guindy",
  apps: [
    {
      app: "dms",
      role_code: "dms.sales_representative",
      role_name: "Sales representative",
      status: "active",
    },
  ],
});
/** DMS switched off. */
const SAM = user({
  id: "sam",
  first_name: "Sam",
  last_name: "Lee",
  apps: [{ ...DMS_GROUP_OPS, status: "disabled" }],
});
/** Invited, holding DMS on the invitation. */
const KIRAN = user({
  id: "kiran",
  first_name: "Kiran",
  last_name: "Bose",
  status: "invited",
  apps: [DMS_GROUP_OPS],
});
const OWNER = user({
  id: "owner",
  first_name: "Anita",
  last_name: "Rao",
  role: "owner",
  apps: [DMS_GROUP_OPS],
  administers: "organisation",
});

const routes = [
  { path: "admin/users", element: <UsersScreen /> },
  { path: "admin/users/:userId", element: <UsersScreen /> },
];

beforeEach(() => {
  vi.clearAllMocks();
  mockFetchMe.mockResolvedValue(adminWith(ALL_THREE));
  mockFetchUsers.mockResolvedValue([RAVI, DEEPA, SAM, KIRAN, OWNER]);
  mockFetchRoles.mockResolvedValue(roleCatalogue());
  mockChangeAppRole.mockResolvedValue(RAVI);
  mockSetAppStatus.mockResolvedValue(RAVI);
  mockUnassignApp.mockResolvedValue(RAVI);
});

async function openApplications(id: string, name: string) {
  renderRoute({ path: `/acme-motors/admin/users/${id}`, children: routes });
  const panel = await screen.findByRole("complementary", { name });
  fireEvent.click(within(panel).getByRole("tab", { name: "Applications" }));
  return panel;
}

function action(panel: HTMLElement, verb: string, target: string) {
  return within(panel).getByRole("button", { name: `${verb} ${target}` });
}

describe("the tile's actions", () => {
  it("are live for an admin holding the three permissions", async () => {
    const panel = await openApplications("ravi", "Ravi Kumar");

    for (const verb of ["Edit", "Disable", "Unassign"]) {
      expect(action(panel, verb, "DMS for Ravi Kumar")).not.toHaveAttribute("aria-disabled");
    }
  });

  it("leave Edit greyed for somebody who may only edit people's details", async () => {
    // `admin.user.update` is Edit user (name, email), not the role in an app.
    mockFetchMe.mockResolvedValue(adminWith(["admin.user.update"]));
    const panel = await openApplications("ravi", "Ravi Kumar");

    expect(action(panel, "Edit", "DMS for Ravi Kumar")).toHaveAttribute("aria-disabled", "true");
  });

  it("are greyed one by one without their permission", async () => {
    mockFetchMe.mockResolvedValue(adminWith(["admin.user.edit_app"]));
    const panel = await openApplications("ravi", "Ravi Kumar");

    expect(action(panel, "Edit", "DMS for Ravi Kumar")).not.toHaveAttribute("aria-disabled");
    expect(action(panel, "Disable", "DMS for Ravi Kumar")).toHaveAttribute("aria-disabled", "true");
    expect(action(panel, "Unassign", "DMS for Ravi Kumar")).toHaveAttribute(
      "aria-disabled",
      "true",
    );
  });

  it.each([
    ["self", "You cannot change your own access. Ask somebody above you."],
    ["peer", "Only somebody above you can change another admin at your territory."],
    ["not_below", "Their role is not below your role."],
    ["more_than_you", "Their role is more than you hold."],
  ] as const)("are greyed, with why, on somebody not under you: %s (2026-12-23)", async (why, words) => {
    mockFetchUsers.mockResolvedValue([{ ...RAVI, why_not: why }]);
    const panel = await openApplications("ravi", "Ravi Kumar");

    for (const verb of ["Edit", "Disable", "Unassign"]) {
      const button = action(panel, verb, "DMS for Ravi Kumar");
      expect(button).toHaveAttribute("aria-disabled", "true");
      expect(button).toHaveAttribute("title", words);
      fireEvent.click(button);
    }
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("leave a switched-off app off when they are not under you", async () => {
    mockFetchUsers.mockResolvedValue([{ ...SAM, why_not: "not_below" }]);
    const panel = await openApplications("sam", "Sam Lee");

    fireEvent.click(action(panel, "Enable", "DMS for Sam Lee"));
    expect(mockSetAppStatus).not.toHaveBeenCalled();
  });

  it("stay greyed on the owner's tiles: they hold every app by rule", async () => {
    const panel = await openApplications("owner", "Anita Rao");

    for (const verb of ["Edit", "Disable", "Unassign"]) {
      expect(action(panel, verb, "DMS for Anita Rao")).toHaveAttribute("aria-disabled", "true");
      expect(action(panel, verb, "Admin panel for Anita Rao")).toHaveAttribute(
        "aria-disabled",
        "true",
      );
    }
  });
});

describe("Edit", () => {
  it("opens on the role they hold and sends the new one", async () => {
    const panel = await openApplications("ravi", "Ravi Kumar");

    fireEvent.click(action(panel, "Edit", "DMS for Ravi Kumar"));
    const dialog = await screen.findByRole("dialog", { name: "Edit DMS" });
    const picker = await within(dialog).findByLabelText("Role in DMS");
    expect(picker).toHaveValue("dms.group_operations");

    // Ravi holds no position yet (given before step 5): one must be chosen.
    const position = await within(dialog).findByLabelText("Position in DMS");
    expect(position).toHaveValue("");
    expect(within(dialog).getByRole("button", { name: "Update" })).toBeDisabled();

    fireEvent.change(picker, { target: { value: "dms.fleet_viewer" } });
    fireEvent.change(position, { target: { value: "p-mgr" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Update" }));

    await waitFor(() => {
      expect(mockChangeAppRole).toHaveBeenCalledWith(
        "acme-motors",
        "ravi",
        "dms",
        "dms.fleet_viewer",
        "p-mgr",
      );
    });
  });

  it("opens on the position they hold", async () => {
    mockFetchUsers.mockResolvedValue([
      {
        ...RAVI,
        apps: [{ ...DMS_GROUP_OPS, position_id: "p-exec", position_name: "Sales Executive" }],
      },
    ]);
    const panel = await openApplications("ravi", "Ravi Kumar");

    fireEvent.click(action(panel, "Edit", "DMS for Ravi Kumar"));
    const dialog = await screen.findByRole("dialog", { name: "Edit DMS" });

    expect(await within(dialog).findByLabelText("Position in DMS")).toHaveValue("p-exec");
  });

  it("offers every DMS role to somebody at a dealership (only app roles)", async () => {
    const panel = await openApplications("deepa", "Deepa Nair");

    fireEvent.click(action(panel, "Edit", "DMS for Deepa Nair"));
    const dialog = await screen.findByRole("dialog", { name: "Edit DMS" });
    const picker = await within(dialog).findByLabelText("Role in DMS");
    const offered = within(picker)
      .getAllByRole("option")
      .map((option) => option.getAttribute("value"));

    expect(offered).toContain("dms.manager");
    expect(offered).toContain("dms.group_operations");
  });

  it("offers only the DMS roles that fit where they work, and keeps the one they hold (R2)", async () => {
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
    mockFetchRoles.mockResolvedValue([
      ...roleCatalogue(),
      custom("dms.custom_shared", "t-root", true),
      custom("dms.custom_org", "t-root", false),
      custom("dms.custom_chennai", "t-chennai", false),
      custom("dms.custom_madurai", "t-madurai", false),
    ]);
    mockFetchUsers.mockResolvedValue([
      {
        ...DEEPA,
        territory: { id: "t-chennai", name: "Chennai" },
        // Holds the organisation's role from before its sharing was switched off.
        apps: [{ app: "dms", role_code: "dms.custom_org", role_name: "Org desk", status: "active" }],
      },
    ]);
    const panel = await openApplications("deepa", "Deepa Nair");

    fireEvent.click(action(panel, "Edit", "DMS for Deepa Nair"));
    const dialog = await screen.findByRole("dialog", { name: "Edit DMS" });
    const picker = await within(dialog).findByLabelText("Role in DMS");
    const offered = within(picker)
      .getAllByRole("option")
      .map((option) => option.getAttribute("value"));

    expect(offered).toEqual(
      expect.arrayContaining([
        "dms.manager",
        "dms.custom_shared",
        "dms.custom_chennai",
        "dms.custom_org",
      ]),
    );
    expect(offered).not.toContain("dms.custom_madurai");
    expect(picker).toHaveValue("dms.custom_org");
  });
});

describe("Disable", () => {
  it("asks first, and Cancel sends nothing", async () => {
    const panel = await openApplications("ravi", "Ravi Kumar");

    fireEvent.click(action(panel, "Disable", "DMS for Ravi Kumar"));
    const dialog = await screen.findByRole("dialog", { name: "Disable DMS for Ravi Kumar" });
    expect(dialog).toHaveTextContent(
      "Are you sure you want to disable the application for this user?",
    );
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(mockSetAppStatus).not.toHaveBeenCalled();
  });

  it("disables on Yes, Disable", async () => {
    const panel = await openApplications("ravi", "Ravi Kumar");

    fireEvent.click(action(panel, "Disable", "DMS for Ravi Kumar"));
    const dialog = await screen.findByRole("dialog", { name: "Disable DMS for Ravi Kumar" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Yes, Disable" }));

    await waitFor(() => {
      expect(mockSetAppStatus).toHaveBeenCalledWith("acme-motors", "ravi", "dms", "disable");
    });
  });

  it("shows a disabled app as Disabled, and Enable switches it back without asking", async () => {
    const panel = await openApplications("sam", "Sam Lee");

    const tiles = within(panel).getByRole("list", { name: "Sam Lee's applications" });
    expect(within(tiles).getByText("Disabled")).toBeInTheDocument();

    fireEvent.click(action(panel, "Enable", "DMS for Sam Lee"));

    await waitFor(() => {
      expect(mockSetAppStatus).toHaveBeenCalledWith("acme-motors", "sam", "dms", "enable");
    });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("is greyed for somebody who has not joined: their apps open nothing yet", async () => {
    const panel = await openApplications("kiran", "Kiran Bose");

    expect(action(panel, "Disable", "DMS for Kiran Bose")).toHaveAttribute("aria-disabled", "true");
    expect(action(panel, "Unassign", "DMS for Kiran Bose")).not.toHaveAttribute("aria-disabled");
  });

  it("shows the server's refusal in the dialog, and stays open", async () => {
    mockSetAppStatus.mockRejectedValue(
      new ApiError({
        type: "about:blank",
        title: "Conflict",
        status: 409,
        detail: "The owner already holds every app.",
        code: "owner_holds_every_app",
        trace_id: "t-1",
      }),
    );
    const panel = await openApplications("ravi", "Ravi Kumar");

    fireEvent.click(action(panel, "Disable", "DMS for Ravi Kumar"));
    const dialog = await screen.findByRole("dialog", { name: "Disable DMS for Ravi Kumar" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Yes, Disable" }));

    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "The owner already holds every app.",
    );
    expect(screen.getByRole("dialog", { name: "Disable DMS for Ravi Kumar" })).toBeInTheDocument();
  });
});

describe("Unassign", () => {
  it("asks first, then removes the app", async () => {
    const panel = await openApplications("ravi", "Ravi Kumar");

    fireEvent.click(action(panel, "Unassign", "DMS for Ravi Kumar"));
    const dialog = await screen.findByRole("dialog", { name: "Unassign DMS for Ravi Kumar" });
    expect(dialog).toHaveTextContent("Are you sure you want to unassign the application?");
    fireEvent.click(within(dialog).getByRole("button", { name: "Yes, Unassign" }));

    await waitFor(() => {
      expect(mockUnassignApp).toHaveBeenCalledWith("acme-motors", "ravi", "dms");
    });
  });
});
