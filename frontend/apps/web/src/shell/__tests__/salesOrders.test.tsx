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
  createSalesOrder,
  fetchSiteChoices,
  voidSalesOrder,
} from "../../products/dms/sales/api/salesOrders";
import type * as enquiriesApi from "../../products/dms/sales/api/enquiries";
import type { SalesOrder } from "../../products/dms/sales/api/types";
import DmsRoutes from "../../products/dms/routes";
import AccountsRoutes from "../../products/accounts/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { contactPerson, CUSTOMER_EXTRAS, me, ownerMembership, ownerWithApps } from "./factories";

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
    customer_id: "c1",
    quotation_id: "q1",
    reference_no: "",
    quote_no: "QT/HO/26-27/0001",
    quote_title: "STP 10 KLD",
    site_id: "s1",
    site_name: null,
    from_details: { company_name: "Xpredict Automation", address: "Bengaluru" },
    order_date: "2026-11-28",
    expected_date: null,
    from_company_name: "Xpredict Automation",
    from_address: "Bengaluru",
    from_phone: "",
    from_email: "",
    from_state: "",
    from_gst: "",
    from_pan: "",
    pan: "",
    place_of_supply: "",
    customer_name: "Acme Foods",
    contact_person: "Ravi",
    phone: "9000000001",
    email: "",
    gst: "",
    billing_address: "Plot 1",
    shipping_address: "Plot 1",
    shipping_pincode: "560001",
    amc_type: "",
    amc_type_id: null,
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
    amc_type: "Comprehensive",
    amc_type_id: "t1",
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
  createSalesOrder: vi.fn(() => Promise.resolve({ ...ORDERS[0], id: "o9" })),
  voidSalesOrder: vi.fn(() => Promise.resolve(ORDERS[0])),
}));

