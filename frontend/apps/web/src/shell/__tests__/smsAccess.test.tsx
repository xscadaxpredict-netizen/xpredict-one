/**
 * SMS FOLLOWS SMS'S OWN PERMISSIONS (`permissions/0056`, the owner 2026-12-24):
 * its menu, its pages and its buttons. Customers and Items are the screens DMS
 * shows too, over the same records -- in SMS they ask the person's SMS role, and
 * their DMS role says nothing.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import { fetchTerritories, type Territory } from "@xpredict/api-client";
import type * as territoriesApi from "../../../../../packages/api-client/src/territories/api";
import { request } from "../../shared/api/request";
import SmsRoutes from "../../products/sms/routes";
import { renderRoute } from "./harness";
import {
  appAccess,
  BLANK_CUSTOMER_ADDRESS,
  CUSTOMER_EXTRAS,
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

/** What the server sends somebody whose SMS role is the service desk's. */
const DASHBOARD = {
  requests: { open: 3, new: 1, overdue: 0 },
  work_orders: null,
  visits: null,
  reports_to_sign: null,
  amc: null,
  maintenance: null,
  assets: null,
  upcoming_visits: null,
  needs_action: [],
  amc_ending: null,
  missed_visits: null,
};

const NARANG = {
  id: "c1",
  name: "Narang Plastics",
  email: "",
  ...CUSTOMER_EXTRAS,
  billing_address: BLANK_CUSTOMER_ADDRESS,
  shipping_address: BLANK_CUSTOMER_ADDRESS,
  contacts: [],
  created_at: "2026-12-20T10:00:00Z",
  updated_at: "2026-12-20T10:00:00Z",
  enquiry_count: 4,
  order_count: 7,
  territory_name: "Delhi Motors",
};

vi.mock("../../shared/api/request", () => ({
  request: vi.fn((url?: string) => {
    if (url?.includes("/dashboard/")) return Promise.resolve(DASHBOARD);
    return Promise.resolve(url?.includes("/customers/directory/") ? [NARANG] : []);
  }),
}));

vi.mock("../../../../../packages/api-client/src/territories/api", async (importOriginal) => ({
  ...(await importOriginal<typeof territoriesApi>()),
  fetchTerritories: vi.fn(() => Promise.resolve([])),
}));

const screens = [{ path: "sms/*", element: <SmsRoutes /> }];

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

/** `window.location` too: a shared screen reads which app it is in from there. */
function open(path: string) {
  window.history.replaceState({}, "", `/acme-motors/sms/${path}`);
  return renderRoute({ path: `/acme-motors/sms/${path}`, children: screens });
}

beforeEach(() => vi.mocked(request).mockClear());
afterEach(() => window.history.replaceState({}, "", "/"));

