/**
 * Sales -> Quotations in the shared list format (the owner, 2026-11-26): every
 * quote of every enquiry, a type filter, the topbar's search, a ⋮ per row, and
 * a quote opening beside the list with Details, Items and Agent commission.
 * Its actions follow its status (2026-11-28): Convert / Reject while sent,
 * its sales order once converted, Confirmed only through that order.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { quotesOf } from "./salesQuotes";
import { fireEvent, screen, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as enquiriesApi from "../../products/dms/sales/api/enquiries";
import type * as salesOrdersApi from "../../products/dms/sales/api/salesOrders";
import { convertToSalesOrder } from "../../products/dms/sales/api/salesOrders";
import { fetchQuotations } from "../../products/dms/sales/api/enquiries";
import type { Enquiry, Quotation } from "../../products/dms/sales/api/types";
import DmsRoutes from "../../products/dms/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { contactPerson, CUSTOMER_EXTRAS, me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

function quote(overrides: Partial<Quotation>): Quotation {
  return {
    id: "q1",
    title: "STP 10 KLD",
    quote_no: "QT/HO/26-27/0001",
    amount: 150000,
    date: "2026-11-21",
    type: "STANDARD",
    status: "SENT",
    sales_order: null,
    items: [
      { id: "i1", product_id: null, description: "STP skid", hsn: "842121", base_price: 120000, margin: 0, gst_rate: 18, quantity: 1 },
    ],
    terms: "",
    selected_bank_id: "",
    ...overrides,
  } as Quotation;
}

function enquiry(overrides: Partial<Enquiry>): Enquiry {
  return {
    id: "e1",
    enquiry_no: "ENQ/HO/26-27/0001",
    customer_id: "c1",
    customer_name: "Acme Foods",
    // The customer holds the contact details (2026-11-27).
    customer: {
      id: "c1",
      name: "Acme Foods",
      email: "",
      ...CUSTOMER_EXTRAS,
      billing_address: { attention: "", street1: "", street2: "", city: "", state: "", zip_code: "", country: "", phone: "" },
      shipping_address: { attention: "", street1: "", street2: "", city: "", state: "", zip_code: "", country: "", phone: "" },
      contacts: [contactPerson("ct-Ravi", "Ravi", "", "9000000001")],
      created_at: "",
    },
    remarks: "",
    status: "QUOTED",
    confirmed_quote_id: null,
    contact_id: null,
    contact: null,
    oc_number: null,
    sales_order: null,
    followups: [],
    quotes: [],
    created_at: "2026-11-20T10:00:00Z",
    updated_at: "2026-11-20T10:00:00Z",
    ...overrides,
  };
}

const ENQUIRIES: Enquiry[] = [
  enquiry({
    quotes: [
      quote({}),
      quote({
        id: "q2",
        title: "AMC yearly",
        quote_no: "AMC/HO/26-27/0001",
        type: "AMC",
        status: "DRAFT",
        amount: 30000,
        agent_name: "Suresh",
        commission_type: "PERCENTAGE",
        commission_rate: 5,
        commission_amount: 1500,
        paid_amount: 500,
        commission_status: "PARTIALLY_PAID",
        payouts: [{ id: "p1", amount: 500, payment_ref: "UTR123", paid_at: "2026-11-23", attachments: [] }],
      }),
    ],
  }),
  enquiry({
    id: "e2",
    enquiry_no: "ENQ/HO/26-27/0002",
    customer_name: "Blue Hotels",
    status: "CLOSED",
    confirmed_quote_id: "q3",
    contact_id: null,
    contact: null,
    oc_number: "OC/HO/26-27/0001",
    sales_order: { id: "o1", order_no: "OC/HO/26-27/0001", status: "CONFIRMED" },
    quotes: [
      quote({
        id: "q3",
        title: "STP 20 KLD",
        quote_no: "QT/HO/26-27/0002",
        status: "CONFIRMED",
        sales_order: { id: "o1", order_no: "OC/HO/26-27/0001", status: "CONFIRMED" },
      }),
      quote({
        id: "q5",
        title: "AMC rejected",
        quote_no: "QT/HO/26-27/0003",
        type: "AMC",
        status: "REJECTED",
      }),
    ],
  }),
  // An AMC renewal is its own enquiry (2026-11-28), converted to a draft order.
  enquiry({
    id: "e3",
    enquiry_no: "ENQ/HO/26-27/0003",
    customer_name: "Green Farms",
    sales_order: { id: "o2", order_no: "OC/HO/26-27/0002", status: "DRAFT" },
    quotes: [
      quote({
        id: "q4",
        title: "AMC renewal",
        quote_no: "QT/HO/26-27/0004",
        type: "AMC",
        sales_order: { id: "o2", order_no: "OC/HO/26-27/0002", status: "DRAFT" },
      }),
    ],
  }),
];

vi.mock("../../products/dms/sales/api/enquiries", async (importOriginal) => ({
  ...(await importOriginal<typeof enquiriesApi>()),
  fetchEnquiries: vi.fn(() => Promise.resolve(ENQUIRIES)),
  // Every quote of those enquiries, as `quotations/` sends them (2026-12-09).
  fetchQuotations: vi.fn(() => Promise.resolve(quotesOf(ENQUIRIES))),
}));

vi.mock("../../products/dms/sales/api/salesOrders", async (importOriginal) => ({
  ...(await importOriginal<typeof salesOrdersApi>()),
  convertToSalesOrder: vi.fn(() => Promise.resolve({ id: "o9" })),
  fetchSalesOrders: vi.fn(() => Promise.resolve([])),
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
const BASE = "/acme-motors/dms/sales/quotations";

/* jsdom has no `showModal()` / `close()` on <dialog>: enough for the Convert question. */
beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
    this.removeAttribute("open");
    this.dispatchEvent(new Event("close"));
  };
});

