import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as purchaseApi from "../../products/dms/purchase/api/purchase";
import { sendPurchaseOrder } from "../../products/dms/purchase/api/purchase";
import type { PurchaseOrder, Vendor } from "../../products/dms/purchase/api/types";
import DmsRoutes from "../../products/dms/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { appAccess, me, membership, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

function vendor(overrides: Partial<Vendor> = {}): Vendor {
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
    billing_address: "Plot 10\nPune, Maharashtra, 411001\nIndia",
    shipping_attention: "",
    shipping_street1: "",
    shipping_street2: "",
    shipping_city: "",
    shipping_state: "",
    shipping_zip_code: "",
    shipping_country: "",
    shipping_phone: "",
    shipping_address: "",
    bank_name: "HDFC",
    bank_account_name: "Apex Pumps",
    bank_account_no: "123456",
    bank_ifsc: "HDFC0001",
    notes: "",
    status: "ACTIVE",
    contacts: [],
    purchase_orders: [],
    created_at: "2026-12-04T10:00:00Z",
    updated_at: "2026-12-04T10:00:00Z",
    ...overrides,
  };
}

function po(overrides: Partial<PurchaseOrder> = {}): PurchaseOrder {
  return {
    id: "po1",
    po_no: "PO/PUN/2627/0001",
    vendor_id: "v1",
    sales_order_id: null,
    sales_order_no: "",
    delivery_customer_id: null,
    status: "DRAFT",
    po_date: "2026-12-04",
    expected_delivery_date: "2026-12-10",
    reference_no: "REF-1",
    payment_terms: "NET_30",
    credit_days: 30,
    shipment_preference: "Road",
    delivery_type: "ORGANIZATION",
    from_company_name: "Delhi Motors",
    from_address: "Plot 1, Pune",
    from_phone: "9999999999",
    from_email: "ops@dm.test",
    from_state: "Maharashtra",
    from_gst: "27AAPFU0939F1ZV",
    from_pan: "AAPFU0939F",
    vendor_name: "Apex Pumps Pvt Ltd",
    contact_person: "Ravi Kumar",
    phone: "9876543210",
    email: "ravi@apex.test",
    vendor_gst: "27AAACA1234A1Z5",
    vendor_pan: "AAACA1234A",
    source_of_supply: "Maharashtra",
    vendor_billing_address: "Plot 10, Pune",
    delivery_name: "Delhi Motors",
    delivery_address: "Plot 1, Pune",
    delivery_phone: "9999999999",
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
    items: [
      {
        id: "poi1",
        product_id: null,
        item_name: "Dosing Pump",
        description: "",
        hsn_code: "8413",
        unit: "Nos",
        quantity: 2,
        rate: "1000.00",
        discount_pct: "0.00",
        gst_rate: "18.00",
        taxable_amount: "2000.00",
        gst_amount: "360.00",
        total_amount: "2360.00",
        sort_order: 0,
      },
    ],
    history: [],
    created_at: "2026-12-04T10:00:00Z",
    updated_at: "2026-12-04T10:00:00Z",
    ...overrides,
  };
}

vi.mock("../../products/dms/purchase/api/purchase", async (importOriginal) => ({
  ...(await importOriginal<typeof purchaseApi>()),
  fetchVendors: vi.fn(),
  fetchVendor: vi.fn(),
  fetchPurchaseOrders: vi.fn(),
  fetchPurchaseOrder: vi.fn(),
  sendPurchaseOrder: vi.fn(),
  cancelPurchaseOrder: vi.fn(),
  deletePurchaseOrder: vi.fn(),
  createPurchaseOrder: vi.fn(),
}));

const mockedPurchase = vi.mocked(
  await import("../../products/dms/purchase/api/purchase"),
);

beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
    this.removeAttribute("open");
    this.dispatchEvent(new Event("close"));
  };
  vi.clearAllMocks();
  useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
  const m = ownerMembership();
  vi.mocked(fetchMe).mockResolvedValue(me({ memberships: [m] }));
  mockedPurchase.fetchVendors.mockResolvedValue([vendor()]);
  mockedPurchase.fetchVendor.mockResolvedValue(vendor());
  mockedPurchase.fetchPurchaseOrders.mockResolvedValue([
    po(),
    po({ id: "po2", po_no: "PO/PUN/2627/0002", status: "SENT", total_amount: "5000.00" }),
  ]);
  mockedPurchase.sendPurchaseOrder.mockResolvedValue(po({ status: "SENT" }));
});

