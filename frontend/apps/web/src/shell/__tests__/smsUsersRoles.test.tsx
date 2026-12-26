/**
 * SMS'S OWN USERS & ROLES (the owner, 2026-12-24). SMS's gear opened DMS's
 * people and roles: a role changed "in SMS" changed DMS. The screens are one set
 * for both apps, and DMS's tests (`dmsUsers`, `dmsRoles`) cover how they work;
 * here, that in SMS every address, permission and word is SMS's -- and that no
 * other app lists pages it does not have.
 */

import type { ReactElement } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { request } from "@xpredict/api-client";
import type * as apiClient from "@xpredict/api-client";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type { AppKey } from "../api/auth";
import type * as territoriesApi from "../../../../../packages/api-client/src/territories/api";
import { APP_CATALOG } from "../navigation";
import DmsSettingsRoutes from "../../products/dms/app-settings/routes";
import SmsRoutes from "../../products/sms/routes";
import { renderRoute } from "./harness";
import {
  appAccess,
  DMS_TREE,
  DMS_TREE_PERMISSIONS,
  me,
  ownerMembership,
  smsAccessWith,
  smsOwnerMembership,
} from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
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

const RAVI = {
  id: "ravi",
  first_name: "Ravi",
  last_name: "Kumar",
  email: "ravi@acme.example",
  is_owner: false,
  role: { code: "sms.custom_tech", name: "Technician" },
  territories: ["Guindy"],
  places: [{ id: "t-guindy", name: "Guindy" }],
  can_see: [],
  status: "active",
  access_status: "active",
  position: { id: "p-tech", name: "Engineer" },
  below_yours: true,
  is_you: false,
};

const TECHNICIAN = {
  code: "sms.custom_tech",
  name: "Technician",
  summary: "Visits and reports",
  built_in: false,
  users: 1,
  modified_by: "Gajanan H",
  territory_id: "root",
  territory_name: "Acme Motors",
  shared: true,
  editable: true,
  order: 2,
  grantable: true,
  below_yours: true,
  can_move_up: false,
  can_move_down: false,
};

const BUILDER = {
  modules: [
    {
      code: "services",
      name: "Services",
      rows: [
        {
          code: "request",
          name: "Requests",
          actions: [
            { code: "view", name: "View", kind: "basic", permission: "sms.request.view" },
            { code: "create", name: "Create", kind: "basic", permission: "sms.request.create" },
          ],
        },
      ],
    },
  ],
  templates: [{ code: "sms.custom_tech", name: "Technician", permissions: ["sms.request.view"] }],
};

/** What SMS's settings answer, by the end of the address. */
const ANSWERS: Record<string, unknown> = {
  "users/": [RAVI],
  "users/ravi/roles/": [{ ...TECHNICIAN }],
  "roles/": [TECHNICIAN],
  "role-builder/": BUILDER,
  "invite-roles/": [TECHNICIAN],
  "invite-territories/": {
    required: false,
    territories: [{ id: "root", name: "Acme Motors", kind: "organisation", depth: 0 }],
  },
  "position-choices/": [{ id: "p-tech", name: "Engineer", reports_to: "Owner" }],
};
const SETTINGS = "/api/v1/orgs/acme-motors/sms/settings/";

vi.mock("@xpredict/api-client", async (importOriginal) => ({
  ...(await importOriginal<typeof apiClient>()),
  request: vi.fn(),
}));

const place = (id: string, name: string, parent: string | null, ...apps: string[]) => ({
  id,
  name,
  parent_id: parent,
  kind: parent === null ? "organisation" : "branch",
  is_root: parent === null,
  status: "active",
  code: null,
  people_count: 0,
  apps: apps.map((code) => ({ code, name: code.toUpperCase() })),
});

vi.mock("../../../../../packages/api-client/src/territories/api", async (importOriginal) => ({
  ...(await importOriginal<typeof territoriesApi>()),
  fetchTerritories: vi.fn(() =>
    Promise.resolve([
      place("root", "Acme Motors", null, "dms", "sms"),
      { ...place("t-guindy", "Guindy", "root", "dms", "sms"), kind: "dealer" },
      place("t-adyar", "Adyar", "t-guindy", "dms", "sms"),
      place("t-velachery", "Velachery", "t-guindy", "dms"),
    ]),
  ),
}));

const screens = [{ path: "sms/*", element: <SmsRoutes /> }];

function open(path: string) {
  window.history.replaceState({}, "", `/acme-motors/sms/settings/${path}`);
  return renderRoute({ path: `/acme-motors/sms/settings/${path}`, children: screens });
}

/** Everything in DMS, and only these permissions in SMS. */
function signedInWith(...permissions: string[]) {
  vi.mocked(fetchMe).mockResolvedValue(
    me({
      memberships: [
        {
          ...ownerMembership(),
          role: "member",
          apps: [
            appAccess("dms", { modules: DMS_TREE, permissions: DMS_TREE_PERMISSIONS }),
            smsAccessWith(...permissions),
          ],
        },
      ],
    }),
  );
}

