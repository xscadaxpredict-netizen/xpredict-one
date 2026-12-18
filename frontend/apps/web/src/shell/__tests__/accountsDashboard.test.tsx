/**
 * Accounts HOME, a company's STATEMENT, a credit note's PASSBOOK and the date +
 * company filters on the money pages (the owner, 2026-12-16).
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as accountsApi from "../../products/accounts/api/accounts";
import {
  fetchAccountsDashboard,
  fetchCustomerStatement,
} from "../../products/accounts/api/accounts";
import type {
  AccountsDashboard,
  CreditNote,
  CustomerStatement,
} from "../../products/accounts/api/types";
import AccountsRoutes from "../../products/accounts/routes";
import { periodRange } from "../../shared/components/PeriodFilter";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { appAccess, me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

const customerRow = (key: string, name: string, over: Record<string, unknown> = {}) => ({
  key,
  customer_id: key,
  name,
  invoice_count: 1,
  invoiced: "4130.00",
  received: "4130.00",
  credit_notes: "0.00",
  credit_applied: "0.00",
  refunded: "0.00",
  returns_count: 0,
  returns_value: "0.00",
  due: "0.00",
  unused_credit: "0.00",
  balance: "0.00",
  ...over,
});

const DASHBOARD = {
  date_from: "2026-04-01",
  date_to: "2027-03-31",
  receivables: { returns_pending: 1 },
  payables: { commissions_paid: "250.00", commissions_payable: "750.00" },
  customers: [
    customerRow("c2", "Bala Agencies", { received: "1000.00", due: "3130.00", balance: "3130.00" }),
    customerRow("c1", "Asha Traders", {
      credit_notes: "1180.00",
      refunded: "180.00",
      returns_count: 1,
      returns_value: "1180.00",
      unused_credit: "1000.00",
      balance: "-1000.00",
    }),
  ],
  vendors: [
    { key: "v1", vendor_id: "v1", name: "Pipe House", bill_count: 2, billed: "5000.00",
      paid: "2000.00", due: "3000.00", expenses: "0.00" },
  ],
} as unknown as AccountsDashboard;

const STATEMENT = {
  customer: "c1",
  name: "Asha Traders",
  date_from: null,
  date_to: null,
  opening_balance: "0.00",
  total_debit: "4310.00",
  total_credit: "5310.00",
  closing_balance: "-1000.00",
  entries: [
    { kind: "invoice", date: "2026-12-10", reference: "IN/PUN/2627/0001", detail: "Invoice",
      debit: "4130.00", credit: "0.00", amount: null, record_id: "i1", balance: "4130.00" },
    { kind: "payment", date: "2026-12-11", reference: "PR/0001", detail: "Payment received",
      debit: "0.00", credit: "4130.00", amount: null, record_id: "p1", balance: "0.00" },
    { kind: "return", date: "2026-12-12", reference: "SR/0001", detail: "Goods returned",
      debit: "0.00", credit: "0.00", amount: "1180.00", record_id: "sr1", balance: "0.00" },
    { kind: "credit_note", date: "2026-12-12", reference: "CN/0001", detail: "Credit note",
      debit: "0.00", credit: "1180.00", amount: null, record_id: "cn1", balance: "-1180.00" },
    { kind: "refund", date: "2026-12-13", reference: "CN/0001", detail: "Refund paid · Cash",
      debit: "180.00", credit: "0.00", amount: null, record_id: "cn1", balance: "-1000.00" },
  ],
} as unknown as CustomerStatement;

const NOTE = {
  id: "cn1",
  credit_note_no: "CN/PUN/26-27/0001",
  status: "CLOSED",
  credit_date: "2026-12-12",
  customer_id: "c1",
  invoice_id: "i1",
  invoice_no: "IN/PUN/2627/0001",
  sales_return_id: "sr1",
  return_no: "SR/PUN/26-27/0001",
  buyer_name: "Asha Traders",
  tax_mode: "INTRA",
  total: "1180.00",
  credits_used: "1180.00",
  balance_remaining: "0.00",
  items: [],
  applications: [
    { id: "a2", kind: "REFUND", invoice_id: null, invoice_no: "", bank_account_id: null,
      bank_account_name: "", payment_mode: "CASH", reference_no: "", applied_date: "2026-12-14",
      amount: "180.00", notes: "", created_at: "2026-12-14T10:00:00Z" },
    { id: "a1", kind: "INVOICE_CREDIT", invoice_id: "i2", invoice_no: "IN/PUN/2627/0002",
      bank_account_id: null, bank_account_name: "", payment_mode: "", reference_no: "",
      applied_date: "2026-12-13", amount: "1000.00", notes: "", created_at: "2026-12-13T10:00:00Z" },
  ],
} as unknown as CreditNote;

const OTHER_NOTE = {
  ...NOTE,
  status: "OPEN",
  credits_used: "0.00",
  balance_remaining: "1180.00",
  id: "cn2",
  credit_note_no: "CN/PUN/26-27/0002",
  credit_date: "2025-06-01",
  customer_id: "c2",
  buyer_name: "Bala Agencies",
  applications: [],
} as unknown as CreditNote;

vi.mock("../../products/accounts/api/accounts", async (importOriginal) => ({
  ...(await importOriginal<typeof accountsApi>()),
  fetchAccountsDashboard: vi.fn(() => Promise.resolve(DASHBOARD)),
  fetchCustomerStatement: vi.fn(() => Promise.resolve(STATEMENT)),
  fetchCreditNotes: vi.fn(() => Promise.resolve([NOTE, OTHER_NOTE])),
  fetchAccountsInvoices: vi.fn(() => Promise.resolve([])),
  fetchAccountsBankAccounts: vi.fn(() => Promise.resolve([])),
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

const screens = [{ path: "accounts/*", element: <AccountsRoutes /> }];

beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
    this.removeAttribute("open");
    this.dispatchEvent(new Event("close"));
  };
  vi.clearAllMocks();
  const owner = ownerMembership();
  vi.mocked(fetchMe).mockResolvedValue(
    me({ memberships: [{ ...owner, apps: [...owner.apps, appAccess("accounts")] }] }),
  );
  window.localStorage.clear();
  useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
});

describe("periodRange", () => {
  const today = new Date(2026, 11, 16); // 16 Dec 2026
  const at = (period: string) =>
    periodRange({ period, from: "", to: "", company: "" } as never, today);

  it("knows India's financial year and the months", () => {
    expect(at("this_fy")).toEqual({ from: "2026-04-01", to: "2027-03-31" });
    expect(at("last_fy")).toEqual({ from: "2025-04-01", to: "2026-03-31" });
    expect(at("this_month")).toEqual({ from: "2026-12-01", to: "2026-12-31" });
    expect(at("last_month")).toEqual({ from: "2026-11-01", to: "2026-11-30" });
    expect(at("this_quarter")).toEqual({ from: "2026-10-01", to: "2026-12-31" });
    expect(at("all")).toEqual({});
  });

  it("in January the financial year is the one that began last April", () => {
    const jan = periodRange(
      { period: "this_fy", from: "", to: "", company: "" },
      new Date(2027, 0, 5),
    );
    expect(jan).toEqual({ from: "2026-04-01", to: "2027-03-31" });
  });
});

describe("Accounts Home", () => {
  it("shows company-wise figures, asks for this financial year, and narrows to one company", async () => {
    renderRoute({ path: "/acme-motors/accounts/dashboard", children: screens });
    await screen.findByRole("link", { name: "Bala Agencies" });

    const filters = vi.mocked(fetchAccountsDashboard).mock.calls[0]?.[1];
    expect(filters?.date_from).toMatch(/^\d{4}-04-01$/);

    expect(screen.getByRole("link", { name: /Amount due: ₹3,130.00/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Refunded: ₹180.00/ })).toBeInTheDocument();
    expect(screen.getByText("₹1,000.00 Cr")).toBeInTheDocument(); // we owe Asha
    expect(screen.getByText("1 not yet received")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Agent commissions: ₹250.00/ })).toHaveTextContent(
      "₹750.00 payable now",
    );

    fireEvent.change(screen.getByLabelText("Company", { selector: "#accounts-home-company" }), {
      target: { value: "c1" },
    });
    expect(screen.queryByRole("link", { name: "Bala Agencies" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Amount due: ₹0.00/ })).toBeInTheDocument();
  });

  it("a customer opens its statement for the same dates", async () => {
    renderRoute({ path: "/acme-motors/accounts/dashboard", children: screens });
    fireEvent.click(await screen.findByRole("link", { name: "Asha Traders" }));
    await screen.findByRole("heading", { name: "Asha Traders — Statement" });
    const asked = vi.mocked(fetchCustomerStatement).mock.calls[0]?.[1];
    expect(asked?.customer).toBe("c1");
    expect(asked?.date_from).toMatch(/-04-01$/);
  });
});

describe("Statement", () => {
  it("is a passbook: running balance, and adjustments / returns marked as moving nothing", async () => {
    renderRoute({
      path: "/acme-motors/accounts/dashboard/statement/c1",
      children: screens,
    });
    const table = await screen.findByRole("table", { name: "Asha Traders statement" });
    const rows = within(table).getAllByRole("row");
    expect(rows[1]).toHaveTextContent("Balance brought forward");
    expect(rows[2]).toHaveTextContent("₹4,130.00 Dr");
    expect(rows[4]).toHaveTextContent("no change to the balance");
    expect(rows[6]).toHaveTextContent("Refund");
    expect(rows[6]).toHaveTextContent("₹1,000.00 Cr");
    expect(within(table).getByRole("link", { name: "IN/PUN/2627/0001" })).toHaveAttribute(
      "href",
      "/acme-motors/accounts/sales/invoices/i1",
    );
  });
});

describe("Credit note history", () => {
  it("sums up raised / adjusted / refunded / left and lists each entry with the balance after", async () => {
    renderRoute({ path: "/acme-motors/accounts/sales/credit-notes/cn1", children: screens });
    fireEvent.click(await screen.findByRole("tab", { name: "History (3)" }));
    const summary = await screen.findByLabelText("CN/PUN/26-27/0001 summary");
    expect(summary).toHaveTextContent("Adjusted₹1,000.00");
    expect(summary).toHaveTextContent("Refunded₹180.00");
    expect(summary).toHaveTextContent("Left to use₹0.00");
    // Closed: nothing left, so no buttons to use it.
    expect(screen.queryByRole("button", { name: "Adjust against an invoice" })).not.toBeInTheDocument();

    const list = screen.getByRole("list", { name: "CN/PUN/26-27/0001 history" });
    const items = within(list).getAllByRole("listitem");
    expect(items[0]).toHaveTextContent("Credit note raised");
    expect(items[0]).toHaveTextContent("+ ₹1,180.00");
    expect(items[1]).toHaveTextContent("Adjusted against IN/PUN/2627/0002");
    expect(items[1]).toHaveTextContent("Balance ₹180.00");
    expect(items[2]).toHaveTextContent("Refunded to customer");
    expect(items[2]).toHaveTextContent("Cash");
    expect(items[2]).toHaveTextContent("Balance ₹0.00");
  });

  it("an open note offers Adjust and Refund right in its history", async () => {
    renderRoute({ path: "/acme-motors/accounts/sales/credit-notes/cn2", children: screens });
    fireEvent.click(await screen.findByRole("tab", { name: "History (1)" }));
    fireEvent.click(await screen.findByRole("button", { name: "Adjust against an invoice" }));
    expect(
      await screen.findByRole("dialog", { name: /Adjust CN\/PUN\/26-27\/0002 against an invoice/ }),
    ).toBeInTheDocument();
  });
});

describe("Date and company filters", () => {
  it("narrow the credit notes list", async () => {
    renderRoute({ path: "/acme-motors/accounts/sales/credit-notes", children: screens });
    await screen.findByRole("link", { name: "CN/PUN/26-27/0002" });

    fireEvent.change(screen.getByLabelText("Company"), { target: { value: "c1" } });
    expect(screen.queryByRole("link", { name: "CN/PUN/26-27/0002" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "CN/PUN/26-27/0001" })).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Company"), { target: { value: "" } });
    fireEvent.change(screen.getByLabelText("Date"), { target: { value: "custom" } });
    fireEvent.change(screen.getByLabelText("From date"), { target: { value: "2026-01-01" } });
    await waitFor(() =>
      expect(screen.queryByRole("link", { name: "CN/PUN/26-27/0002" })).not.toBeInTheDocument(),
    );
    expect(screen.getByText("1 credit note")).toBeInTheDocument();
  });
});
