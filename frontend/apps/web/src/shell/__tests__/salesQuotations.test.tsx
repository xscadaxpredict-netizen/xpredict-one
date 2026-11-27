/**
 * Sales -> Quotations in the shared list format (the owner, 2026-11-26): every
 * quote of every enquiry, a type filter, the topbar's search, a ⋮ per row, and
 * a quote opening beside the list with Details, Items and Agent commission.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as enquiriesApi from "../../products/dms/sales/api/enquiries";
import type { Enquiry, Quotation } from "../../products/dms/sales/api/types";
import DmsRoutes from "../../products/dms/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { me, ownerMembership } from "./factories";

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
    status: "QUOTE_SENT",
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
      contact_person: "Ravi",
      phone: "9000000001",
      email: "",
      address: "",
      pincode: "",
      created_at: "",
    },
    remarks: "",
    status: "PENDING",
    confirmed_quote_id: null,
    oc_number: null,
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
    status: "CONFIRMED",
    confirmed_quote_id: "q3",
    quotes: [
      quote({
        id: "q3",
        title: "STP 20 KLD",
        quote_no: "QT/HO/26-27/0002",
        status: "CONFIRMED",
        oc_number: "OC/HO/26-27/0001",
      }),
      // Confirmed once, then unconfirmed: the server keeps its number for
      // confirming again, but it is not an order now and shows none.
      quote({
        id: "q5",
        title: "AMC unconfirmed",
        quote_no: "AMC/HO/26-27/0003",
        type: "AMC",
        status: "QUOTE_SENT",
        site_id: "s1",
        reference_no: "OC/HO/26-27/0001",
        oc_number: "OC/HO/26-27/0009",
      }),
      quote({
        id: "q4",
        title: "AMC on the order",
        quote_no: "AMC/HO/26-27/0002",
        type: "AMC",
        status: "QUOTE_SENT",
        site_id: "s1",
        reference_no: "OC/HO/26-27/0001",
      }),
    ],
  }),
];

vi.mock("../../products/dms/sales/api/enquiries", async (importOriginal) => ({
  ...(await importOriginal<typeof enquiriesApi>()),
  fetchEnquiries: vi.fn(() => Promise.resolve(ENQUIRIES)),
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
    // The quote its enquiry was won on says so.
    const won = within(table).getByRole("rowheader", { name: /STP 20 KLD/ }).closest("tr")!;
    expect(within(won).getByText("Order confirmed")).toBeInTheDocument();
    // A confirmed quote shows its OC number; an AMC on an order shows the order's OC as its reference.
    expect(within(won).getByText("OC/HO/26-27/0001")).toBeInTheDocument();
    const onOrder = within(table).getByRole("rowheader", { name: /AMC on the order/ }).closest("tr")!;
    expect(within(onOrder).getByText("OC/HO/26-27/0001")).toBeInTheDocument();
  });

  it("shows no OC number on an AMC that was unconfirmed", async () => {
    renderRoute({ path: BASE, children: screens });

    const table = await screen.findByRole("table");
    const row = within(table).getByRole("rowheader", { name: /AMC unconfirmed/ }).closest("tr")!;
    expect(within(row).getByText("Sent")).toBeInTheDocument();
    expect(within(row).queryByText("OC/HO/26-27/0009")).not.toBeInTheDocument();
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
      expect.stringContaining("AMC unconfirmed"),
      expect.stringContaining("AMC on the order"),
    ]);
  });

  it("offers one Confirm while a quote can be confirmed, and Agent payout only with an agent", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    expect(await menuOf("STP 10 KLD")).toEqual(["View", "Edit", "Confirm", "Delete"]);
    fireEvent.keyDown(document.activeElement ?? document.body, { key: "Escape" });
    // An AMC on an open enquiry (no confirmed order yet) cannot be confirmed.
    expect(await menuOf("AMC yearly")).toEqual(["View", "Edit", "Agent payout", "Delete"]);
    fireEvent.keyDown(document.activeElement ?? document.body, { key: "Escape" });
    // An AMC on a confirmed order is confirmed with the same Confirm.
    expect(await menuOf("AMC on the order")).toEqual(["View", "Edit", "Confirm", "Delete"]);
    fireEvent.keyDown(document.activeElement ?? document.body, { key: "Escape" });
    expect(await menuOf("STP 20 KLD")).toEqual(["View", "Edit", "Delete"]);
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
    expect(within(tab).getByRole("button", { name: "Record payout" })).toBeInTheDocument();
  });

  it("has no Agent commission tab for a quote without an agent", async () => {
    renderRoute({ path: `${BASE}/q1`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "STP 10 KLD" });
    expect(within(panel).queryByRole("tab", { name: "Agent commission" })).not.toBeInTheDocument();
  });
});
