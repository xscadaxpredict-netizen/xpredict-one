/**
 * Accounts -> SALES RETURNS and CREDIT NOTES (the owner, 2026-12-15).
 * Marking a return received raises its credit note (and is confirmed first, as
 * it moves money). A credit note is used by APPLYING it to the same customer's
 * unpaid invoice or REFUNDING it -- both in the app's own dialog style -- and
 * is voided only with a reason.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as accountsApi from "../../products/accounts/api/accounts";
import {
  applyCreditToInvoice,
  createSalesReturn,
  receiveSalesReturn,
  refundCreditNote,
  voidCreditNote,
} from "../../products/accounts/api/accounts";
import type { CreditNote, SalesReturn } from "../../products/accounts/api/types";
import type { Invoice } from "../../products/dms/sales/api/types";
import AccountsRoutes from "../../products/accounts/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { appAccess, me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

/** Raised from a return on a PAID invoice: ₹1,180, nothing used. */
const NOTE = {
  id: "cn1",
  credit_note_no: "CN/PUN/26-27/0001",
  status: "OPEN",
  credit_date: "2026-12-15",
  customer_id: "c1",
  invoice_id: "i1",
  invoice_no: "INV/PUN/2627/0001",
  sales_return_id: "sr1",
  return_no: "SR/PUN/26-27/0001",
  reason: "Damaged",
  buyer_name: "Kumar Farms",
  total: "1180.00",
  credits_used: "0.00",
  balance_remaining: "1180.00",
  items: [],
  applications: [],
} as unknown as CreditNote;

const invoice = (id: string, no: string, company: string, status: string, due: string) =>
  ({
    id,
    invoice_no: no,
    invoice_date: "2026-12-10",
    company_id: company,
    buyer_name: "x",
    status,
    total: "4130.00",
    balance_due: due,
  }) as unknown as Invoice;

const LINES = [
  { id: "l1", product_id: "p1", description: "Pump", hsn: "8413", unit: "nos", quantity: 2,
    rate: "1000.00", gst_rate: "18.00" },
  { id: "l2", product_id: "p2", description: "Filter", hsn: "8421", unit: "nos", quantity: 2,
    rate: "500.00", gst_rate: "18.00" },
];

const INVOICES = [
  {
    ...invoice("i1", "INV/PUN/2627/0001", "c1", "PAID", "0.00"),
    tax_mode: "INTRA",
    total: "3540.00",
    buyer_name: "Kumar Farms",
    items: LINES,
  } as unknown as Invoice,
  invoice("i2", "INV/PUN/2627/0002", "c1", "SENT", "500.00"),
  invoice("i3", "INV/PUN/2627/0003", "c2", "SENT", "900.00"),
];

const DRAFT_RETURN = {
  id: "sr1",
  return_no: "SR/PUN/26-27/0001",
  status: "DRAFT",
  return_date: "2026-12-15",
  invoice_id: "i1",
  invoice_no: "INV/PUN/2627/0001",
  order_no: "",
  customer_name: "Kumar Farms",
  reason: "Damaged",
  notes: "",
  credit_note_count: 0,
  credit_note: null,
  items: [],
} as unknown as SalesReturn;