// New Sales Order's pickers (a DIRECT order, 2026-12-02).
vi.mock("../../products/dms/sales/api/enquiries", async (importOriginal) => ({
  ...(await importOriginal<typeof enquiriesApi>()),
  fetchCustomers: vi.fn(() =>
    Promise.resolve([
      {
        id: "c7",
        name: "Sri Water",
        email: "accounts@sri.example",
        ...CUSTOMER_EXTRAS,
        gstin: "29AABCU9603R1ZJ",
        billing_address: { attention: "", street1: "Peenya", street2: "", city: "Bengaluru", state: "", zip_code: "560058", country: "", phone: "" },
        shipping_address: { attention: "", street1: "", street2: "", city: "", state: "", zip_code: "", country: "", phone: "" },
        contacts: [contactPerson("ct-anil", "Anil", "", "9000000009")],
        created_at: "",
      },
    ]),
  ),
  fetchProductPresets: vi.fn(() => Promise.resolve([])),
  fetchDealerProfile: vi.fn(() =>
    Promise.resolve({
      id: null,
      company_name: "Xpredict Automation",
      address: "Peenya, Bengaluru",
      city: "",
      state: "Karnataka",
      postal_code: "",
      contact_person: "",
      email: "sales@xpredict.example",
      phone: "",
      gstin: "29AAAAA0000A1Z5",
      pan: "AAAAA0000A",
      is_dealer: false,
    }),
  ),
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
    // No invoice or package actions in DMS (the owner, 2026-12-17): Accounts' work.
    expect(await menuOf("OC/HO/26-27/0001")).toEqual([
      "View document",
      "Edit", // until invoiced (2026-12-15)
      "Void",
    ]);
    escape();
    expect(await menuOf("OC/HO/26-27/0003")).toEqual(["View document"]);
  });

  it("offers Create invoice in Accounts, not in DMS (2026-12-17)", async () => {
    vi.mocked(fetchMe).mockResolvedValue(me({ memberships: [ownerWithApps("accounts")] }));
    renderRoute({
      path: "/acme-motors/accounts/sales/orders",
      children: [{ path: "accounts/*", element: <AccountsRoutes /> }],
    });
    await screen.findByRole("table");

    const menu = await menuOf("OC/HO/26-27/0001");
    expect(menu).toContain("Create invoice");
    // Packing is Inventory's, and this person has no Inventory (2026-12-24).
    expect(menu).not.toContain("Convert to package");
  });

  it("offers Convert to package in Accounts to somebody who can open Inventory", async () => {
    vi.mocked(fetchMe).mockResolvedValue(
      me({ memberships: [ownerWithApps("accounts", "inventory")] }),
    );
    const { fetchSalesOrders } = await import("../../products/dms/sales/api/salesOrders");
    vi.mocked(fetchSalesOrders).mockResolvedValueOnce([order({ packing_status: "NOT_PACKED" })]);
    renderRoute({
      path: "/acme-motors/accounts/sales/orders",
      children: [{ path: "accounts/*", element: <AccountsRoutes /> }],
    });
    await screen.findByRole("table");

    expect(await menuOf("OC/HO/26-27/0001")).toContain("Convert to package");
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

describe("a DIRECT sales order (the owner, 2026-12-02)", () => {
  it("is made on New Sales Order for a picked customer, with a typed reference", async () => {
    const { router } = renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.click(screen.getByRole("button", { name: /New Sales Order/ }));
    await screen.findByRole("heading", { level: 1, name: "New Sales Order" });

    // Picking the customer fills the order's customer details, still editable.
    const customer = screen.getByRole("combobox", { name: /^Customer/ });
    await waitFor(() => expect(customer).toBeEnabled());
    fireEvent.change(customer, { target: { value: "Sri Water" } });
    expect(await screen.findByDisplayValue("29AABCU9603R1ZJ")).toBeInTheDocument();
    // Laid out as a quote's From / To (2026-12-02): From from the dealer profile,
    // To from the customer.
    expect(screen.getByLabelText(/^Contact Person/)).toHaveValue("Anil");
    expect(screen.getByLabelText(/^Company Name/)).toHaveValue("Xpredict Automation");
    expect(screen.getByLabelText(/^Customer \*/, { selector: "input#party-to-company_name" })).toHaveValue("Sri Water");

    fireEvent.change(screen.getByLabelText("Reference"), { target: { value: "PO-77" } });
    fireEvent.change(screen.getByLabelText("Description on line 1"), { target: { value: "RO plant" } });
    fireEvent.click(screen.getByRole("button", { name: "Create sales order" }));

    await waitFor(() => expect(createSalesOrder).toHaveBeenCalled());
    expect(vi.mocked(createSalesOrder).mock.calls[0]![1]).toMatchObject({
      customer_id: "c7",
      type: "STANDARD",
      reference_no: "PO-77",
      gst: "29AABCU9603R1ZJ",
      from_company_name: "Xpredict Automation",
      from_gst: "29AAAAA0000A1Z5",
    });
    // It opens beside the list.
    await waitFor(() => expect(router.state.location.pathname).toBe(`${BASE}/o9`));
  });

  it("lays its lines out as a quote's: one table and its totals (2026-12-02)", async () => {
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Sales Order" });

    const table = screen.getByRole("table");
    for (const heading of ["Item / Description", "Qty", "Unit", "Base (₹)", "Margin %", "Tax %", "Total"]) {
      expect(within(table).getByRole("columnheader", { name: heading })).toBeInTheDocument();
    }
    expect(screen.getByText("Grand total")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "+ Add Item" }));
    expect(screen.getByRole("combobox", { name: "Item on line 2" })).toBeInTheDocument();
  });

  it("will not save without a customer", async () => {
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Sales Order" });

    fireEvent.change(screen.getByLabelText("Description on line 1"), { target: { value: "RO plant" } });
    fireEvent.click(screen.getByRole("button", { name: "Create sales order" }));

    expect(await screen.findByText(/Choose the customer this sales order is for/)).toBeInTheDocument();
    expect(createSalesOrder).not.toHaveBeenCalled();
  });

  it("is listed by its reference and says it was made directly", async () => {
    const DIRECT = {
      ...ORDERS[0]!,
      id: "o-direct",
      order_no: "OC/HO/26-27/0042",
      enquiry_id: null,
      enquiry_no: null,
      quotation_id: null,
      quote_no: null,
      quote_title: null,
      reference_no: "PO-77",
      status: "DRAFT" as const,
    };
    const { fetchSalesOrders } = await import("../../products/dms/sales/api/salesOrders");
    vi.mocked(fetchSalesOrders).mockResolvedValueOnce([DIRECT]);
    vi.mocked(
      (await import("../../products/dms/sales/api/salesOrders")).fetchSalesOrder,
    ).mockResolvedValueOnce({ ...DIRECT, history: [] });

    renderRoute({ path: `${BASE}/o-direct`, children: screens });
    const panel = await screen.findByRole("complementary");
    expect(screen.getAllByText("PO-77").length).toBeGreaterThan(0);
    expect(within(panel).getByText(/Directly: no quote or enquiry/)).toBeInTheDocument();
  });
});