describe("the menu and the pages", () => {
  it("shows only the sections their SMS role may see", async () => {
    signedInWith("sms.request.view", "sms.asset.view");
    open("services/requests");
    await screen.findByRole("heading", { level: 1, name: "Requests" });

    const menu = screen.getByRole("navigation", { name: "SMS navigation" });
    expect(within(menu).getAllByRole("link").map((link) => link.textContent)).toEqual([
      "Assets",
      "Requests",
    ]);
  });

  it("has no page for a section they may not see, and asks the server nothing", async () => {
    signedInWith("sms.request.view");
    open("services/amc-plans");

    expect(await screen.findByRole("heading", { name: /not found/i })).toBeInTheDocument();
    expect(request).not.toHaveBeenCalled();
  });

  it("opens on the first page they may see when that is not the Dashboard", async () => {
    signedInWith("sms.work_order.view");
    const { router } = open("");

    await waitFor(() =>
      expect(router.state.location.pathname).toBe("/acme-motors/sms/services/work-orders"),
    );
  });

  it("has a gear only for somebody with a settings page", async () => {
    signedInWith("sms.request.view");
    open("services/requests");
    await screen.findByRole("heading", { level: 1, name: "Requests" });
    expect(screen.queryByRole("link", { name: "SMS settings" })).not.toBeInTheDocument();
  });

  it("opens settings on the pages they may see", async () => {
    signedInWith("sms.request.view", "sms.amc_type.view");
    open("settings/amc-types");

    expect(await screen.findByRole("heading", { level: 1, name: "AMC Types" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /New AMC Type/ })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
  });
});

describe("the screens SMS shares with DMS", () => {
  it.each([
    ["customers", "sms.customer.view", "sms.customer.create", /New Customer/],
    ["items", "sms.item.view", "sms.item.create", /New Item/],
  ] as const)("%s asks the SMS role, whatever they hold in DMS", async (path, view, create, button) => {
    signedInWith(view);
    const { unmount } = open(path);
    expect(await screen.findByRole("button", { name: button })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    unmount();

    signedInWith(view, create);
    open(path);
    expect(await screen.findByRole("button", { name: button })).not.toHaveAttribute("aria-disabled");
  });
});

describe("the Dashboard", () => {
  it("has a tile only for what they may open, never a 0 about the rest", async () => {
    signedInWith("sms.dashboard.view", "sms.request.view");
    open("dashboard");

    expect(await screen.findByText("Open requests")).toBeInTheDocument();
    expect(screen.getByText("Overdue or critical")).toBeInTheDocument();
    for (const other of [
      "Open work orders",
      "Visits today",
      "Reports to sign",
      "Active AMC plans",
      "Maintenance due",
      "Active assets",
      "Next visits",
      "AMC plans ending in 30 days",
      "Missed maintenance visits",
    ]) {
      expect(screen.queryByText(other)).not.toBeInTheDocument();
    }
  });
});

describe("their own place in SMS (2026-12-24)", () => {
  function holding(...apps: ReturnType<typeof appAccess>[]) {
    vi.mocked(fetchMe).mockResolvedValue(
      me({ memberships: [{ ...ownerMembership(), role: "member", apps }] }),
    );
  }

  it("says so when they have none, whatever they have in DMS", async () => {
    holding(
      appAccess("dms", { modules: DMS_TREE, places: ["Delhi Motors"] }),
      { ...smsAccessWith("sms.request.view"), places: [] },
    );
    open("services/requests");

    expect(await screen.findByText(/not been placed in a territory yet/)).toBeInTheDocument();
  });

  it("says nothing once they have one", async () => {
    holding({ ...smsAccessWith("sms.request.view"), places: ["Delhi Motors"] });
    open("services/requests");
    await screen.findByRole("heading", { level: 1, name: "Requests" });

    expect(screen.queryByText(/not been placed in a territory yet/)).not.toBeInTheDocument();
  });

  it("offers the owner's new item the territories that run SMS", async () => {
    const at = (id: string, name: string, ...apps: string[]) =>
      ({
        id,
        name,
        kind: "dealer",
        is_root: false,
        apps: apps.map((code) => ({ code, name: code.toUpperCase() })),
      }) as unknown as Territory;
    vi.mocked(fetchTerritories).mockResolvedValue([
      at("t-both", "North", "dms", "sms"),
      at("t-dms", "South", "dms"),
      at("t-sms", "West", "sms"),
    ]);
    vi.mocked(fetchMe).mockResolvedValue(me({ memberships: [smsOwnerMembership()] }));
    open("items/new");

    await screen.findByRole("option", { name: "North (Dealer)" });
    expect(screen.getByRole("option", { name: "West (Dealer)" })).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "South (Dealer)" })).not.toBeInTheDocument();
  });

  it("shows how many enquiries and orders a customer has only to somebody DMS shows them to", async () => {
    holding(smsAccessWith("sms.customer.view"));
    const { unmount } = open("customers/c1");
    let panel = await screen.findByRole("complementary", { name: "Narang Plastics" });
    let details = within(within(panel).getByRole("tabpanel"));
    expect(details.getByText("Territory")).toBeInTheDocument();
    expect(details.queryByText("Enquiries")).not.toBeInTheDocument();
    expect(details.queryByText("Sales orders")).not.toBeInTheDocument();
    unmount();

    signedInWith("sms.customer.view");
    open("customers/c1");
    panel = await screen.findByRole("complementary", { name: "Narang Plastics" });
    details = within(within(panel).getByRole("tabpanel"));
    expect(details.getByText("Enquiries").nextSibling).toHaveTextContent("4");
    expect(details.getByText("Sales orders").nextSibling).toHaveTextContent("7");
  });
});
