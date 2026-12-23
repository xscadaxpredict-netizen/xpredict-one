/**
 * Applications -> an app -> ⋮ -> Assign users WAS here (the owner,
 * 2026-11-20) and is GONE (the owner, 2026-12-22, reversing C87): apps are
 * given by placing somebody in a territory. It was the ⋮'s only item, so the
 * row and the side panel have no ⋮ at all now.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import AdminRoutes from "../admin/routes";
import {
  fetchApplicationMembers,
  fetchApplications,
  type Application,
} from "../admin/api/applications";
import type * as usersApi from "../admin/api/users";
import { fetchUsers } from "../admin/api/users";
import { fetchRoles } from "../admin/api/roles";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { me, ownerMembership, roleCatalogue, adminRoleFor } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

vi.mock("../admin/api/applications", () => ({
  fetchApplications: vi.fn(),
  fetchApplicationMembers: vi.fn(),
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
    why_not: null,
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
});

describe("Assign users is gone from Applications", () => {
  it("leaves the list's rows with no ⋮", async () => {
    renderRoute({ path: "/acme-motors/admin/applications", children: withAdmin });
    await screen.findByRole("table");

    expect(screen.queryByRole("button", { name: /More actions for/ })).toBeNull();
    expect(screen.queryByText("Assign users")).toBeNull();
  });

  it("leaves the side panel with no ⋮", async () => {
    renderRoute({ path: "/acme-motors/admin/applications/dms", children: withAdmin });
    const panel = await screen.findByRole("complementary", { name: "DMS" });

    expect(within(panel).queryByRole("button", { name: "More actions for DMS" })).toBeNull();
  });
});