vi.mock("../../products/accounts/api/accounts", async (importOriginal) => ({
  ...(await importOriginal<typeof accountsApi>()),
  fetchCreditNotes: vi.fn(() => Promise.resolve([NOTE])),
  fetchSalesReturns: vi.fn(() => Promise.resolve([DRAFT_RETURN])),
  fetchAccountsInvoices: vi.fn(() => Promise.resolve(INVOICES)),
  receiveSalesReturn: vi.fn(() => Promise.resolve(DRAFT_RETURN)),
  createSalesReturn: vi.fn(() => Promise.resolve(DRAFT_RETURN)),
  fetchAccountsSalesOrders: vi.fn(() => Promise.resolve([])),
  applyCreditToInvoice: vi.fn(() => Promise.resolve(NOTE)),
  refundCreditNote: vi.fn(() => Promise.resolve(NOTE)),
  voidCreditNote: vi.fn(() => Promise.resolve(NOTE)),
  fetchAccountsBankAccounts: vi.fn(() =>
    Promise.resolve([
      { id: "bank1", bank_name: "HDFC", account_no: "0001", ifsc_code: "HDFC0001",
        is_default: true, is_active: true },
    ]),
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

const screens = [{ path: "accounts/*", element: <AccountsRoutes /> }];
const NOTES_PATH = "/acme-motors/accounts/sales/credit-notes";
const RETURNS_PATH = "/acme-motors/accounts/sales/returns";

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

async function choose(name: string, item: string) {
  fireEvent.keyDown(screen.getByRole("button", { name: `More actions for ${name}` }), {
    key: "Enter",
  });
  const menu = await screen.findByRole("menu");
  fireEvent.click(within(menu).getByRole("menuitem", { name: item }));
}

describe("Accounts -> Credit notes", () => {
  it("applies only to the same customer's unpaid invoices, up to what is due", async () => {
    renderRoute({ path: NOTES_PATH, children: screens });
    await screen.findByRole("table");
    await choose("CN/PUN/26-27/0001", "Adjust against invoice");

    const dialog = await screen.findByRole("dialog", { name: /Adjust CN\/PUN\/26-27\/0001/ });
    const invoiceBox = within(dialog).getByLabelText(/Invoice/);
    const options = within(invoiceBox).getAllByRole("option").map((o) => o.textContent);
    expect(options).toHaveLength(2); // the placeholder + INV/0002 (paid i1, other customer's i3 left out)
    expect(options[1]).toContain("INV/PUN/2627/0002");

    fireEvent.change(invoiceBox, { target: { value: "i2" } });
    expect(within(dialog).getByLabelText(/Amount to apply/)).toHaveValue(500);
    fireEvent.click(within(dialog).getByRole("button", { name: "Adjust credit" }));
    await waitFor(() =>
      expect(vi.mocked(applyCreditToInvoice)).toHaveBeenCalledWith("acme-motors", "cn1", {
        invoice_id: "i2",
        amount: "500.00",
        notes: "",
      }),
    );
  });

  it("records a refund from the bank account", async () => {
    renderRoute({ path: NOTES_PATH, children: screens });
    await screen.findByRole("table");
    await choose("CN/PUN/26-27/0001", "Refund to customer");

    const dialog = await screen.findByRole("dialog", { name: /Refund CN\/PUN\/26-27\/0001/ });
    expect(within(dialog).getByLabelText(/Refund amount/)).toHaveValue(1180);
    await waitFor(() => expect(within(dialog).getByLabelText(/Bank account/)).toHaveValue("bank1"));
    fireEvent.change(within(dialog).getByLabelText(/Reference/), { target: { value: "UTR9" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Record refund" }));
    await waitFor(() =>
      expect(vi.mocked(refundCreditNote)).toHaveBeenCalledWith("acme-motors", "cn1", {
        amount: "1180.00",
        bank_account_id: "bank1",
        payment_mode: "BANK_TRANSFER",
        reference_no: "UTR9",
        notes: "",
      }),
    );
  });

  it("voids only with a reason", async () => {
    renderRoute({ path: NOTES_PATH, children: screens });
    await screen.findByRole("table");
    await choose("CN/PUN/26-27/0001", "Void");

    fireEvent.click(await screen.findByRole("button", { name: "Void credit note" }));
    expect(await screen.findByText(/Say why it is voided/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/Reason/), { target: { value: "Raised twice" } });
    fireEvent.click(screen.getByRole("button", { name: "Void credit note" }));
    await waitFor(() =>
      expect(vi.mocked(voidCreditNote)).toHaveBeenCalledWith("acme-motors", "cn1", "Raised twice"),
    );
  });
});

describe("Accounts -> Sales returns", () => {
  it("Mark received says what it will do, then raises the credit note", async () => {
    renderRoute({ path: RETURNS_PATH, children: screens });
    await screen.findByRole("table");
    await choose("SR/PUN/26-27/0001", "Mark received");

    expect(await screen.findByText(/A credit note is raised for the returned goods/)).toBeInTheDocument();
    expect(vi.mocked(receiveSalesReturn)).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Mark received" }));
    await waitFor(() =>
      expect(vi.mocked(receiveSalesReturn)).toHaveBeenCalledWith("acme-motors", "sr1"),
    );
  });
});

describe("Accounts -> credit note and return menus (2026-12-16)", () => {
  it("a closed credit note's menu still opens, with View details", async () => {
    const { fetchCreditNotes } = await import("../../products/accounts/api/accounts");
    vi.mocked(fetchCreditNotes).mockResolvedValueOnce([
      { ...NOTE, status: "CLOSED", credits_used: "1180.00", balance_remaining: "0.00" },
    ]);
    renderRoute({ path: NOTES_PATH, children: screens });
    await screen.findByRole("table");
    fireEvent.keyDown(screen.getByRole("button", { name: "More actions for CN/PUN/26-27/0001" }), {
      key: "Enter",
    });
    const menu = await screen.findByRole("menu");
    expect(within(menu).getAllByRole("menuitem").map((i) => i.textContent)).toEqual(["View details"]);
  });
});

describe("New Sales Return against an invoice (2026-12-16)", () => {
  it("takes only the invoice's lines, and shows what the return takes off", async () => {
    renderRoute({ path: `${RETURNS_PATH}/new?invoice=i1`, children: screens });

    const pump = await screen.findByLabelText("Return quantity of Pump");
    expect(screen.queryByRole("button", { name: /Add Line/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Remove line" })).not.toBeInTheDocument();
    // The other return (sr1, a draft) has no lines, so everything is left.
    expect(pump).toHaveValue(2);

    // HSN has its own column, not clubbed with the name (2026-12-16).
    const pumpRow = pump.closest("tr") as HTMLElement;
    expect(within(pumpRow).getAllByRole("cell")[1]).toHaveTextContent(/^8413$/);
    // The invoice decides the order: locked, here a standalone invoice's "none".
    const order = screen.getByLabelText("Sales Order (optional)");
    expect(order).toHaveAttribute("readonly");
    expect(order).toHaveValue("None — a standalone invoice");

    fireEvent.change(pump, { target: { value: "1" } });
    fireEvent.change(screen.getByLabelText("Return quantity of Filter"), { target: { value: "0" } });
    const breakdown = screen.getByLabelText("Credit breakdown");
    expect(within(breakdown).getByText("Taxable value returned").nextSibling).toHaveTextContent(/1,000/);
    expect(within(breakdown).getByText("CGST").nextSibling).toHaveTextContent(/90/);
    expect(within(breakdown).getByText("Credit (taken off)").nextSibling).toHaveTextContent(/1,180/);
    expect(within(breakdown).getByText("After this return").nextSibling).toHaveTextContent(/2,360/);

    fireEvent.change(pump, { target: { value: "3" } });
    fireEvent.click(screen.getByRole("button", { name: "Create Sales Return" }));
    expect(await screen.findByText(/only 2 of 2 are left to return/)).toBeInTheDocument();
    expect(vi.mocked(createSalesReturn)).not.toHaveBeenCalled();

    fireEvent.change(pump, { target: { value: "1" } });
    fireEvent.click(screen.getByRole("button", { name: "Create Sales Return" }));
    await waitFor(() => expect(vi.mocked(createSalesReturn)).toHaveBeenCalled());
    const payload = vi.mocked(createSalesReturn).mock.calls[0]![1];
    expect(payload.items).toEqual([
      expect.objectContaining({ invoice_item_id: "l1", quantity: 1, rate: "1000.00" }),
    ]);
  });
});