/** The calls made to the server, as "METHOD address". */
const calls = () =>
  vi.mocked(request).mock.calls.map(([url, init]) => `${init?.method ?? "GET"} ${url}`);

beforeEach(() => {
  vi.mocked(fetchMe).mockResolvedValue(me({ memberships: [smsOwnerMembership()] }));
  vi.mocked(request).mockReset();
  vi.mocked(request).mockImplementation((url: string, init?: RequestInit) => {
    const tail = url.startsWith(SETTINGS) ? url.slice(SETTINGS.length) : null;
    if (tail === null) return Promise.reject(new Error(`Not SMS's settings: ${url}`));
    if (init?.method === undefined || init.method === "GET") {
      return Promise.resolve(ANSWERS[tail]);
    }
    return Promise.resolve(tail.startsWith("roles/") ? TECHNICIAN : RAVI);
  });
});
afterEach(() => window.history.replaceState({}, "", "/"));

describe("SMS settings -> Users", () => {
  it("lists SMS's people, from SMS", async () => {
    open("users");

    const row = await screen.findByRole("row", { name: /Ravi Kumar/ });
    expect(within(row).getByText("Technician")).toBeInTheDocument();
    expect(calls()).toEqual([`GET ${SETTINGS}users/`]);
  });

  it("adds somebody to SMS", async () => {
    open("users");
    fireEvent.click(await screen.findByRole("button", { name: /Add User/ }));
    const dialog = await screen.findByRole("dialog", { name: "Add user" });
    const role = within(dialog).getByLabelText("Role in SMS");
    await within(role).findByRole("option", { name: "Technician" });
    const position = await within(dialog).findByLabelText("Position in SMS");
    await within(dialog).findByRole("option", { name: "Engineer" });

    fireEvent.change(within(dialog).getByLabelText("First name"), { target: { value: "Priya" } });
    fireEvent.change(within(dialog).getByLabelText("Last name"), { target: { value: "K" } });
    fireEvent.change(within(dialog).getByLabelText("Email"), { target: { value: "p@acme.example" } });
    fireEvent.change(role, { target: { value: "sms.custom_tech" } });
    fireEvent.change(position, { target: { value: "p-tech" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Add user" }));

    await waitFor(() => expect(calls()).toContain(`POST ${SETTINGS}users/`));
    expect(calls().filter((call) => !call.includes("/sms/settings/"))).toEqual([]);
  });

  it("edits their SMS role and what they see where SMS runs", async () => {
    open("users");
    await menu("Ravi Kumar", "Edit");
    const dialog = await screen.findByRole("dialog", { name: "Edit user" });

    expect(await within(dialog).findByLabelText("Role in SMS")).toHaveValue("sms.custom_tech");
    const sees = await within(dialog).findByRole("list", { name: "Can see records of" });
    expect(within(sees).getByRole("checkbox", { name: /Adyar/ })).toBeEnabled();
    expect(within(sees).getByRole("checkbox", { name: /Velachery/ })).toBeDisabled();
    expect(within(sees).getByText(/doesn't run SMS/)).toBeInTheDocument();

    fireEvent.click(within(sees).getByRole("checkbox", { name: /Adyar/ }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(calls()).toContain(`PUT ${SETTINGS}users/ravi/`));
  });

  it("removes them from SMS, saying SMS", async () => {
    open("users");
    await menu("Ravi Kumar", "Delete");
    const dialog = await screen.findByRole("dialog", { name: "Remove Ravi Kumar from SMS?" });
    expect(dialog).not.toHaveTextContent("DMS");
    fireEvent.click(within(dialog).getByRole("button", { name: "Remove from SMS" }));
    await waitFor(() => expect(calls()).toContain(`DELETE ${SETTINGS}users/ravi/`));
  });

  it("asks their SMS role what they may do, whatever they may in DMS", async () => {
    signedInWith("sms.user.view");
    open("users");
    expect(await screen.findByRole("button", { name: /Add User/ })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    fireEvent.keyDown(await screen.findByRole("button", { name: "More actions for Ravi Kumar" }), {
      key: "Enter",
    });
    for (const item of await screen.findAllByRole("menuitem")) {
      expect(item).toHaveAttribute("data-disabled");
    }
  });
});

describe("SMS settings -> Roles", () => {
  it("lists SMS's roles, from SMS", async () => {
    open("roles");
    expect(await screen.findByRole("link", { name: "Technician" })).toHaveAttribute(
      "href",
      "/acme-motors/sms/settings/roles/sms.custom_tech",
    );
    expect(calls()).toEqual([`GET ${SETTINGS}roles/`]);
  });

  it("builds one from SMS's pages", async () => {
    open("roles/new");
    const name = await screen.findByLabelText(/Role name/);
    expect(name).toHaveAttribute("placeholder", "e.g. Technician");
    fireEvent.change(name, { target: { value: "Desk" } });
    fireEvent.click(screen.getByRole("checkbox", { name: /Create.*Requests|Requests.*Create/ }));
    // Every page of SMS can be given: nothing is "not yet".
    expect(screen.queryByText(/once they are rebuilt/)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(calls()).toContain(`POST ${SETTINGS}roles/`));
    const [, init] = vi.mocked(request).mock.calls.find(([, i]) => i?.method === "POST")!;
    const sent = JSON.parse(init!.body as string) as { name: string; permissions: string[] };
    expect(sent.name).toBe("Desk");
    expect(sent.permissions.sort()).toEqual(["sms.request.create", "sms.request.view"]);
  });

  it("asks their SMS role before building one, whatever they may in DMS", async () => {
    signedInWith("sms.role.view");
    open("roles");
    expect(await screen.findByRole("button", { name: /New Role/ })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
  });

  it.each(["roles", "roles/new", "roles/sms.custom_tech", "roles/sms.custom_tech/edit"])(
    "%s is not there for somebody whose SMS role does not open Roles",
    async (path) => {
      signedInWith("sms.user.view");
      open(path);
      expect(await screen.findByRole("heading", { name: /not found/i })).toBeInTheDocument();
      expect(request).not.toHaveBeenCalled();
    },
  );
});

async function menu(person: string, action: string) {
  fireEvent.keyDown(await screen.findByRole("button", { name: `More actions for ${person}` }), {
    key: "Enter",
  });
  fireEvent.click(within(await screen.findByRole("menu")).getByRole("menuitem", { name: action }));
}

describe("going from one app's settings to the other's", () => {
  it("asks each for its own: DMS's people are never shown as SMS's", async () => {
    const DMS_SETTINGS = SETTINGS.replace("/sms/", "/dms/");
    vi.mocked(request).mockImplementation((url: string) =>
      Promise.resolve(
        url === `${DMS_SETTINGS}users/`
          ? [{ ...RAVI, id: "meena", first_name: "Meena" }]
          : ANSWERS[url.slice(SETTINGS.length)],
      ),
    );
    const { router } = renderRoute({
      path: "/acme-motors/dms/settings/users",
      children: [{ path: "dms/settings/*", element: <DmsSettingsRoutes /> }, ...screens],
    });
    await screen.findByRole("row", { name: /Meena Kumar/ });

    await act(() => router.navigate("/acme-motors/sms/settings/users"));

    expect(await screen.findByRole("row", { name: /Ravi Kumar/ })).toBeInTheDocument();
    expect(screen.queryByRole("row", { name: /Meena Kumar/ })).not.toBeInTheDocument();
    expect(calls()).toEqual([`GET ${DMS_SETTINGS}users/`, `GET ${SETTINGS}users/`]);
  });
});

describe("the other apps", () => {
  it("only DMS and SMS list Users and Roles, each behind its own permission", () => {
    const listed = APP_CATALOG.flatMap((app) =>
      (app.settings ?? [])
        .flatMap((group) => group.items)
        .filter((item) => ["users", "roles"].includes(item.path))
        .map((item) => [app.key, item.path, item.permission ?? item.section]),
    );
    expect(listed).toEqual([
      ["dms", "users", "dms.user.view"],
      ["dms", "roles", "dms.role.view"],
      ["sms", "users", "user"],
      ["sms", "roles", "role"],
    ]);
  });

  const others: [AppKey, () => Promise<{ default: () => ReactElement }>][] = [
    ["crm", () => import("../../products/crm/routes")],
    ["ecommerce", () => import("../../products/ecommerce/routes")],
    ["accounts", () => import("../../products/accounts/routes")],
    ["inventory", () => import("../../products/inventory/routes")],
    ["procurement", () => import("../../products/procurement/routes")],
    ["hr", () => import("../../products/hr/routes")],
    ["administration", () => import("../../products/administration/routes")],
    ["mis", () => import("../../products/mis/routes")],
    ["rnd", () => import("../../products/rnd/routes")],
  ];

  it.each(others)("%s has neither page, even for the owner", async (key, load) => {
    const { default: Routes } = await load();
    // `appAccess(key)`: open, whatever the shared owner has of it.
    const owner = { ...ownerMembership(), apps: [appAccess("dms"), appAccess(key)] };
    vi.mocked(fetchMe).mockResolvedValue(me({ memberships: [owner] }));
    const { unmount } = renderRoute({
      path: `/acme-motors/${key}/settings/users`,
      children: [{ path: `${key}/*`, element: <Routes /> }],
    });

    expect(await screen.findByRole("heading", { name: /not found/i })).toBeInTheDocument();
    // Inventory keeps its gear, for Adjustment Reasons.
    const gear = screen.queryByRole("link", { name: / settings$/ });
    if (key === "inventory") expect(gear).toBeInTheDocument();
    else expect(gear).not.toBeInTheDocument();
    expect(calls()).toEqual([]);
    unmount();
  });
});
