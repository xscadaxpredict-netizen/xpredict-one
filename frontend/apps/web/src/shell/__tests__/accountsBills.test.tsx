/**
 * Accounts -> PAYABLES: PURCHASE ORDERS + BILLS (the owner, 2026-12-15).
 * A bill is made from a SENT purchase order (Create bill on the order; one live
 * bill per order) or standalone (New Bill: a vendor picked the enquiry way,
 * lines typed). View & Confirm shows the server's preview; nothing is saved
 * before Confirm. After that a bill is only voided.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as accountsApi from "../../products/accounts/api/accounts";
import {
  createBill,
  fetchBillChoices,
  previewBill,
  voidBill,
} from "../../products/accounts/api/accounts";
import type { Bill, BillChoices } from "../../products/accounts/api/types";
import AccountsRoutes from "../../products/accounts/routes";
import type * as purchaseApi from "../../products/dms/purchase/api/purchase";
import type { PurchaseOrder, Vendor } from "../../products/dms/purchase/api/types";
import type * as enquiriesApi from "../../products/dms/sales/api/enquiries";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { appAccess, me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

const US = {
  buyer_name: "Pune Motors",
  buyer_gstin: "27AAPFU0939F1ZV",
  buyer_pan: "AAPFU0939F",
  buyer_address: "Plot 1, Pune",
  buyer_state: "Maharashtra",
  buyer_phone: "999",
  buyer_email: "ops@pm.test",
};

const THEM = {
  vendor_name: "Apex Pumps Pvt Ltd",
  vendor_gstin: "27AAACA1234A1Z5",
  vendor_pan: "AAACA1234A",
  contact_person: "Ravi Kumar",
  phone: "9876543210",
  email: "ravi@apex.test",
  vendor_address: "Plot 10, Pune",
  source_of_supply: "Maharashtra",
};

function bill(overrides: Partial<Bill> = {}): Bill {
  return {
    id: "b1",
    bill_no: "BL/PUN/2627/0001",
    vendor_bill_no: "INV-77",
    status: "OPEN",
    bill_date: "2026-12-15",
    credit_days: 30,
    due_date: "2027-01-14",
    vendor_id: "v1",
    purchase_order_id: "po2",
    po_no: "PO/PUN/2627/0002",
    ...THEM,
    ...US,
    tax_mode: "INTRA",
    subtotal: "2000.00",
    cgst: "180.00",
    sgst: "180.00",
    igst: "0.00",
    round_off: "0.00",
    total: "2360.00",
    amount_paid: "0.00",
    balance_due: "2360.00",
    notes: "",
    voided_at: null,
    void_reason: "",
    items: [
      {
        id: "bi1",
        product_id: null,
        item_name: "Dosing Pump",
        description: "",
        hsn_code: "8413",
        unit: "nos",
        quantity: 2,
        rate: "1000.00",
        discount_pct: "0.00",
        gst_rate: "18.00",
        taxable_amount: "2000.00",
        gst_amount: "360.00",
        total_amount: "2360.00",
      },
    ],
    territory_id: "t1",
    created_at: "2026-12-15T10:00:00Z",
    updated_at: "2026-12-15T10:00:00Z",
    ...overrides,
  };
}

const BILLS: Bill[] = [
  bill(),
  bill({
    id: "b2",
    bill_no: "BL/PUN/2627/0002",
    vendor_bill_no: "S-9",
    purchase_order_id: null,
    po_no: "",
    vendor_name: "Local Spares",
  }),
  bill({ id: "b3", bill_no: "BL/PUN/2627/0003", status: "VOID", void_reason: "Wrong rate" }),
];

const ORDER_CHOICES: BillChoices = {
  purchase_order_id: "po2",
  po_no: "PO/PUN/2627/0002",
  vendor_id: "v1",
  ...THEM,
  ...US,
  items: BILLS[0]!.items.map((item) => ({
    product_id: item.product_id,
    item_name: item.item_name,
    description: item.description,
    hsn_code: item.hsn_code,
    unit: item.unit,
    quantity: item.quantity,
    rate: item.rate,
    discount_pct: item.discount_pct,
    gst_rate: item.gst_rate,
  })),
};

vi.mock("../../products/accounts/api/accounts", async (importOriginal) => ({
  ...(await importOriginal<typeof accountsApi>()),
  fetchBills: vi.fn(() => Promise.resolve(BILLS)),
  fetchBillChoices: vi.fn((_org: string, poId: string, vendorId: string) =>
    Promise.resolve(
      poId
        ? ORDER_CHOICES
        : vendorId
          ? { purchase_order_id: null, po_no: "", vendor_id: vendorId, ...THEM, ...US, items: [] }
          : { purchase_order_id: null, po_no: "", vendor_id: null, ...US, items: [] },
    ),
  ),
  previewBill: vi.fn(() => Promise.resolve(bill({ id: "", bill_no: "" }))),
  createBill: vi.fn(() => Promise.resolve(BILLS[0])),
  voidBill: vi.fn(() => Promise.resolve(BILLS[0])),
}));

function vendor(): Vendor {
  return {
    id: "v1",
    name: "Apex Pumps Pvt Ltd",
    company_name: "Apex Pumps Pvt Ltd",
    salutation: "",
    first_name: "Ravi",
    last_name: "Kumar",
    email: "ravi@apex.test",
    work_phone: "",
    mobile: "9876543210",
    website: "",
    gst_treatment: "REGISTERED",
    gstin: "27AAACA1234A1Z5",
    pan: "AAACA1234A",
    source_of_supply: "Maharashtra",
    payment_terms: "NET_30",
    credit_days: 30,
    payment_priority: "NORMAL",
    billing_attention: "",
    billing_street1: "Plot 10",
    billing_street2: "",
    billing_city: "Pune",
    billing_state: "Maharashtra",
    billing_zip_code: "411001",
    billing_country: "India",
    billing_phone: "",
    billing_address: "Plot 10, Pune",
    shipping_attention: "",
    shipping_street1: "",
    shipping_street2: "",
    shipping_city: "",
    shipping_state: "",
    shipping_zip_code: "",
    shipping_country: "",
    shipping_phone: "",
    shipping_address: "",
    bank_name: "",
    bank_account_name: "",
    bank_account_no: "",
    bank_ifsc: "",
    notes: "",
    status: "ACTIVE",
    contacts: [],
    purchase_orders: [],
    created_at: "2026-12-04T10:00:00Z",
    updated_at: "2026-12-04T10:00:00Z",
  };
}

function po(overrides: Partial<PurchaseOrder>): PurchaseOrder {
  return {
    id: "po1",
    po_no: "PO/PUN/2627/0001",
    vendor_id: "v1",
    sales_order_id: null,
    sales_order_no: "",
    delivery_customer_id: null,
    status: "SENT",
    po_date: "2026-12-04",
    expected_delivery_date: null,
    reference_no: "",
    payment_terms: "",
    credit_days: null,
    shipment_preference: "",
    delivery_type: "ORGANIZATION",
    from_company_name: "Pune Motors",
    from_address: "",
    from_phone: "",
    from_email: "",
    from_state: "Maharashtra",
    from_gst: "",
    from_pan: "",
    vendor_name: "Apex Pumps Pvt Ltd",
    contact_person: "",
    phone: "",
    email: "",
    vendor_gst: "",
    vendor_pan: "",
    source_of_supply: "Maharashtra",
    vendor_billing_address: "",
    delivery_name: "",
    delivery_address: "",
    delivery_phone: "",
    tax_mode: "INTRA",
    subtotal: "2000.00",
    cgst_total: "180.00",
    sgst_total: "180.00",
    igst_total: "0.00",
    round_off: "0.00",
    total_amount: "2360.00",
    terms_and_conditions: "",
    notes: "",
    cancel_reason: "",
    sent_at: null,
    cancelled_at: null,
    items: [],
    history: [],
    created_at: "2026-12-04T10:00:00Z",
    updated_at: "2026-12-04T10:00:00Z",
    ...overrides,
  };
}

vi.mock("../../products/dms/purchase/api/purchase", async (importOriginal) => ({
  ...(await importOriginal<typeof purchaseApi>()),
  fetchVendors: vi.fn(() => Promise.resolve([vendor()])),
  fetchPurchaseOrders: vi.fn(() =>
    Promise.resolve([
      po({ id: "po1", po_no: "PO/PUN/2627/0001", bill: null }),
      po({
        id: "po2",
        po_no: "PO/PUN/2627/0002",
        bill: { id: "b1", bill_no: "BL/PUN/2627/0001", status: "OPEN" },
      }),
      po({ id: "po3", po_no: "PO/PUN/2627/0003", status: "DRAFT", bill: null }),
    ]),
  ),
}));

vi.mock("../../products/dms/sales/api/enquiries", async (importOriginal) => ({
  ...(await importOriginal<typeof enquiriesApi>()),
  fetchProductPresets: vi.fn(() =>
    Promise.resolve([
      { id: "p1", name: "Filter cartridge", hsn: "8421", unit: "nos", base_price: 250, gst_rate: 18,
        sales_description: "", is_active: true, is_sellable: true },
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
const BILLS_PATH = "/acme-motors/accounts/payables/bills";
const ORDERS_PATH = "/acme-motors/accounts/payables/purchase-orders";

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

describe("Accounts -> Bills", () => {
  it("lists every bill with both numbers and says which are standalone", async () => {
    renderRoute({ path: BILLS_PATH, children: screens });

    const table = await screen.findByRole("table");
    expect(within(table).getAllByRole("rowheader")).toHaveLength(3);
    const loose = within(table).getByRole("rowheader", { name: /BL\/PUN\/2627\/0002/ });
    expect(loose).toHaveTextContent("Standalone · Vendor # S-9");
  });

  it("offers Record payment and Void on an open bill and nothing on a void one", async () => {
    renderRoute({ path: BILLS_PATH, children: screens });
    await screen.findByRole("table");

    expect((await menuOf("BL/PUN/2627/0001")).map((i) => i.textContent)).toEqual([
      "View / print",
      "Record payment",
      "Void",
    ]);
    escape();
    expect((await menuOf("BL/PUN/2627/0003")).map((i) => i.textContent)).toEqual(["View / print"]);
  });

  it("voids an open bill with its reason", async () => {
    renderRoute({ path: BILLS_PATH, children: screens });
    await screen.findByRole("table");

    fireEvent.click((await menuOf("BL/PUN/2627/0001")).find((i) => i.textContent === "Void")!);
    fireEvent.change(await screen.findByLabelText(/Reason/), { target: { value: "Wrong rate" } });
    fireEvent.click(screen.getByRole("button", { name: "Void bill" }));

    await waitFor(() =>
      expect(vi.mocked(voidBill)).toHaveBeenCalledWith("acme-motors", "b1", "Wrong rate"),
    );
  });

  it("opens a bill beside the list", async () => {
    renderRoute({ path: `${BILLS_PATH}/b1`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "BL/PUN/2627/0001" });
    expect(within(panel).getByText("INV-77")).toBeInTheDocument();
    expect(within(panel).getByText("PO/PUN/2627/0002")).toBeInTheDocument();
  });
});

describe("Accounts -> Purchase Orders", () => {
  it("offers Create bill on a sent, unbilled order and Open bill on a billed one", async () => {
    renderRoute({ path: ORDERS_PATH, children: screens });
    await screen.findByRole("table");

    const unbilled = (await menuOf("PO/PUN/2627/0001")).map((i) => i.textContent);
    expect(unbilled).toContain("Create bill");
    expect(unbilled).not.toContain("Open bill");
    escape();

    const billed = await menuOf("PO/PUN/2627/0002");
    expect(billed.map((i) => i.textContent)).toContain("Open bill");
    expect(billed.map((i) => i.textContent)).not.toContain("Create bill");
    // A billed order stays: its bill is voided first.
    const cancel = billed.find((i) => i.textContent === "Cancel PO")!;
    expect(cancel).toHaveAttribute("aria-disabled", "true");
    escape();

    const draft = (await menuOf("PO/PUN/2627/0003")).map((i) => i.textContent);
    expect(draft).not.toContain("Create bill");
  });
});

describe("Accounts -> New Bill", () => {
  it("from an order: the vendor and lines are the order's; View & Confirm, then Create", async () => {
    renderRoute({ path: `${BILLS_PATH}/new?po=po2`, children: screens });

    expect(await screen.findByDisplayValue("PO/PUN/2627/0002")).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByLabelText("Vendor")).toHaveValue("Apex Pumps Pvt Ltd"),
    );
    expect(screen.getByLabelText("Vendor")).toHaveAttribute("readonly");
    expect(screen.getByLabelText("Company Name")).toHaveValue("Pune Motors");
    expect(screen.getByText("Dosing Pump")).toBeInTheDocument();
    expect(vi.mocked(fetchBillChoices)).toHaveBeenCalledWith("acme-motors", "po2", "");

    // The vendor's number is required.
    fireEvent.click(screen.getByRole("button", { name: "View & Confirm" }));
    expect(await screen.findByText("Enter the vendor's bill number.")).toBeInTheDocument();
    expect(vi.mocked(previewBill)).not.toHaveBeenCalled();

    fireEvent.change(screen.getByLabelText(/Vendor's Bill Number/), { target: { value: "INV-77" } });
    fireEvent.click(screen.getByRole("button", { name: "View & Confirm" }));
    await waitFor(() =>
      expect(vi.mocked(previewBill)).toHaveBeenCalledWith(
        "acme-motors",
        expect.objectContaining({ purchase_order_id: "po2", vendor_bill_no: "INV-77" }),
      ),
    );
    expect(vi.mocked(createBill)).not.toHaveBeenCalled();

    fireEvent.click(await screen.findByRole("button", { name: "Confirm & Create bill" }));
    await waitFor(() => expect(vi.mocked(createBill)).toHaveBeenCalledTimes(1));
  });

  it("standalone: a vendor must be picked, then its details show read only", async () => {
    renderRoute({ path: `${BILLS_PATH}/new`, children: screens });

    const vendorField = await screen.findByLabelText("Vendor");
    fireEvent.change(screen.getByLabelText(/Vendor's Bill Number/), { target: { value: "S-1" } });
    fireEvent.click(screen.getByRole("button", { name: "View & Confirm" }));
    expect(
      await screen.findByText("Choose the vendor this bill is from, or add a new one."),
    ).toBeInTheDocument();

    fireEvent.change(vendorField, { target: { value: "Apex Pumps Pvt Ltd" } });
    await waitFor(() =>
      expect(vi.mocked(fetchBillChoices)).toHaveBeenCalledWith("acme-motors", "", "v1"),
    );
    await waitFor(() => expect(screen.getByLabelText("Contact Person")).toHaveValue("Ravi Kumar"));
    expect(screen.getByLabelText(/Vendor GSTIN/)).toHaveValue("27AAACA1234A1Z5");

    fireEvent.change(screen.getByLabelText("Item on line 1"), {
      target: { value: "Filter cartridge" },
    });
    fireEvent.click(screen.getByRole("button", { name: "View & Confirm" }));
    await waitFor(() =>
      expect(vi.mocked(previewBill)).toHaveBeenCalledWith(
        "acme-motors",
        expect.objectContaining({
          vendor_id: "v1",
          vendor_bill_no: "S-1",
          items: [expect.objectContaining({ product_id: "p1", item_name: "Filter cartridge" })],
        }),
      ),
    );
  });
});
