/**
 * QUOTE VALIDITY on Sales -> Quotations (the owner, 2026-11-30): a Sent quote
 * shows when it expires and reads "Expired" once past -- the SERVER's word
 * (`days_left`, `is_expired`), never stored. An expired quote is not converted
 * (revise it); the filter finds expired ones and those expiring within 7 days.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { quotesOf } from "./salesQuotes";
import { fireEvent, screen, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as enquiriesApi from "../../products/dms/sales/api/enquiries";
import type * as salesOrdersApi from "../../products/dms/sales/api/salesOrders";
import type { Enquiry, Quotation } from "../../products/dms/sales/api/types";
import DmsRoutes from "../../products/dms/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { aCustomer, me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

function quote(overrides: Partial<Quotation>): Quotation {
  return {
    id: "q1",
    title: "Fresh quote",
    quote_no: "QT/HO/26-27/0001",
    amount: 100000,
    date: "2026-12-01",
    type: "STANDARD",
    status: "SENT",
    sales_order: null,
    validity_days: 30,
    sent_on: "2026-12-01",
    valid_until: "2026-12-31",
    days_left: 20,
    is_expired: false,
    items: [],
    terms: "",
    selected_bank_id: "",
    ...overrides,
  } as Quotation;
}

const QUOTES = [
  quote({}),
  quote({
    id: "q2",
    title: "Nearly due",
    quote_no: "QT/HO/26-27/0002",
    valid_until: "2026-12-15",
    days_left: 4,
  }),
  quote({
    id: "q3",
    title: "Gone stale",
    quote_no: "QT/HO/26-27/0003",
    validity_days: 15,
    valid_until: "2026-11-25",
    days_left: -16,
    is_expired: true,
  }),
  quote({
    id: "q4",
    title: "Still a draft",
    quote_no: "QT/HO/26-27/0004",
    status: "DRAFT",
    sent_on: null,
    valid_until: null,
    days_left: null,
    validity_days: 45,
  }),
];

const ENQUIRY: Enquiry = {
  id: "e1",
  enquiry_no: "ENQ/HO/26-27/0001",
  customer_id: "c1",
  customer_name: "Acme Foods",
  customer: aCustomer(),
  remarks: "",
  status: "QUOTED",
  confirmed_quote_id: null,
  contact_id: null,
  contact: null,
  oc_number: null,
  sales_order: null,
  followups: [],
  quotes: QUOTES,
  created_at: "2026-11-20T10:00:00Z",
  updated_at: "2026-11-20T10:00:00Z",
};

vi.mock("../../products/dms/sales/api/enquiries", async (importOriginal) => ({
  ...(await importOriginal<typeof enquiriesApi>()),
  fetchEnquiries: vi.fn(() => Promise.resolve([ENQUIRY])),
  // Every quote of those enquiries, as `quotations/` sends them (2026-12-09).
  fetchQuotations: vi.fn(() => Promise.resolve(quotesOf([ENQUIRY]))),
}));

vi.mock("../../products/dms/sales/api/salesOrders", async (importOriginal) => ({
  ...(await importOriginal<typeof salesOrdersApi>()),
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

beforeEach(() => {
  vi.mocked(fetchMe).mockResolvedValue(me({ memberships: [ownerMembership()] }));
  window.localStorage.clear();
  useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
});

function rowOf(title: string) {
  return within(screen.getByRole("table")).getByRole("rowheader", { name: new RegExp(title) }).closest("tr")!;
}

function shownTitles() {
  return within(screen.getByRole("table"))
    .getAllByRole("rowheader")
    .map((row) => row.querySelector("a")?.textContent);
}

describe("Quote validity", () => {
  it("says when a sent quote expires, and Expired once it has", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    expect(within(rowOf("Fresh quote")).getByText("Sent")).toBeInTheDocument();
    expect(within(rowOf("Fresh quote")).getByText("Expires 31 Dec 2026")).toBeInTheDocument();
    expect(within(rowOf("Gone stale")).getByText("Expired")).toBeInTheDocument();
    expect(within(rowOf("Gone stale")).getByText("Expired 25 Nov 2026")).toBeInTheDocument();
    // A draft has no validity dates yet.
    expect(within(rowOf("Still a draft")).queryByText(/Expire/)).not.toBeInTheDocument();
  });

  it("filters Expired, and those expiring within 7 days", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "EXPIRED" } });
    expect(shownTitles()).toEqual(["Gone stale"]);
    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "EXPIRING" } });
    expect(shownTitles()).toEqual(["Nearly due"]);
  });

  it("greys Convert on an expired quote and says to revise it", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.keyDown(screen.getByRole("button", { name: "More actions for Gone stale" }), { key: "Enter" });
    const menu = await screen.findByRole("menu");
    expect(within(menu).getByRole("menuitem", { name: "Convert to sales order" })).toHaveAttribute(
      "data-disabled",
    );
    expect(within(menu).getByRole("menuitem", { name: "Revise" })).not.toHaveAttribute("data-disabled");
    expect(within(menu).getByText(/Expired on 25 Nov 2026: revise it/)).toBeInTheDocument();
  });

  it("shows the term and the last valid day on the quote's panel", async () => {
    renderRoute({ path: `${BASE}/q3`, children: screens });
    const panel = await screen.findByRole("complementary", { name: "Gone stale" });

    expect(within(panel).getByText("Net 15")).toBeInTheDocument();
    expect(within(panel).getByText("25 Nov 2026 (Expired)")).toBeInTheDocument();
  });

  it("a draft's panel says how long it will hold once sent", async () => {
    renderRoute({ path: `${BASE}/q4`, children: screens });
    const panel = await screen.findByRole("complementary", { name: "Still a draft" });

    expect(within(panel).getByText("Net 45")).toBeInTheDocument();
    expect(within(panel).getByText("45 days from the day it is sent")).toBeInTheDocument();
  });
});
