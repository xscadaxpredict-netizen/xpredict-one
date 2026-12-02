/**
 * Sales -> SALES ORDERS (the owner, 2026-11-28): every order made from a sent
 * quote, in the list format, with actions that follow its status -- a Draft is
 * edited, confirmed or deleted; a Confirmed one is voided; a Void one is only
 * read -- and an AMC confirmed onto one of the customer's sites.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as salesOrdersApi from "../../products/dms/sales/api/salesOrders";
import {
  confirmSalesOrder,
  fetchSiteChoices,
  voidSalesOrder,
} from "../../products/dms/sales/api/salesOrders";
import type { SalesOrder } from "../../products/dms/sales/api/types";
import DmsRoutes from "../../products/dms/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

function order(overrides: Partial<SalesOrder>): SalesOrder {
  return {
    id: "o1",
    order_no: "OC/HO/26-27/0001",
    type: "STANDARD",
    status: "CONFIRMED",
    enquiry_id: "e1",
    company_id: "c1",
    enquiry_no: "ENQ/HO/26-27/0001",
    quotation_id: "q1",
    quote_no: "QT/HO/26-27/0001",
    quote_title: "STP 10 KLD",
    site_id: "s1",
    site_name: null,
    from_details: { company_name: "Xpredict Automation", address: "Bengaluru" },
    order_date: "2026-11-28",
    expected_date: null,
    customer_name: "Acme Foods",
    contact_person: "Ravi",
    phone: "9000000001",
    email: "",
    gst: "",
    billing_address: "Plot 1",
    shipping_address: "Plot 1",
    shipping_pincode: "560001",
    amc_type: "",
    service_interval: "",
    amc_start: null,
    amc_end: null,
    terms: "",
    notes: "",
    items: [],
    amount: 118000,
    confirmed_at: "2026-11-28T10:00:00Z",
    voided_at: null,
    void_reason: "",
    invoice: null,
    created_at: "2026-11-28T10:00:00Z",
    updated_at: "2026-11-28T10:00:00Z",
    ...overrides,
  };
}

const ORDERS: SalesOrder[] = [
  order({}),
  order({
    id: "o2",
    order_no: "OC/HO/26-27/0002",
    type: "AMC",
    status: "DRAFT",
    enquiry_no: "ENQ/HO/26-27/0002",
    quote_no: "QT/HO/26-27/0002",
    quote_title: "AMC 2027",
    site_id: null,
    amc_type: "COMPREHENSIVE",
    service_interval: "3 Months",
    amc_start: "2027-01-01",
    amc_end: "2027-12-31",
    confirmed_at: null,
  }),
  order({
    id: "o3",
    order_no: "OC/HO/26-27/0003",
    status: "VOID",
    customer_name: "Blue Hotels",
    void_reason: "Wrong price",
  }),
];

vi.mock("../../products/dms/sales/api/salesOrders", async (importOriginal) => ({
  ...(await importOriginal<typeof salesOrdersApi>()),
  fetchSalesOrders: vi.fn(() => Promise.resolve(ORDERS)),
  fetchSalesOrder: vi.fn(() => Promise.resolve({ ...ORDERS[0], history: [] })),
  fetchSiteChoices: vi.fn(() =>
    Promise.resolve([{ id: "s1", oc_number: "OC/HO/26-27/0001", site_name: "", address: "Plot 1" }]),
  ),
  confirmSalesOrder: vi.fn(() => Promise.resolve(ORDERS[1])),
  voidSalesOrder: vi.fn(() => Promise.resolve(ORDERS[0])),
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

const screens = [{ path: "dms/*", element: <DmsRoutes /> }];
const BASE = "/acme-motors/dms/sales/orders";

/* jsdom has no `showModal()` / `close()` on <dialog>. */
beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
    this.removeAttribute("open");
    this.dispatchEvent(new Event("close"));
  };
  vi.clearAllMocks();
  vi.mocked(fetchMe).mockResolvedValue(me({ memberships: [ownerMembership()] }));
  window.localStorage.clear();
  useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
});

