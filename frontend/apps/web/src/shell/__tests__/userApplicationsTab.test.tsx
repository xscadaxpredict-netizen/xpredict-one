/**
 * Admin panel → Users → a person → Applications: a tile per app. NO "+" ANY
 * MORE (the owner, 2026-12-22): apps are given by placing somebody in a
 * territory, so the tab says where to go. Assign applications was this file's
 * subject until then (`assignApps.test.tsx`).
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, within } from "@testing-library/react";

import type * as usersApi from "../admin/api/users";
import { fetchUsers } from "../admin/api/users";
import { fetchRoles } from "../admin/api/roles";
import { UsersScreen } from "../admin/screens/UsersScreen";
import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import { renderRoute } from "./harness";
import { me, ownerMembership, roleCatalogue, adminRoleFor } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

vi.mock("../admin/api/users", async (importOriginal) => ({
  ...(await importOriginal<typeof usersApi>()),
  fetchUsers: vi.fn(),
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
    why_not: null,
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
});

async function openApplications(id: string, name: string) {
  renderRoute({ path: `/acme-motors/admin/users/${id}`, children: routes });
  const panel = await screen.findByRole("complementary", { name });
  fireEvent.click(within(panel).getByRole("tab", { name: "Applications" }));
  return panel;
}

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

describe("there is no + any more", () => {
  it("gives an admin who may give apps no Assign applications button", async () => {
    const panel = await openApplications("asha", "Asha Pillai");

    expect(within(panel).queryByRole("button", { name: /Assign applications/ })).toBeNull();
  });

  it("says where apps are given instead", async () => {
    const panel = await openApplications("ravi", "Ravi Kumar");

    expect(within(panel).getByText(/Territory Management → a territory → People → Assign users/))
      .toBeInTheDocument();
  });

  it("says nothing of the kind on the owner's panel: they hold every app by rule", async () => {
    const panel = await openApplications("owner", "Anita Rao");

    expect(within(panel).queryByText(/Territory Management/)).toBeNull();
  });
});
