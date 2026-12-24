/**
 * THE APPS' DASHBOARDS (the owner, 2026-12-24): SMS, E-commerce and Procurement. A tile
 * opens the list it counted, already filtered; the menu says "Dashboard".
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type { AppKey } from "../api/auth";
import type * as authApi from "../api/auth";
import { request } from "../../shared/api/request";
import type * as requestApi from "../../shared/api/request";
import EcommerceRoutes from "../../products/ecommerce/routes";
import ProcurementRoutes from "../../products/procurement/routes";
import SmsRoutes from "../../products/sms/routes";
import { renderRoute } from "./harness";
import { appAccess, me, ownerMembership, SMS_PERMISSIONS, smsAccessWith } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));
vi.mock("../../shared/api/request", async (importOriginal) => ({
  ...(await importOriginal<typeof requestApi>()),
  request: vi.fn(),
}));

const SMS = {
  requests: { open: 3, new: 2, overdue: 1 },
  work_orders: { open: 4, in_progress: 1, overdue: 0 },
  visits: { today: 2, overdue: 0, unassigned: 1 },
  reports_to_sign: 5,
  amc: { active: 6, ending: 1 },
  maintenance: { due: 2, missed: 1 },
  assets: { active: 9, under_amc: 6 },
  upcoming_visits: [
    {
      id: "v1",
      sa_no: "SA/1",
      date: "2026-12-24",
      start_time: "09:30:00",
      status: "SCHEDULED",
      customer: "Narang Plastics",
      summary: "Service",
      technician: "",
    },
  ],
  needs_action: [
    {
      kind: "work_order",
      id: "w1",
      number: "WO/1",
      summary: "Pump tripping",
      customer: "Narang Plastics",
      priority: "HIGH",
      due_date: "2026-12-23",
      days_late: 1,
    },
    {
      kind: "request",
      id: "r1",
      number: "SR/1",
      summary: "Plant stopped",
      customer: "Asha Foods",
      priority: "CRITICAL",
      due_date: null,
      days_late: 0,
    },
  ],
  amc_ending: [],
  missed_visits: [
    { id: "m1", sm_no: "SM/1", customer: "Asha Foods", asset: "RO", date: "2026-12-20" },
  ],
};

const ECOMMERCE = {
  orders: 2,
  cancelled: 1,
  value: "715080.00",
  average: "357540.00",
  units: 4,
  products: 3,
  out_of_stock: 1,
  to_fix: 2,
  products_to_fix: [
    { id: "p1", name: "Zinc filter", problems: ["Out of stock", "No photo"] },
    { id: "p2", name: "Aerator", problems: ["No price"] },
  ],
  best_sellers: [{ product_id: "p3", item_name: "Pump", quantity: 4, value: "7080.00" }],
  recent_orders: [
    {
      id: "o1",
      order_no: "PO/9",
      date: "2026-12-21",
      ordered_by: "Asha Rao",
      units: 4,
      value: "7080.00",
      status: "SENT",
    },
  ],
};

const PROCUREMENT = {
  waiting: 2,
  waiting_units: 8,
  late: 1,
  drafts: 3,
  vendors: 7,
  to_reorder: 1,
  ordered: 5,
  ordered_value: "2478000.00",
  top_vendors: [
    { id: "ven1", name: "Ganapathi", orders: 2, value: "826000.00", rating: 4.5, rating_count: 2 },
  ],
  waiting_orders: [
    {
      id: "po1",
      po_no: "PO/2",
      vendor: "Ganapathi",
      po_date: "2026-12-16",
      expected: "2026-12-21",
      days_late: 3,
      units: 3,
    },
  ],
  items_to_reorder: [
    { item_id: "i1", name: "Pump", on_hand: 0, reorder_point: 2, incoming: 3, status: "OUT" },
  ],
};

/** The server: each dashboard its figures; every list is empty. */
function answer() {
  const dashboards = Object.entries({
    "/sms/dashboard/": SMS,
    "/ecommerce/dashboard/": ECOMMERCE,
    "/procurement/dashboard/": PROCUREMENT,
  });
  vi.mocked(request).mockImplementation((url: string) =>
    Promise.resolve(dashboards.find(([path]) => url.includes(path))?.[1] ?? []),
  );
}

/** SMS on its own permissions, all of them; the others have none of their own yet. */
const holding = (app: AppKey) =>
  app === "sms" ? smsAccessWith(...SMS_PERMISSIONS) : appAccess(app);

function signIn(...apps: AppKey[]) {
  vi.mocked(fetchMe).mockResolvedValue(
    // These apps only: the usual owner's list says E-commerce is not bought.
    me({ memberships: [{ ...ownerMembership(), apps: apps.map(holding) }] }),
  );
}

const tile = (name: RegExp) => screen.getByRole("link", { name });

beforeEach(() => {
  vi.clearAllMocks();
  answer();
});