async function menuOf(name: string) {
  fireEvent.keyDown(screen.getByRole("button", { name: `More actions for ${name}` }), { key: "Enter" });
  const menu = await screen.findByRole("menu");
  return within(menu)
    .getAllByRole("menuitem")
    .map((item) => item.textContent);
}

describe("Sales -> Sales Orders", () => {
  it("lists every order with its customer, type and status", async () => {
    renderRoute({ path: BASE, children: screens });

    const table = await screen.findByRole("table");
    expect(within(table).getAllByRole("rowheader")).toHaveLength(3);
    const draft = within(table).getByRole("rowheader", { name: /OC\/HO\/26-27\/0002/ }).closest("tr")!;
    expect(within(draft).getByText("Draft")).toBeInTheDocument();
    expect(within(draft).getByText("AMC")).toBeInTheDocument();
    expect(within(draft).getByText("QT/HO/26-27/0002")).toBeInTheDocument();
  });

  it("filters by status, and opens AMC links filtered", async () => {
    renderRoute({ path: `${BASE}?type=AMC`, children: screens });
    await screen.findByRole("table");
    expect(within(screen.getByRole("table")).getAllByRole("rowheader")).toHaveLength(1);

    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "VOID" } });
    const rows = within(screen.getByRole("table")).getAllByRole("rowheader");
    expect(rows.map((r) => r.textContent)).toEqual([expect.stringContaining("OC/HO/26-27/0003")]);
  });

  it("offers what each status allows", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");
    const escape = () => fireEvent.keyDown(document.activeElement ?? document.body, { key: "Escape" });

    expect(await menuOf("OC/HO/26-27/0002")).toEqual(["View document", "Edit", "Confirm", "Delete"]);
    escape();
    expect(await menuOf("OC/HO/26-27/0001")).toEqual(["View document", "Create invoice", "Void"]);
    escape();
    expect(await menuOf("OC/HO/26-27/0003")).toEqual(["View document"]);
  });

  it("confirms an AMC onto one of the customer's sites", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.keyDown(screen.getByRole("button", { name: "More actions for OC/HO/26-27/0002" }), {
      key: "Enter",
    });
    fireEvent.click(await screen.findByRole("menuitem", { name: "Confirm" }));
    const site = await screen.findByLabelText("Site the AMC covers");
    await waitFor(() => expect(site).toHaveValue("s1"));
    expect(vi.mocked(fetchSiteChoices)).toHaveBeenCalledWith("acme-motors", "o2");
    fireEvent.click(screen.getByRole("button", { name: "Confirm" }));

    await waitFor(() =>
      expect(vi.mocked(confirmSalesOrder)).toHaveBeenCalledWith("acme-motors", "o2", "s1"),
    );
  });

  it("voids a confirmed order with its reason", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.keyDown(screen.getByRole("button", { name: "More actions for OC/HO/26-27/0001" }), {
      key: "Enter",
    });
    fireEvent.click(await screen.findByRole("menuitem", { name: "Void" }));
    fireEvent.change(await screen.findByLabelText("Reason"), { target: { value: "Wrong price" } });
    fireEvent.click(screen.getByRole("button", { name: "Void" }));

    await waitFor(() =>
      expect(vi.mocked(voidSalesOrder)).toHaveBeenCalledWith("acme-motors", "o1", "Wrong price", false),
    );
  });

  it("opens an order beside the list with its details", async () => {
    renderRoute({ path: `${BASE}/o2`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "OC/HO/26-27/0002" });
    expect(within(panel).getByText("QT/HO/26-27/0002 · AMC 2027")).toBeInTheDocument();
    expect(within(panel).getByText(/1 Jan 2027 to 31 Dec 2027/)).toBeInTheDocument();
  });
});
