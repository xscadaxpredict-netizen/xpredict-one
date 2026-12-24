import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as paymentsApi from "../../products/accounts/api/payments";
import { voidPayment } from "../../products/accounts/api/payments";
import type { PaymentReceived } from "../../products/dms/sales/api/types";
import DmsRoutes from "../../products/dms/routes";
import AccountsRoutes from "../../products/accounts/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { me, ownerWithApps } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

function payment(overrides: Partial<PaymentReceived>): PaymentReceived {
  return {
    id: "p1",
    payment_no: "PAY/DLM/2627/0001",
    status: "RECORDED",
    payment_date: "2026-12-01",
    company_id: "c1",
    contact_id: null,
    customer_name: "Acme Foods",
    amount: "1180.00",
    bank_charges: "0.00",
    mode: "BANK_TRANSFER",
    reference_no: "UTR123456",
    deposit_kind: "BANK",
    bank_account_id: "b1",
    bank: {
      bank_name: "HDFC Bank",
      account_no: "50200012345678",
      ifsc_code: "HDFC0000123",
      branch_name: "Mumbai",
    },
    notes: "",
    allocations: [
      {
        id: "a1",
        invoice_id: "i1",
        invoice_no: "IN/DLM/2627/0001",
        invoice_date: "2026-11-30",
        invoice_total: "1180.00",
        invoice_status: "PAID",
        amount: "1180.00",
      },
    ],
    attachments: [],
    recorded_at: "2026-12-01T10:00:00Z",
    voided_at: null,
    void_reason: "",
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-01T10:00:00Z",
    ...overrides,
  };
}

const PAYMENTS: PaymentReceived[] = [
  payment({ id: "p1", payment_no: "PAY/DLM/2627/0001", status: "RECORDED" }),
  payment({
    id: "p2",
    payment_no: "PAY/DLM/2627/0002",
    status: "VOID",
    customer_name: "Old Mill",
    void_reason: "Cheque bounced",
  }),
];

vi.mock("../../products/accounts/api/payments", async (importOriginal) => ({
  ...(await importOriginal<typeof paymentsApi>()),
  fetchPayments: vi.fn(() => Promise.resolve(PAYMENTS)),
  fetchPayment: vi.fn(() => Promise.resolve(PAYMENTS[0])),
  fetchOpenInvoices: vi.fn(() => Promise.resolve([])),
  recordPayment: vi.fn(() => Promise.resolve(PAYMENTS[0])),
  voidPayment: vi.fn(() => Promise.resolve(PAYMENTS[1])),
}));

const BASE = "/acme-motors/accounts/sales/payments";
const screens = [{ path: "dms/*", element: <DmsRoutes /> }, { path: "accounts/*", element: <AccountsRoutes /> }];

describe("Sales -> Payments Received", () => {
  beforeEach(() => {
    HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
      this.setAttribute("open", "");
    };
    HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
      this.removeAttribute("open");
      this.dispatchEvent(new Event("close"));
    };
    vi.clearAllMocks();
    vi.mocked(fetchMe).mockResolvedValue(me({ memberships: [ownerWithApps("accounts")] }));
    useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
  });

  it("lists payments and filters Recorded / Void", async () => {
    renderRoute({ path: BASE, children: screens });
    const table = await screen.findByRole("table");
    expect(within(table).getByText("PAY/DLM/2627/0001")).toBeInTheDocument();
    expect(within(table).getByText("PAY/DLM/2627/0002")).toBeInTheDocument();
  });

  it("filters to void payments via URL", async () => {
    renderRoute({ path: `${BASE}?status=VOID`, children: screens });
    const table = await screen.findByRole("table");
    expect(within(table).queryByText("PAY/DLM/2627/0001")).not.toBeInTheDocument();
    expect(within(table).getByText("PAY/DLM/2627/0002")).toBeInTheDocument();
  });

  it("opens the side panel with allocated invoices and voids with reason", async () => {
    renderRoute({ path: `${BASE}/p1`, children: screens });
    const panel = await screen.findByRole("complementary", { name: "PAY/DLM/2627/0001" });
    expect(within(panel).getByText("HDFC Bank — 50200012345678")).toBeInTheDocument();

    fireEvent.click(within(panel).getByRole("tab", { name: "Invoices (1)" }));
    expect(within(panel).getByText("IN/DLM/2627/0001")).toBeInTheDocument();

    fireEvent.keyDown(
      within(panel).getByRole("button", { name: "More actions for PAY/DLM/2627/0001" }),
      { key: "Enter" },
    );
    fireEvent.click(await screen.findByRole("menuitem", { name: "Void" }));

    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText(/Reason/), { target: { value: "Wrong UTR" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Void payment" }));

    await waitFor(() => {
      expect(voidPayment).toHaveBeenCalledWith("acme-motors", "p1", "Wrong UTR");
    });
  });

  it("shows History as a passbook: received, applied to each invoice, what is left", async () => {
    renderRoute({ path: `${BASE}/p1`, children: screens });
    fireEvent.click(await screen.findByRole("tab", { name: "History" }));
    const summary = await screen.findByLabelText("PAY/DLM/2627/0001 summary");
    expect(summary).toHaveTextContent("Received₹1,180.00");
    expect(summary).toHaveTextContent("Unapplied₹0.00");
    const items = within(
      screen.getByRole("list", { name: "PAY/DLM/2627/0001 history" }),
    ).getAllByRole("listitem");
    expect(items[0]).toHaveTextContent("Payment received from Acme Foods");
    expect(items[0]).toHaveTextContent("Ref UTR123456");
    expect(items[0]).toHaveTextContent("+ ₹1,180.00");
    expect(items[1]).toHaveTextContent("Applied to IN/DLM/2627/0001");
    expect(items[1]).toHaveTextContent("now Paid");
    expect(items[1]).toHaveTextContent("Balance ₹0.00");
  });
});
