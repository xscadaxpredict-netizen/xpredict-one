/**
 * Accounts -> PAYMENTS MADE (the owner, 2026-12-15).
 * A payment goes to ONE vendor against their open bills, the parts adding up to
 * the amount paid (Record payment on a bill fills it in). Recorded once and only
 * voided after, with a reason.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as accountsApi from "../../products/accounts/api/accounts";
import {
  fetchOpenBills,
  recordPaymentMade,
  voidPaymentMade,
} from "../../products/accounts/api/accounts";
import type { Bill, PaymentMade } from "../../products/accounts/api/types";
import AccountsRoutes from "../../products/accounts/routes";
import type * as purchaseApi from "../../products/dms/purchase/api/purchase";
import type { Vendor } from "../../products/dms/purchase/api/types";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { appAccess, me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

/** An open bill of Apex's: ₹2,360, nothing paid. */
const OPEN_BILL = {
  id: "b1",
  bill_no: "BL/PUN/2627/0001",
  vendor_bill_no: "INV-77",
  status: "OPEN",
  bill_date: "2026-12-15",
  vendor_id: "v1",
  vendor_name: "Apex Pumps Pvt Ltd",
  purchase_order_id: null,
  po_no: "",
  total: "2360.00",
  amount_paid: "0.00",
  balance_due: "2360.00",
  items: [],
} as unknown as Bill;

const SECOND_BILL = {
  ...OPEN_BILL,
  id: "b2",
  bill_no: "BL/PUN/2627/0002",
  vendor_bill_no: "INV-78",
  total: "1000.00",
  balance_due: "1000.00",
} as unknown as Bill;

function payment(overrides: Partial<PaymentMade> = {}): PaymentMade {
  return {
    id: "pm1",
    payment_no: "PM/PUN/2627/0001",
    status: "RECORDED",
    payment_date: "2026-12-15",
    vendor_id: "v1",
    vendor_name: "Apex Pumps Pvt Ltd",
    amount: "2360.00",
    bank_charges: "0.00",
    mode: "BANK_TRANSFER",
    reference_no: "UTR-1",
    paid_through: "BANK",
    bank_account_id: "bank1",
    bank_account_label: "HDFC — 0001",
    notes: "",
    voided_at: null,
    void_reason: "",
    allocations: [
      {
        id: "a1",
        bill_id: "b1",
        bill_no: "BL/PUN/2627/0001",
        vendor_bill_no: "INV-77",
        bill_date: "2026-12-15",
        bill_total: "2360.00",
        amount: "2360.00",
      },
    ],
    territory_id: "t1",
    created_at: "2026-12-15T10:00:00Z",
    updated_at: "2026-12-15T10:00:00Z",
    ...overrides,
  };
}

const PAYMENTS = [
  payment(),
  payment({ id: "pm2", payment_no: "PM/PUN/2627/0002", status: "VOID", void_reason: "Bounced" }),
];

vi.mock("../../products/accounts/api/accounts", async (importOriginal) => ({
  ...(await importOriginal<typeof accountsApi>()),
  fetchPaymentsMade: vi.fn(() => Promise.resolve(PAYMENTS)),
  fetchOpenBills: vi.fn(() => Promise.resolve([OPEN_BILL, SECOND_BILL])),
  recordPaymentMade: vi.fn(() => Promise.resolve(PAYMENTS[0])),
  voidPaymentMade: vi.fn(() => Promise.resolve(PAYMENTS[0])),
  fetchPayingBanks: vi.fn(() =>
    Promise.resolve([
      { id: "bank1", bank_name: "HDFC", account_no: "0001", ifsc_code: "HDFC0001",
        is_default: true, is_active: true },
    ]),
  ),
}));

