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
  createDmsRole,
  deleteDmsRole,
  fetchDmsRoleBuilder,
  fetchDmsRoles,
  updateDmsRole,
  type DmsRole,
  type DmsRoleBuilder,
} from "../../products/dms/app-settings/roles";
import type * as rolesApi from "../../products/dms/app-settings/roles";
import { fetchDmsUsers } from "../../products/dms/app-settings/api";
import type * as settingsApi from "../../products/dms/app-settings/api";
import DmsSettingsRoutes from "../../products/dms/app-settings/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

vi.mock("../../products/dms/app-settings/roles", async (importOriginal) => ({
  ...(await importOriginal<typeof rolesApi>()),
  fetchDmsRoles: vi.fn(),
  fetchDmsRoleBuilder: vi.fn(),
  createDmsRole: vi.fn(),
  updateDmsRole: vi.fn(),
  deleteDmsRole: vi.fn(),
}));

vi.mock("../../products/dms/app-settings/api", async (importOriginal) => ({
  ...(await importOriginal<typeof settingsApi>()),
  fetchDmsUsers: vi.fn(),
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

function role(overrides: Partial<DmsRole>): DmsRole {
  return { code: "x", name: "", summary: "", built_in: true, users: 0, modified_by: null, ...overrides };
}

const FIELD_SALES = role({
  code: "dms.custom_abc",
  name: "Field Sales",
  summary: "Enquiries and quotes",
  built_in: false,
  users: 1,
  modified_by: "Gajanan H",
});

const ROLES: DmsRole[] = [
  role({ code: "owner", name: "Owner", summary: "Every permission, by rule.", users: 1 }),
  role({ code: "dms.manager", name: "Manager", summary: "Everything at this dealer", users: 2 }),
  FIELD_SALES,
];

function action(row: string, code: string, name: string, kind: "basic" | "special" = "basic") {
  return { code, name, kind, permission: `dms.${row}.${code}` };
}

const BUILDER: DmsRoleBuilder = {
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
  vi.mocked(fetchDmsRoles).mockResolvedValue(ROLES);
  vi.mocked(fetchDmsRoleBuilder).mockResolvedValue(BUILDER);
  vi.mocked(fetchDmsUsers).mockResolvedValue([]);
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

    expect(await menuOf("Field Sales")).toEqual(["Edit Role", "Delete Role"]);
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
    vi.mocked(deleteDmsRole).mockRejectedValue(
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
    vi.mocked(createDmsRole).mockResolvedValue(FIELD_SALES);
    const { router } = renderRoute({ path: `${PAGE}/new`, children: screens });
    await screen.findByLabelText(/Role name/);

    fireEvent.change(screen.getByLabelText(/Role name/), { target: { value: "Field Sales 2" } });
    fireEvent.click(screen.getByRole("checkbox", { name: "Create Enquiries" }));
    expect(screen.getByRole("checkbox", { name: "View Enquiries" })).toBeChecked();
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() =>
      expect(createDmsRole).toHaveBeenCalledWith("acme-motors", {
        name: "Field Sales 2",
        description: "",
        permissions: ["dms.enquiry.create", "dms.enquiry.view"],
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
    vi.mocked(updateDmsRole).mockResolvedValue(FIELD_SALES);
    renderRoute({ path: `${PAGE}/dms.custom_abc/edit`, children: screens });

    expect(await screen.findByLabelText(/Role name/)).toHaveValue("Field Sales");
    expect(screen.getByRole("checkbox", { name: "View Enquiries" })).toBeChecked();
    expect(screen.queryByLabelText("Copy permissions from")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() =>
      expect(updateDmsRole).toHaveBeenCalledWith("acme-motors", "dms.custom_abc", {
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
    expect(createDmsRole).not.toHaveBeenCalled();
  });
});