beforeEach(() => {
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

describe("Sales -> Quotations in the list format", () => {
  it("lists every quote of every enquiry, with type, customer and status", async () => {
    renderRoute({ path: BASE, children: screens });

    const table = await screen.findByRole("table");
    expect(within(table).getAllByRole("rowheader")).toHaveLength(5);
    expect(screen.getByText("5 quotations")).toBeInTheDocument();
    const amc = within(table).getByRole("rowheader", { name: /AMC yearly/ }).closest("tr")!;
    expect(within(amc).getByText("AMC")).toBeInTheDocument();
    expect(within(amc).getByText("Draft")).toBeInTheDocument();
    expect(within(amc).getByText("Agent: Suresh")).toBeInTheDocument();
    // A confirmed quote shows its sales order's number; so does a converted one.
    const won = within(table).getByRole("rowheader", { name: /STP 20 KLD/ }).closest("tr")!;
    expect(within(won).getByText("Confirmed")).toBeInTheDocument();
    expect(within(won).getByText("OC/HO/26-27/0001")).toBeInTheDocument();
    const renewal = within(table).getByRole("rowheader", { name: /AMC renewal/ }).closest("tr")!;
    expect(within(renewal).getByText("Sent")).toBeInTheDocument();
    expect(within(renewal).getByText("OC/HO/26-27/0002")).toBeInTheDocument();
    // The reference is always the enquiry's number.
    expect(within(renewal).getByText("ENQ/HO/26-27/0003")).toBeInTheDocument();
  });

  it("says a quote the customer turned down is rejected", async () => {
    renderRoute({ path: BASE, children: screens });

    const table = await screen.findByRole("table");
    const row = within(table).getByRole("rowheader", { name: /AMC rejected/ }).closest("tr")!;
    expect(within(row).getByText("Rejected")).toBeInTheDocument();
  });

  it("filters by type and is searched from the topbar", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "AMC" } });
    expect(within(screen.getByRole("table")).getAllByRole("rowheader")).toHaveLength(3);

    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "all" } });
    fireEvent.change(screen.getByPlaceholderText("Search quotations"), { target: { value: "blue" } });
    const rows = within(screen.getByRole("table")).getAllByRole("rowheader");
    expect(rows.map((row) => row.textContent)).toEqual([
      expect.stringContaining("STP 20 KLD"),
      expect.stringContaining("AMC rejected"),
    ]);
  });

  it("offers what each status allows (no Agent payout: Accounts records payouts, 2026-12-17)", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");
    const escape = () => fireEvent.keyDown(document.activeElement ?? document.body, { key: "Escape" });

    // Sent, not converted: revised (never edited, 2026-11-30), converted or rejected.
    expect(await menuOf("STP 10 KLD")).toEqual([
      "View",
      "Revise",
      "Convert to sales order",
      "Reject",
      "Delete",
    ]);
    escape();
    // A draft is edited (and sent from the form); nothing more yet.
    expect(await menuOf("AMC yearly")).toEqual(["View", "Edit", "Delete"]);
    escape();
    // Confirmed through its order: a record, reached through the order.
    expect(await menuOf("STP 20 KLD")).toEqual(["View", "Open sales order OC/HO/26-27/0001", "Delete"]);
    escape();
    // Converted: locked to its draft order.
    expect(await menuOf("AMC renewal")).toEqual(["View", "Open sales order OC/HO/26-27/0002", "Delete"]);
    escape();
    // Rejected on a closed enquiry: not reopened -- a new sale is a new enquiry.
    expect(await menuOf("AMC rejected")).toEqual(["View", "Delete"]);
  });

  it("lists a quote with no enquiry, by its customer and typed reference (2026-12-02)", async () => {
    vi.mocked(fetchQuotations).mockResolvedValueOnce([
      ...quotesOf(ENQUIRIES),
      quote({
        id: "q-loose",
        title: "Loose RO plant",
        quote_no: "QT/HO/26-27/0042",
        enquiry_id: null,
        customer_id: "c7",
        customer_name: "Sri Water",
        reference_no: "PO-77",
      }),
    ]);
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    const row = screen.getByRole("link", { name: "Loose RO plant" }).closest("tr")!;
    expect(within(row).getByText("Sri Water")).toBeInTheDocument();
    expect(within(row).getByText("PO-77")).toBeInTheDocument();

    // Revised, rejected, converted or deleted like any quote.
    fireEvent.keyDown(screen.getByRole("button", { name: "More actions for Loose RO plant" }), {
      key: "Enter",
    });
    const menu = await screen.findByRole("menu");
    expect(within(menu).getByRole("menuitem", { name: "Revise" })).not.toHaveAttribute("data-disabled");
    fireEvent.click(within(menu).getByRole("menuitem", { name: "Convert to sales order" }));
    fireEvent.click(await screen.findByRole("button", { name: "Convert" }));
    // Converted through its own address: no enquiry (step B, 2026-12-02).
    await vi.waitFor(() =>
      expect(vi.mocked(convertToSalesOrder)).toHaveBeenCalledWith("acme-motors", null, "q-loose"),
    );
  });

  it("converts a sent quote to a draft sales order and opens it", async () => {
    const { router } = renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.keyDown(screen.getByRole("button", { name: "More actions for STP 10 KLD" }), { key: "Enter" });
    fireEvent.click(await screen.findByRole("menuitem", { name: "Convert to sales order" }));
    fireEvent.click(await screen.findByRole("button", { name: "Convert" }));

    await vi.waitFor(() =>
      expect(router.state.location.pathname).toBe("/acme-motors/dms/sales/orders/o9"),
    );
    expect(vi.mocked(convertToSalesOrder)).toHaveBeenCalledWith("acme-motors", "e1", "q1");
  });

  it("opens a quote beside the list at its own address, with its items and the agent's commission", async () => {
    const { router } = renderRoute({ path: BASE, children: screens });

    fireEvent.click(await screen.findByRole("link", { name: "AMC yearly" }));
    expect(router.state.location.pathname).toBe(`${BASE}/q2`);

    const panel = screen.getByRole("complementary", { name: "AMC yearly" });
    expect(within(panel).getByText("ENQ/HO/26-27/0001 · Acme Foods")).toBeInTheDocument();

    fireEvent.click(within(panel).getByRole("tab", { name: "Items (1)" }));
    expect(within(panel).getByText("STP skid")).toBeInTheDocument();

    fireEvent.click(within(panel).getByRole("tab", { name: "Agent commission" }));
    const tab = within(panel).getByRole("tabpanel");
    expect(within(tab).getByText("₹1,000")).toBeInTheDocument(); // balance due
    expect(within(tab).getByText("UTR123")).toBeInTheDocument();
    // Read only in DMS: payouts are recorded in Accounts (2026-12-17).
    expect(within(tab).queryByRole("button", { name: "Record payout" })).not.toBeInTheDocument();
  });

  it("has no Agent commission tab for a quote without an agent", async () => {
    renderRoute({ path: `${BASE}/q1`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "STP 10 KLD" });
    expect(within(panel).queryByRole("tab", { name: "Agent commission" })).not.toBeInTheDocument();
  });
});