describe("Purchase -> Purchase Orders", () => {
  it("lists purchase orders, opens detail panel, and marks draft as sent", async () => {
    renderRoute({
      path: "/acme-motors/dms/purchase/orders/po1",
      children: [{ path: "dms/*", element: <DmsRoutes /> }],
    });
    expect(await screen.findByRole("heading", { name: "PO/PUN/2627/0001" })).toBeInTheDocument();

    const panel = screen.getByRole("complementary", { name: "PO/PUN/2627/0001" });
    fireEvent.keyDown(
      within(panel).getByRole("button", { name: "More actions for PO/PUN/2627/0001" }),
      { key: "Enter" },
    );
    fireEvent.click(await screen.findByRole("menuitem", { name: "Mark as Sent" }));

    const dialog = await screen.findByRole("dialog", { name: "Mark PO as sent" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Mark as Sent" }));

    await waitFor(() => {
      expect(sendPurchaseOrder).toHaveBeenCalledWith("acme-motors", "po1");
    });
  });

  it("shows the order's owner on its details (2b-2b)", async () => {
    mockedPurchase.fetchPurchaseOrders.mockResolvedValue([
      po({ owner: { id: "u-nora", name: "Nora Rao" } }),
    ]);
    renderRoute({
      path: "/acme-motors/dms/purchase/orders/po1",
      children: [{ path: "dms/*", element: <DmsRoutes /> }],
    });
    const panel = await screen.findByRole("complementary", { name: "PO/PUN/2627/0001" });
    expect(within(panel).getByText("Owner")).toBeInTheDocument();
    expect(within(panel).getByText("Nora Rao")).toBeInTheDocument();
  });
});

describe("Purchase's own section (2b-2a)", () => {
  it("is not opened by seeing Sales Orders", async () => {
    vi.mocked(fetchMe).mockResolvedValue(
      me({
        memberships: [
          membership({
            apps: [
              appAccess("dms", {
                modules: [{ code: "sales", sub_modules: [{ code: "order", tabs: [] }] }],
                permissions: ["dms.order.view"],
              }),
            ],
          }),
        ],
      }),
    );
    renderRoute({
      path: "/acme-motors/dms/sales/orders",
      children: [{ path: "dms/*", element: <DmsRoutes /> }],
    });
    expect(await screen.findByRole("link", { name: "Sales Orders" })).toBeInTheDocument();
    // The sidebar is an accordion: a module shows as its button, so the whole
    // Purchase group must be absent -- not just a link the closed group hides.
    expect(screen.getByRole("button", { name: "Sales" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Purchase" })).not.toBeInTheDocument();
  });
});

describe("New Purchase Order: from the organization or a vendor (2026-12-15)", () => {
  it("a vendor's Create Purchase Order starts with that vendor (2026-12-24)", async () => {
    renderRoute({
      path: "/acme-motors/dms/purchase/orders/new?vendor=v1",
      children: [{ path: "dms/*", element: <DmsRoutes /> }],
    });

    await waitFor(() => expect(screen.getByLabelText("Order From")).toHaveValue("VENDOR"));
    expect(screen.getByLabelText(/Vendor Name/)).toHaveValue("Apex Pumps Pvt Ltd");
    expect(screen.getByDisplayValue("27AAACA1234A1Z5")).toBeInTheDocument();
  });

  it("a vendor picked fills the To card, and the order goes to that vendor", async () => {
    mockedPurchase.createPurchaseOrder.mockResolvedValue(po());
    renderRoute({
      path: "/acme-motors/dms/purchase/orders/new",
      children: [{ path: "dms/*", element: <DmsRoutes /> }],
    });

    expect(await screen.findByRole("heading", { name: "Items" })).toBeInTheDocument();
    expect(screen.getByLabelText("Order From")).toHaveValue("ORGANIZATION");
    expect(screen.queryByLabelText("Vendor")).not.toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Order From"), { target: { value: "VENDOR" } });
    expect(screen.getByText("To (Vendor)")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Vendor"), { target: { value: "Apex" } });
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Apex Pumps Pvt Ltd/ }));

    await waitFor(() => expect(screen.getByLabelText(/Vendor Name/)).toHaveValue("Apex Pumps Pvt Ltd"));
    expect(screen.getByDisplayValue("27AAACA1234A1Z5")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Description on line 1"), {
      target: { value: "Valve" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save as Draft" }));

    await waitFor(() => expect(mockedPurchase.createPurchaseOrder).toHaveBeenCalled());
    expect(mockedPurchase.createPurchaseOrder.mock.calls[0]![1]).toMatchObject({
      vendor_id: "v1",
      vendor_name: "Apex Pumps Pvt Ltd",
      vendor_gst: "27AAACA1234A1Z5",
    });
  });
});