vi.mock("../../products/dms/purchase/api/purchase", async (importOriginal) => ({
  ...(await importOriginal<typeof purchaseApi>()),
  fetchVendors: vi.fn(() =>
    Promise.resolve([
      { id: "v1", name: "Apex Pumps Pvt Ltd", company_name: "Apex Pumps Pvt Ltd",
        source_of_supply: "Maharashtra", mobile: "", work_phone: "", email: "", status: "ACTIVE" },
    ] as unknown as Vendor[]),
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
const PAYMENTS_PATH = "/acme-motors/accounts/payables/payments";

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
  // The owner, subscribed to Accounts.
  const owner = ownerMembership();
  vi.mocked(fetchMe).mockResolvedValue(
    me({ memberships: [{ ...owner, apps: [...owner.apps, appAccess("accounts")] }] }),
  );
  window.localStorage.clear();
  useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
});

async function menuOf(name: string) {
  fireEvent.keyDown(screen.getByRole("button", { name: `More actions for ${name}` }), {
    key: "Enter",
  });
  const menu = await screen.findByRole("menu");
  return within(menu).getAllByRole("menuitem");
}

const escape = () => fireEvent.keyDown(document.activeElement ?? document.body, { key: "Escape" });

describe("Accounts -> Payments Made", () => {
  it("lists payments with the bills they paid; Void only on a recorded one", async () => {
    renderRoute({ path: PAYMENTS_PATH, children: screens });

    const table = await screen.findByRole("table");
    expect(within(table).getAllByRole("rowheader")).toHaveLength(2);
    expect(within(table).getByRole("rowheader", { name: /PM\/PUN\/2627\/0001/ })).toHaveTextContent(
      "BL/PUN/2627/0001",
    );
    expect((await menuOf("PM/PUN/2627/0001")).map((i) => i.textContent)).toEqual([
      "View details",
      "Void",
    ]);
    escape();
    expect((await menuOf("PM/PUN/2627/0002")).map((i) => i.textContent)).toEqual([
      "View details",
    ]);
  });

  it("voids a payment with its reason", async () => {
    renderRoute({ path: PAYMENTS_PATH, children: screens });
    await screen.findByRole("table");

    fireEvent.click((await menuOf("PM/PUN/2627/0001")).find((i) => i.textContent === "Void")!);
    fireEvent.click(await screen.findByRole("button", { name: "Void payment" }));
    expect(await screen.findByText(/Say why it is voided/)).toBeInTheDocument();
    expect(vi.mocked(voidPaymentMade)).not.toHaveBeenCalled();

    fireEvent.change(screen.getByLabelText(/Reason/), { target: { value: "Bounced" } });
    fireEvent.click(screen.getByRole("button", { name: "Void payment" }));
    await waitFor(() =>
      expect(vi.mocked(voidPaymentMade)).toHaveBeenCalledWith("acme-motors", "pm1", "Bounced"),
    );
  });

  it("opens a payment beside the list with the bills it settled", async () => {
    renderRoute({ path: `${PAYMENTS_PATH}/pm1`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "PM/PUN/2627/0001" });
    expect(within(panel).getByText("HDFC — 0001")).toBeInTheDocument();
    fireEvent.click(within(panel).getByRole("tab", { name: "Bills (1)" }));
    expect(within(panel).getByRole("link", { name: "BL/PUN/2627/0001" })).toBeInTheDocument();
  });

  it("shows History as a passbook: paid, each bill settled, and the void", async () => {
    renderRoute({ path: `${PAYMENTS_PATH}/pm2`, children: screens });
    const panel = await screen.findByRole("complementary", { name: "PM/PUN/2627/0002" });
    fireEvent.click(within(panel).getByRole("tab", { name: "History" }));
    const items = within(
      within(panel).getByRole("list", { name: "PM/PUN/2627/0002 history" }),
    ).getAllByRole("listitem");
    expect(items[0]).toHaveTextContent("Paid to Apex Pumps Pvt Ltd");
    expect(items[0]).toHaveTextContent("HDFC — 0001");
    expect(items[1]).toHaveTextContent("Settled BL/PUN/2627/0001 (their INV-77)");
    expect(items[1]).toHaveTextContent("− ₹2,360.00");
    expect(items[2]).toHaveTextContent("Voided — its bills were put back");
    expect(items[2]).toHaveTextContent("Bounced");
  });

  it("from a bill: its vendor and balance are filled in, then Record", async () => {
    renderRoute({ path: `${PAYMENTS_PATH}/new?bill=b1`, children: screens });

    await waitFor(() => expect(screen.getByLabelText("Vendor")).toHaveValue("Apex Pumps Pvt Ltd"));
    expect(vi.mocked(fetchOpenBills)).toHaveBeenCalledWith("acme-motors", "", "b1");
    expect(screen.getByLabelText("Vendor")).toHaveAttribute("readonly");
    expect(screen.getByLabelText(/Amount Paid/)).toHaveValue(2360);
    expect(screen.getByLabelText("Payment for BL/PUN/2627/0001")).toHaveValue(2360);

    fireEvent.click(screen.getByRole("button", { name: "Record Payment" }));
    await waitFor(() =>
      expect(vi.mocked(recordPaymentMade)).toHaveBeenCalledWith(
        "acme-motors",
        expect.objectContaining({
          vendor_id: "v1",
          amount: "2360.00",
          paid_through: "BANK",
          bank_account_id: "bank1",
          allocations: [{ bill_id: "b1", amount: "2360.00" }],
        }),
      ),
    );
  });

  it("picking a vendor lists their open bills; the parts must add up", async () => {
    renderRoute({ path: `${PAYMENTS_PATH}/new`, children: screens });

    expect(
      await screen.findByText("Pick a vendor above to load their unpaid bills."),
    ).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Vendor"), { target: { value: "Apex" } });
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Apex Pumps Pvt Ltd/ }));
    await waitFor(() =>
      expect(vi.mocked(fetchOpenBills)).toHaveBeenCalledWith("acme-motors", "v1", ""),
    );
    await screen.findByLabelText("Payment for BL/PUN/2627/0002");

    fireEvent.change(screen.getByLabelText(/Amount Paid/), { target: { value: "3000" } });
    fireEvent.click(screen.getAllByRole("button", { name: "Pay in full" })[0]!);
    fireEvent.click(screen.getByRole("button", { name: "Record Payment" }));
    expect(await screen.findByText(/must equal the amounts set against bills/)).toBeInTheDocument();
    expect(vi.mocked(recordPaymentMade)).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Auto-fill from Amount Paid" }));
    fireEvent.click(screen.getByRole("button", { name: "Record Payment" }));
    await waitFor(() =>
      expect(vi.mocked(recordPaymentMade)).toHaveBeenCalledWith(
        "acme-motors",
        expect.objectContaining({
          amount: "3000.00",
          allocations: [
            { bill_id: "b1", amount: "2360.00" },
            { bill_id: "b2", amount: "640.00" },
          ],
        }),
      ),
    );
  });
});
