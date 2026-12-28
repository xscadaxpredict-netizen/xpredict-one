/**
 * DMS settings -> Users & Roles -> ROLES (2026-11-28, "like the Admin panel"):
 * the list, a role's side panel, New Role and Edit Role on their own page with
 * the shared grid, Delete. The server's rules are tested in the backend
 * (`test_dms_roles.py`); these test the screens.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { ApiError } from "@xpredict/api-client";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import {
  createAppRole,
  deleteAppRole,
  fetchAppRoleBuilder,
  fetchAppRoles,
  moveAppRole,
  updateAppRole,
  type AppRole,
  type AppRoleBuilder,
} from "../../shared/app-settings/roles";
import type * as rolesApi from "../../shared/app-settings/roles";
import {
  fetchAppUsers,
  fetchInviteTerritories,
  type AppUser,
} from "../../shared/app-settings/api";
import type * as settingsApi from "../../shared/app-settings/api";
import DmsSettingsRoutes from "../../products/dms/app-settings/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

vi.mock("../../shared/app-settings/roles", async (importOriginal) => ({
  ...(await importOriginal<typeof rolesApi>()),
  fetchAppRoles: vi.fn(),
  fetchAppRoleBuilder: vi.fn(),
  createAppRole: vi.fn(),
  updateAppRole: vi.fn(),
  deleteAppRole: vi.fn(),
  moveAppRole: vi.fn(),
}));

vi.mock("../../shared/app-settings/api", async (importOriginal) => ({
  ...(await importOriginal<typeof settingsApi>()),
  fetchAppUsers: vi.fn(),
  fetchInviteTerritories: vi.fn(),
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

function role(overrides: Partial<AppRole>): AppRole {
  return {
    code: "x",
    name: "",
    summary: "",
    built_in: true,
    users: 0,
    modified_by: null,
    territory_id: null,
    territory_name: null,
    shared: false,
    editable: true,
    order: 2,
    grantable: true,
    below_yours: true,
    can_move_up: false,
    can_move_down: false,
    ...overrides,
  };
}

const FIELD_SALES = role({
  code: "dms.custom_abc",
  name: "Field Sales",
  summary: "Enquiries and quotes",
  built_in: false,
  users: 1,
  modified_by: "Gajanan H",
});

const ROLES: AppRole[] = [
  role({ code: "owner", order: null, grantable: false, below_yours: false, name: "Owner", summary: "Every permission, by rule.", users: 1 }),
  role({ code: "dms.manager", name: "Manager", summary: "Everything at this dealer", users: 2 }),
  FIELD_SALES,
];

function action(row: string, code: string, name: string, kind: "basic" | "special" = "basic") {
  return { code, name, kind, permission: `dms.${row}.${code}` };
}

const BUILDER: AppRoleBuilder = {
  modules: [
    {
      code: "sales",
      name: "Sales",
      rows: [
        {
          code: "enquiry",
          name: "Enquiries",
          actions: [
            action("enquiry", "view", "View"),
            action("enquiry", "create", "Create"),
            action("enquiry", "add_followup", "Add follow-up", "special"),
          ],
        },
        {
          code: "quotation",
          name: "Quotations",
          actions: [action("quotation", "view", "View"), action("quotation", "update", "Update")],
        },
      ],
    },
  ],
  templates: [
    { code: "dms.manager", name: "Manager", permissions: ["dms.enquiry.view", "dms.quotation.view"] },
    { code: "dms.custom_abc", name: "Field Sales", permissions: ["dms.enquiry.view"] },
  ],
};

const screens = [{ path: "dms/settings/*", element: <DmsSettingsRoutes /> }];
const PAGE = "/acme-motors/dms/settings/roles";

beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
    this.removeAttribute("open");
    this.dispatchEvent(new Event("close"));
  };
  vi.clearAllMocks();
  window.localStorage.clear();
  useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
  vi.mocked(fetchMe).mockResolvedValue(me({ memberships: [ownerMembership()] }));
  vi.mocked(fetchAppRoles).mockResolvedValue(ROLES);
  vi.mocked(fetchAppRoleBuilder).mockResolvedValue(BUILDER);
  vi.mocked(fetchAppUsers).mockResolvedValue([]);
  // DMS's territories: the root (kind "organisation") and one dealer (R2).
  vi.mocked(fetchInviteTerritories).mockResolvedValue({
    required: false,
    territories: [
      { id: "t-org", name: "Acme Motors", kind: "organisation", depth: 0 },
      { id: "t-north", name: "North", kind: "dealer", depth: 1 },
    ],
  });
});

async function menuOf(name: string) {
  fireEvent.keyDown(screen.getByRole("button", { name: `More actions for ${name}` }), {
    key: "Enter",
  });
  const menu = await screen.findByRole("menu");
  return within(menu)
    .getAllByRole("menuitem")
    .map((item) => item.textContent);
}

describe("the list", () => {
  it("lists the Owner, the built-in roles and the organisation's own", async () => {
    renderRoute({ path: PAGE, children: screens });

    const table = await screen.findByRole("table");
    expect(within(table).getAllByRole("rowheader").map((cell) => cell.textContent)).toEqual([
      expect.stringContaining("Owner"),
      expect.stringContaining("Manager"),
      expect.stringContaining("Field Sales"),
    ]);
    expect(screen.getByText("Gajanan H")).toBeInTheDocument();
  });

  it("filters to the organisation's own roles", async () => {
    renderRoute({ path: PAGE, children: screens });
    await screen.findByRole("table");

    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "custom" } });

    expect(within(screen.getByRole("table")).getAllByRole("rowheader")).toHaveLength(1);
  });

  it("gives a custom role a ⋮ and a built-in none", async () => {
    renderRoute({ path: PAGE, children: screens });
    await screen.findByRole("table");

    expect(await menuOf("Field Sales")).toEqual([
      "Edit Role",
      "Move up",
      "Move down",
      "Delete Role",
    ]);
    expect(screen.queryByRole("button", { name: "More actions for Manager" })).not.toBeInTheDocument();
  });
});

describe("a role's panel", () => {
  it("shows what the role holds, page by page", async () => {
    renderRoute({ path: `${PAGE}/dms.custom_abc`, children: screens });

    const enquiries = await screen.findByRole("list", { name: "Enquiries permissions" });
    expect(within(enquiries).getByLabelText("View: held")).toBeInTheDocument();
    expect(within(enquiries).getByLabelText("Create: not held")).toBeInTheDocument();
  });

  it("refuses Delete while somebody holds it, and says why", async () => {
    vi.mocked(deleteAppRole).mockRejectedValue(
      new ApiError({
        type: "about:blank",
        title: "Conflict",
        status: 409,
        detail: "Field Sales is held by 1 person. Take the role away from them first.",
        code: "role_in_use",
        trace_id: "",
      }),
    );
    renderRoute({ path: PAGE, children: screens });
    await screen.findByRole("table");

    fireEvent.keyDown(screen.getByRole("button", { name: "More actions for Field Sales" }), {
      key: "Enter",
    });
    fireEvent.click(within(await screen.findByRole("menu")).getByRole("menuitem", { name: "Delete Role" }));
    fireEvent.click(await screen.findByRole("button", { name: "Delete" }));

    expect(await screen.findByText(/held by 1 person/)).toBeInTheDocument();
  });
});

describe("New Role and Edit Role", () => {
  it("ticks View with any action and saves the role", async () => {
    vi.mocked(createAppRole).mockResolvedValue(FIELD_SALES);
    const { router } = renderRoute({ path: `${PAGE}/new`, children: screens });
    await screen.findByLabelText(/Role name/);

    fireEvent.change(screen.getByLabelText(/Role name/), { target: { value: "Field Sales 2" } });
    fireEvent.click(screen.getByRole("checkbox", { name: "Create Enquiries" }));
    expect(screen.getByRole("checkbox", { name: "View Enquiries" })).toBeChecked();
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() =>
      expect(createAppRole).toHaveBeenCalledWith("acme-motors", "dms", {
        name: "Field Sales 2",
        description: "",
        permissions: ["dms.enquiry.create", "dms.enquiry.view"],
        // The owner's role goes to the organisation, unshared unless ticked (R2).
        shared: false,
      }),
    );
    await waitFor(() => expect(router.state.location.pathname).toBe(PAGE));
  });

  it("copies permissions from another role", async () => {
    renderRoute({ path: `${PAGE}/new`, children: screens });
    await screen.findByLabelText(/Role name/);

    fireEvent.change(screen.getByLabelText("Copy permissions from"), {
      target: { value: "dms.manager" },
    });

    expect(screen.getByRole("checkbox", { name: "View Enquiries" })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: "View Quotations" })).toBeChecked();
  });

  it("opens Edit Role filled in, and saves over the role", async () => {
    vi.mocked(updateAppRole).mockResolvedValue(FIELD_SALES);
    renderRoute({ path: `${PAGE}/dms.custom_abc/edit`, children: screens });

    expect(await screen.findByLabelText(/Role name/)).toHaveValue("Field Sales");
    expect(screen.getByRole("checkbox", { name: "View Enquiries" })).toBeChecked();
    expect(screen.queryByLabelText("Copy permissions from")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() =>
      expect(updateAppRole).toHaveBeenCalledWith("acme-motors", "dms", "dms.custom_abc", {
        name: "Field Sales",
        description: "Enquiries and quotes",
        permissions: ["dms.enquiry.view"],
      }),
    );
  });

  it("says a built-in role cannot be changed", async () => {
    renderRoute({ path: `${PAGE}/dms.manager/edit`, children: screens });

    expect(await screen.findByText("Built-in roles cannot be changed.")).toBeInTheDocument();
  });

  it("asks for a name before sending anything", async () => {
    renderRoute({ path: `${PAGE}/new`, children: screens });
    await screen.findByLabelText(/Role name/);

    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findByText("Enter a role name.")).toBeInTheDocument();
    expect(createAppRole).not.toHaveBeenCalled();
  });
});

describe("roles belong to a territory (R2)", () => {
  const ORG_SHARED = role({
    code: "dms.custom_shared",
    name: "Desk",
    built_in: false,
    territory_id: "t-org",
    territory_name: "Acme Motors",
    shared: true,
  });
  const NORTH_ROLE = role({
    code: "dms.custom_north",
    name: "North Lead",
    built_in: false,
    territory_id: "t-north",
    territory_name: "North",
  });

  it("shows the owner whose each role is, and which are shared", async () => {
    vi.mocked(fetchAppRoles).mockResolvedValue([...ROLES, ORG_SHARED, NORTH_ROLE]);
    renderRoute({ path: PAGE, children: screens });

    const table = await screen.findByRole("table");
    expect(within(table).getByRole("columnheader", { name: "Business" })).toBeInTheDocument();
    const north = within(table).getByRole("row", { name: /North Lead/ });
    expect(within(north).getByText("North")).toBeInTheDocument();
    const desk = within(table).getByRole("row", { name: /Desk/ });
    expect(within(desk).getByText("Shared")).toBeInTheDocument();
    expect(within(desk).getByText("Acme Motors")).toBeInTheDocument();
  });

  it("gives a shared role seen from a territory no ⋮, and says it can be given, not changed", async () => {
    vi.mocked(fetchAppRoles).mockResolvedValue([...ROLES, { ...ORG_SHARED, editable: false }]);
    renderRoute({ path: `${PAGE}/dms.custom_shared`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "Desk" }).catch(() =>
      screen.findByLabelText("Desk"),
    );
    expect(screen.queryByRole("button", { name: "More actions for Desk" })).not.toBeInTheDocument();
    expect(panel).toHaveTextContent("Shared by the organisation: you can give it, not change it");
  });

  it("lets the owner build a role for a territory -- never shared there", async () => {
    vi.mocked(createAppRole).mockResolvedValue(NORTH_ROLE);
    renderRoute({ path: `${PAGE}/new`, children: screens });
    await screen.findByRole("option", { name: "North (Dealer)" });

    fireEvent.change(screen.getByLabelText(/Role name/), { target: { value: "North Lead" } });
    fireEvent.click(screen.getByRole("checkbox", { name: "View Enquiries" }));
    expect(screen.getByRole("checkbox", { name: /Shared with every business/ })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Business"), { target: { value: "t-north" } });
    expect(
      screen.queryByRole("checkbox", { name: /Shared with every business/ }),
    ).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() =>
      expect(createAppRole).toHaveBeenCalledWith("acme-motors", "dms", {
        name: "North Lead",
        description: "",
        permissions: ["dms.enquiry.view"],
        territory: "t-north",
      }),
    );
  });

  it("shares an organisation role with every territory when ticked", async () => {
    vi.mocked(createAppRole).mockResolvedValue(ORG_SHARED);
    renderRoute({ path: `${PAGE}/new`, children: screens });
    await screen.findByRole("option", { name: "North (Dealer)" });

    fireEvent.change(screen.getByLabelText(/Role name/), { target: { value: "Desk" } });
    fireEvent.click(screen.getByRole("checkbox", { name: "View Enquiries" }));
    fireEvent.click(screen.getByRole("checkbox", { name: /Shared with every business/ }));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() =>
      expect(createAppRole).toHaveBeenCalledWith("acme-motors", "dms", {
        name: "Desk",
        description: "",
        permissions: ["dms.enquiry.view"],
        shared: true,
      }),
    );
  });

  it("shows a role's territory read only on Edit, and sends no territory", async () => {
    vi.mocked(fetchAppRoles).mockResolvedValue([...ROLES, NORTH_ROLE]);
    vi.mocked(fetchAppRoleBuilder).mockResolvedValue({
      ...BUILDER,
      templates: [
        ...BUILDER.templates,
        { code: "dms.custom_north", name: "North Lead", permissions: ["dms.enquiry.view"] },
      ],
    });
    vi.mocked(updateAppRole).mockResolvedValue(NORTH_ROLE);
    renderRoute({ path: `${PAGE}/dms.custom_north/edit`, children: screens });
    await screen.findByDisplayValue("North Lead");

    expect(screen.queryByRole("combobox", { name: "Business" })).not.toBeInTheDocument();
    expect(screen.getByText("North")).toBeInTheDocument();
    expect(
      screen.queryByRole("checkbox", { name: /Shared with every business/ }),
    ).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() =>
      expect(updateAppRole).toHaveBeenCalledWith("acme-motors", "dms", "dms.custom_north", {
        name: "North Lead",
        description: "",
        permissions: ["dms.enquiry.view"],
      }),
    );
  });
});

describe("the order (the owner, 2026-12-23)", () => {
  const DESK = role({ code: "dms.custom_desk", name: "Desk", built_in: false, order: 3, can_move_up: true });
  const owner = ROLES[0]!;
  const admin = { ...ROLES[1]!, order: 1 };

  it("numbers the roles, highest first, and says what the order means", async () => {
    vi.mocked(fetchAppRoles).mockResolvedValue([owner, admin, FIELD_SALES, DESK]);
    renderRoute({ path: PAGE, children: screens });
    await screen.findByRole("table");

    const places = screen
      .getAllByRole("row")
      .slice(1)
      .map((row) => within(row).getAllByRole("cell")[0]?.textContent);
    expect(places).toEqual(["—", "1", "2", "3"]);
    expect(
      screen.getByText("Highest first. People give only roles below their own."),
    ).toBeInTheDocument();
  });

  it("Move up sends the role up, and the list is read again", async () => {
    vi.mocked(fetchAppRoles).mockResolvedValue([owner, admin, FIELD_SALES, DESK]);
    vi.mocked(moveAppRole).mockResolvedValue([]);
    renderRoute({ path: PAGE, children: screens });
    await screen.findByRole("table");
    await menuOf("Desk");
    // Last in the list: nowhere lower to go.
    expect(screen.getByRole("menuitem", { name: "Move down" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );

    vi.mocked(fetchAppRoles).mockResolvedValue([owner, admin, DESK, FIELD_SALES]);
    fireEvent.click(screen.getByRole("menuitem", { name: "Move up" }));

    await waitFor(() =>
      expect(moveAppRole).toHaveBeenCalledWith("acme-motors", "dms", "dms.custom_desk", "up"),
    );
    await waitFor(() =>
      expect(
        screen.getAllByRole("rowheader").map((cell) => within(cell).getByRole("link").textContent),
      ).toEqual(["Owner", "Manager", "Desk", "Field Sales"]),
    );
  });

  it("says why when a role could not be moved", async () => {
    vi.mocked(fetchAppRoles).mockResolvedValue([owner, admin, FIELD_SALES, DESK]);
    vi.mocked(moveAppRole).mockRejectedValue(
      new ApiError({
        type: "about:blank",
        title: "Forbidden",
        status: 403,
        detail: "A role cannot move above your own.",
        code: "role_not_below_yours",
        trace_id: "t-1",
      }),
    );
    renderRoute({ path: PAGE, children: screens });
    await screen.findByRole("table");
    await menuOf("Desk");

    fireEvent.click(screen.getByRole("menuitem", { name: "Move up" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("A role cannot move above your own.");
  });

  it("will not edit a role that is not yours to change, even by its address", async () => {
    vi.mocked(fetchAppRoles).mockResolvedValue([owner, { ...FIELD_SALES, editable: false }]);
    renderRoute({ path: `${PAGE}/dms.custom_abc/edit`, children: screens });

    expect(await screen.findByText("This role is not yours to change.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
  });
});

describe("who holds a role, when some work where you do not see", () => {
  // Own business + ticks (the owner, 2026-12-28): the role counts everybody
  // holding it, the Users page lists only the people of the businesses you see.
  const ASHA = {
    id: "u1",
    first_name: "Asha",
    last_name: "Rao",
    email: "asha@acme.test",
    is_owner: false,
    role: { code: "dms.manager", name: "Manager" },
  } as AppUser;

  async function usersOf(code: string) {
    renderRoute({ path: `${PAGE}/${code}`, children: screens });
    fireEvent.click(await screen.findByRole("tab", { name: "Users" }));
    return screen.findByRole("tabpanel");
  }

  it("names those you see and says how many you do not", async () => {
    vi.mocked(fetchAppUsers).mockResolvedValue([ASHA]);
    const tab = await usersOf("dms.manager"); // two hold it
    expect(await within(tab).findByText("Asha Rao")).toBeInTheDocument();
    expect(
      within(tab).getByText("1 person with this role works in a business you do not see."),
    ).toBeInTheDocument();
  });

  it("never says nobody holds it when somebody does", async () => {
    const tab = await usersOf("dms.manager");
    expect(
      await within(tab).findByText("2 people with this role work in businesses you do not see."),
    ).toBeInTheDocument();
    expect(within(tab).queryByText(/Nobody has this role yet/)).not.toBeInTheDocument();
  });

  it("adds nothing when you see them all", async () => {
    vi.mocked(fetchAppUsers).mockResolvedValue([
      ASHA,
      { ...ASHA, id: "u2", first_name: "Ravi", email: "ravi@acme.test" },
    ]);
    const tab = await usersOf("dms.manager");
    expect(await within(tab).findByText("2 users")).toBeInTheDocument();
    expect(within(tab).queryByText(/you do not see/)).not.toBeInTheDocument();
  });
});