describe("SMS Dashboard", () => {
  const open = () =>
    renderRoute({ path: "/acme-motors/sms/dashboard", children: smsScreens });
  const smsScreens = [{ path: "sms/*", element: <SmsRoutes /> }];

  it("shows the service desk's day, and each tile opens the list it counted", async () => {
    signIn("sms");
    open();

    await screen.findByRole("heading", { level: 1, name: "SMS Dashboard" });
    const requests = await screen.findByRole("link", { name: "Open requests: 3" });
    expect(requests).toHaveAttribute("href", "/acme-motors/sms/services/requests?status=open");
    expect(requests).toHaveAccessibleDescription(/2 new.*1 overdue/);
    expect(tile(/^Open work orders: 4/)).not.toHaveTextContent("overdue");
    expect(tile(/^Visits today: 2/)).toHaveTextContent("1 with no technician");
    expect(tile(/^Reports to sign: 5/)).toHaveAttribute(
      "href",
      "/acme-motors/sms/services/service-reports?status=DRAFT",
    );

    const urgent = screen.getByRole("table", { name: "Overdue or critical" });
    expect(within(urgent).getByRole("link", { name: "WO/1" })).toHaveAttribute(
      "href",
      "/acme-motors/sms/services/work-orders/w1",
    );
    expect(within(urgent).getByText("1 day late")).toBeInTheDocument();
    expect(within(urgent).getByRole("link", { name: "SR/1" })).toHaveAttribute(
      "href",
      "/acme-motors/sms/services/requests/r1",
    );
    expect(within(urgent).getByText("Critical priority")).toBeInTheDocument();
    expect(screen.getByText("Not assigned")).toBeInTheDocument();
    expect(screen.getByText("No plan ends in the next 30 days.")).toBeInTheDocument();
  });

  it("a tile's list opens already filtered", async () => {
    signIn("sms");
    open();

    fireEvent.click(await screen.findByRole("link", { name: /^Maintenance due: 2/ }));

    await screen.findByRole("heading", { level: 1, name: "Scheduled Maintenance" });
    expect(screen.getByDisplayValue("Next visit within 30 days")).toBeInTheDocument();
  });

  it("the menu calls it Dashboard", async () => {
    signIn("sms");
    open();

    const link = await screen.findByRole("link", { name: "Dashboard" });
    expect(link).toHaveAttribute("href", "/acme-motors/sms/dashboard");
    expect(screen.queryByRole("link", { name: "Home" })).not.toBeInTheDocument();
  });
});

describe("E-commerce Dashboard", () => {
  const screens = [{ path: "ecommerce/*", element: <EcommerceRoutes /> }];

  it("shows what sold and what to fix, and asks again for another period", async () => {
    signIn("ecommerce");
    renderRoute({ path: "/acme-motors/ecommerce/dashboard", children: screens });

    await screen.findByRole("heading", { level: 1, name: "E-commerce Dashboard" });
    expect(await screen.findByRole("link", { name: "Order value: ₹7,15,080.00" })).toHaveAttribute(
      "href",
      "/acme-motors/ecommerce/orders/purchase-orders?status=ONLINE",
    );
    expect(tile(/^Products in store: 3/)).toHaveTextContent("1 out of stock");
    expect(screen.getByRole("link", { name: "PO/9" })).toHaveAttribute(
      "href",
      "/acme-motors/ecommerce/orders/purchase-orders?order=o1",
    );
    expect(screen.getByText("Out of stock, No photo")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Date"), { target: { value: "all" } });
    await waitFor(() =>
      expect(request).toHaveBeenLastCalledWith("/api/v1/orgs/acme-motors/ecommerce/dashboard/"),
    );
  });
});

describe("Procurement Dashboard", () => {
  const screens = [{ path: "procurement/*", element: <ProcurementRoutes /> }];
  const open = () => renderRoute({ path: "/acme-motors/procurement/dashboard", children: screens });

  it("shows what is late, what to reorder and who we bought from", async () => {
    signIn("procurement", "inventory");
    open();

    await screen.findByRole("heading", { level: 1, name: "Procurement Dashboard" });
    const waiting = await screen.findByRole("link", { name: "Waiting for goods: 2" });
    expect(waiting).toHaveAttribute(
      "href",
      "/acme-motors/procurement/buying/orders?status=TO_RECEIVE",
    );
    expect(waiting).toHaveTextContent("1 late");
    expect(screen.getByText("3 days late")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Pump" })).toHaveAttribute(
      "href",
      "/acme-motors/inventory/catalog/items/i1",
    );
    expect(screen.getByRole("link", { name: "Ganapathi" })).toBeInTheDocument();
  });

  it("names the items without a link for somebody who cannot open Inventory", async () => {
    signIn("procurement");
    open();

    const table = await screen.findByRole("table", { name: "Items to reorder" });
    expect(within(table).getByText("Pump")).toBeInTheDocument();
    expect(within(table).queryByRole("link", { name: "Pump" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /^Items to reorder/ })).not.toBeInTheDocument();
  });

  it("Waiting for goods opens the orders still to arrive", async () => {
    signIn("procurement");
    open();

    fireEvent.click(await screen.findByRole("link", { name: "Waiting for goods: 2" }));
    expect(await screen.findByDisplayValue("Waiting for goods")).toBeInTheDocument();
  });
});
