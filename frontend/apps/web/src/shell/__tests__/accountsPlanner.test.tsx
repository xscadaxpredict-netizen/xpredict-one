/**
 * Accounts -> Payables -> PAYMENT PLANNER (the owner, 2026-12-19). Everything
 * owed, soonest due first -- not first bought; the person ticks the bills, sets
 * how much, and Record payments makes one payment per vendor in one request.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as accountsApi from "../../products/accounts/api/accounts";
import { recordPaymentsBatch } from "../../products/accounts/api/accounts";
import type { PlannerBill } from "../../products/accounts/api/types";
import AccountsRoutes from "../../products/accounts/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { appAccess, me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

function due(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

function row(o: Partial<PlannerBill>): PlannerBill {
  return {
    bill_id: "b",
    bill_no: "BL/PUN/2627/0001",
    vendor_bill_no: "V-1",
    vendor_id: "v",
    vendor_name: "Vendor",
    payment_priority: "NORMAL",
    vendor_rating: 0,
    vendor_rating_count: 0,
    po_no: "",
    bill_date: "2026-11-01",
    credit_days: 30,
    due_date: due(10),
    days_left: 10,
    total: "1000.00",
    amount_paid: "0.00",
    balance_due: "1000.00",
    status: "OPEN",
    ...o,
  };
}

// The owner's example: C bought first with 45 days, A bought last with 20 days.
const BILLS = [
  row({ bill_id: "c", bill_no: "BL/C", vendor_id: "vc", vendor_name: "Vendor C", bill_date: "2026-11-15",
        credit_days: 45, due_date: due(12), days_left: 12, balance_due: "200000.00", total: "200000.00" }),
  row({ bill_id: "a", bill_no: "BL/A", vendor_id: "va", vendor_name: "Vendor A", bill_date: "2026-12-01",
        credit_days: 20, due_date: due(3), days_left: 3, balance_due: "80000.00", total: "80000.00",
        vendor_rating: 4.5, vendor_rating_count: 2 }),
  row({ bill_id: "b", bill_no: "BL/B", vendor_id: "vb", vendor_name: "Vendor B", bill_date: "2026-11-25",
        credit_days: 30, due_date: due(-2), days_left: -2, balance_due: "150000.00", total: "150000.00",
        payment_priority: "HIGH" }),
];

vi.mock("../../products/accounts/api/accounts", async (importOriginal) => ({
  ...(await importOriginal<typeof accountsApi>()),
  fetchPaymentPlanner: vi.fn(() => Promise.resolve(BILLS)),
  recordPaymentsBatch: vi.fn(() => Promise.resolve([])),
  fetchPayingBanks: vi.fn(() =>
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
const PATH = "/acme-motors/accounts/payables/planner";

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

const order = (table: HTMLElement) =>
  within(table)
    .getAllByRole("rowheader")
    .map((h) => h.textContent ?? "");

describe("Accounts -> Payment Planner", () => {
  it("lists soonest due first, overdue marked; other sorts on request", async () => {
    renderRoute({ path: PATH, children: screens });
    const table = await screen.findByRole("table");
    const names = order(table).map((t) => t.match(/Vendor [ABC]/)?.[0]);
    expect(names).toEqual(["Vendor B", "Vendor A", "Vendor C"]);
    expect(within(table).getByText("Overdue by 2 days")).toBeInTheDocument();
    expect(within(table).getByText("High priority")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Sort by"), { target: { value: "bought" } });
    expect(order(table).map((t) => t.match(/Vendor [ABC]/)?.[0])).toEqual([
      "Vendor C",
      "Vendor B",
      "Vendor A",
    ]);
  });

  it("records the bills ticked with the amounts typed, in one request", async () => {
    renderRoute({ path: PATH, children: screens });
    await screen.findByRole("table");

    fireEvent.click(screen.getByLabelText("Pay BL/A"));
    fireEvent.click(screen.getByLabelText("Pay BL/B"));
    fireEvent.change(screen.getByLabelText("Amount to pay on BL/B"), { target: { value: "50000" } });

    fireEvent.click(screen.getByRole("button", { name: /Record payments · 2 bills/ }));
    const dialog = await screen.findByRole("dialog", { name: "Record payments" });
    expect(within(dialog).getByText(/2 payments will be recorded/)).toBeInTheDocument();
    await waitFor(() => expect(within(dialog).getByLabelText(/Bank account/)).toHaveValue("bank1"));
    fireEvent.click(within(dialog).getByRole("button", { name: /^Record ₹/ }));

    await waitFor(() =>
      expect(vi.mocked(recordPaymentsBatch)).toHaveBeenCalledWith(
        "acme-motors",
        expect.objectContaining({
          bank_account_id: "bank1",
          allocations: [
            { bill_id: "a", amount: "80000.00" },
            { bill_id: "b", amount: "50000.00" },
          ],
        }),
      ),
    );
  });

  it("refuses more than a bill's balance due", async () => {
    renderRoute({ path: PATH, children: screens });
    await screen.findByRole("table");
    fireEvent.click(screen.getByLabelText("Pay BL/A"));
    fireEvent.change(screen.getByLabelText("Amount to pay on BL/A"), { target: { value: "90000" } });
    fireEvent.click(screen.getByRole("button", { name: /Record payments · 1 bill/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/more than BL\/A's balance due/);
    expect(vi.mocked(recordPaymentsBatch)).not.toHaveBeenCalled();
  });
});
