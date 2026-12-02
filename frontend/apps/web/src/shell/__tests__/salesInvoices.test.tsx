/**
 * Sales -> INVOICES (the owner, 2026-11-30). NO DRAFT: an invoice is made on
 * the REVIEW PAGE -- from a confirmed sales order or standalone -- which shows
 * the whole invoice (the server's preview, nothing saved) and asks for what
 * is missing; Create saves it numbered. After that it is only voided.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as invoicesApi from "../../products/dms/sales/api/invoices";
import {
  createInvoice,
  previewInvoice,
  voidInvoice,
} from "../../products/dms/sales/api/invoices";
import type * as customersApi from "../../products/dms/sales/api/customers";
import type * as contactsApi from "../../products/dms/sales/api/contacts";
import { createContact } from "../../products/dms/sales/api/contacts";
import { createCustomer } from "../../products/dms/sales/api/customers";
import type * as enquiriesApi from "../../products/dms/sales/api/enquiries";
import type * as itemsApi from "../../products/dms/items/api/items";
import { createItem } from "../../products/dms/items/api/items";
import type * as salesOrdersApi from "../../products/dms/sales/api/salesOrders";
import type { Invoice, InvoicePreview, SalesOrder } from "../../products/dms/sales/api/types";
import DmsRoutes from "../../products/dms/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

const SELLER_GSTIN = "27AAPFU0939F1ZV";

function invoice(overrides: Partial<Invoice>): Invoice {
  return {
    id: "i1",
    invoice_no: "IN/DLM/2627/0001",
    status: "SENT",
    sales_order_id: "o1",
    order_no: "OC/DLM/26-27/0001",
    order_status: "INVOICED",
    enquiry_id: "e1",
    enquiry_no: "ENQ/DLM/26-27/0001",
    company_id: "c1",
    contact_id: null,
    invoice_date: "2026-11-30",
    tin: "",
    po_number: "",
    seller_name: "Delhi Motors",
    seller_gstin: SELLER_GSTIN,
    seller_pan: "AAPFU0939F",
    seller_address: "Mumbai",
    seller_state: "Maharashtra",
    seller_state_code: "27",
    seller_phone: "",
    seller_email: "",
    buyer_name: "Acme Foods",
    buyer_gstin: "",
    buyer_pan: "",
    contact_person: "Ravi",
    phone: "",
    email: "",
    billing_address: "Plot 1",
    shipping_address: "Plot 1",
    place_of_supply: "Maharashtra",
    place_of_supply_code: "27",
    tax_mode: "INTRA",
    subtotal: "1000.00",
    cgst: "90.00",
    sgst: "90.00",
    igst: "0.00",
    round_off: "0.00",
    total: "1180.00",
    amount_paid: "0.00",
    balance_due: overrides.total ?? "1180.00",
    bank_account_id: null,
    bank: null,
    terms: "",
    notes: "",
    items: [
      {
        id: "l1",
        product_id: null,
        description: "Plant",
        hsn: "8421",
        unit: "nos",
        quantity: 1,
        base_price: "1000.00",
        margin: "0.00",
        rate: "1000.00",
        gst_rate: "18.00",
        taxable_amount: "1000.00",
        cgst_amount: "90.00",
        sgst_amount: "90.00",
        igst_amount: "0.00",
        total_amount: "1180.00",
      },
    ],
    issued_at: "2026-11-30T10:00:00Z",
    voided_at: null,
    void_reason: "",
    created_at: "2026-11-30T10:00:00Z",
    updated_at: "2026-11-30T10:00:00Z",
    ...overrides,
  };
}

const INVOICES: Invoice[] = [
  invoice({}),
  invoice({
    id: "i2",
    invoice_no: "IN/DLM/2627/0002",
    sales_order_id: null,
    order_no: null,
    order_status: null,
    enquiry_id: null,
    enquiry_no: null,
    buyer_name: "Blue Hotels",
    company_id: null,
  }),
  invoice({
    id: "i3",
    invoice_no: "IN/DLM/2627/0003",
    status: "VOID",
    order_no: "OC/DLM/26-27/0004",
    buyer_name: "Old Mill",
    void_reason: "Wrong price",
  }),
];

/** The review page's preview: the territory has no GSTIN yet, so Create waits for it. */
const PREVIEW: InvoicePreview = {
  ...invoice({ id: "preview", invoice_no: "", seller_gstin: "" }),
  missing: ["seller_gstin"],
};

vi.mock("../../products/dms/sales/api/invoices", async (importOriginal) => ({
  ...(await importOriginal<typeof invoicesApi>()),
  fetchInvoices: vi.fn(() => Promise.resolve(INVOICES)),
  fetchInvoice: vi.fn(() => Promise.resolve(INVOICES[0])),
  previewInvoice: vi.fn(() => Promise.resolve(PREVIEW)),
  createInvoice: vi.fn(() => Promise.resolve(INVOICES[0])),
  voidInvoice: vi.fn(() => Promise.resolve(INVOICES[0])),
}));

const COMPANIES = [
      {
        id: "c1",
        name: "Acme Foods",
        email: "",
        gstin: "",
        billing_address: { street1: "", street2: "", city: "", state: "", zip_code: "", country: "" },
        shipping_address: { street1: "", street2: "", city: "", state: "", zip_code: "", country: "" },
        contacts: [],
        created_at: "",
        updated_at: "",
        enquiry_count: 0,
        order_count: 0,
      },
      {
        id: "c2",
        name: "Zen Mills",
        email: "",
        gstin: "",
        billing_address: { street1: "", street2: "", city: "", state: "", zip_code: "", country: "" },
        shipping_address: { street1: "", street2: "", city: "", state: "", zip_code: "", country: "" },
        contacts: [],
        created_at: "",
        updated_at: "",
        enquiry_count: 0,
        order_count: 0,
      },
    ];

vi.mock("../../products/dms/sales/api/customers", async (importOriginal) => ({
  ...(await importOriginal<typeof customersApi>()),
  fetchCustomerDirectory: vi.fn(() => Promise.resolve(COMPANIES)),
  createCustomer: vi.fn(() =>
    Promise.resolve({
      ...COMPANIES[1]!,
      id: "c9",
      name: "Walk-in Traders",
      contacts: [],
      billing_address: { street1: "MG Road", street2: "", city: "Bengaluru", state: "Karnataka", zip_code: "", country: "" },
    }),
  ),
}));

/**
 * The orders New Invoice may be against: Acme's OC/0001 (confirmed, not yet
 * invoiced) and OC/0002 (already invoiced -- never offered), and Zen Mills' OC/0003
 * (voided). Acme therefore has sales orders; Zen Mills and Blue Hotels do not.
 */
const ORDER_ROWS = [
  { id: "o1", order_no: "OC/DLM/26-27/0001", status: "CONFIRMED", company_id: "c1",
    customer_name: "Acme Foods", quote_title: "Plant", invoice: null },
  { id: "o2", order_no: "OC/DLM/26-27/0002", status: "INVOICED", company_id: "c1",
    customer_name: "Acme Foods", quote_title: "AMC",
    invoice: { id: "i1", invoice_no: "IN/DLM/2627/0001", status: "SENT" } },
  { id: "o3", order_no: "OC/DLM/26-27/0003", status: "VOID", company_id: "c2",
    customer_name: "Zen Mills", quote_title: "Pump", invoice: null },
] as unknown as SalesOrder[];

vi.mock("../../products/dms/sales/api/salesOrders", async (importOriginal) => ({
  ...(await importOriginal<typeof salesOrdersApi>()),
  fetchSalesOrders: vi.fn(() => Promise.resolve(ORDER_ROWS)),
}));

vi.mock("../../products/dms/sales/api/contacts", async (importOriginal) => ({
  ...(await importOriginal<typeof contactsApi>()),
  fetchContacts: vi.fn(() => Promise.resolve([])),
  fetchContactPicker: vi.fn(() =>
    Promise.resolve([
      { id: "k1", name: "Meena", email: "", phone: "900", company: null, enquiry_count: 0,
        created_at: "", updated_at: "" },
    ]),
  ),
  createContact: vi.fn(() =>
    Promise.resolve({ id: "k9", name: "Ravi", email: "", phone: "98", company: { id: "c9", name: "Walk-in Traders" },
      enquiry_count: 0, created_at: "", updated_at: "" }),
  ),
}));

vi.mock("../../products/dms/sales/api/enquiries", async (importOriginal) => ({
  ...(await importOriginal<typeof enquiriesApi>()),
  fetchBanks: vi.fn(() => Promise.resolve([])),
  fetchCustomers: vi.fn(() => Promise.resolve(COMPANIES)),
  fetchProductPresets: vi.fn(() =>
    Promise.resolve([
      { id: "p1", name: "Filter cartridge", hsn: "8421", unit: "nos", base_price: 250, gst_rate: 18,
        sales_description: "", is_active: true, is_sellable: true },
    ]),
  ),
}));

vi.mock("../../products/dms/items/api/items", async (importOriginal) => ({
  ...(await importOriginal<typeof itemsApi>()),
  createItem: vi.fn(() =>
    Promise.resolve({
      id: "p9", name: "Dosing pump", item_code: "DP-09", item_type: "GOODS", unit: "nos",
      hsn: "8413", base_price: "4200.00", gst_rate: "18.00", sales_description: "",
      is_active: true, is_sellable: true,
    }),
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

const screens = [{ path: "dms/*", element: <DmsRoutes /> }];
const BASE = "/acme-motors/dms/sales/invoices";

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
  vi.mocked(fetchMe).mockResolvedValue(me({ memberships: [ownerMembership()] }));
  window.localStorage.clear();
  useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
});

async function menuOf(name: string) {
  fireEvent.keyDown(screen.getByRole("button", { name: `More actions for ${name}` }), {
    key: "Enter",
  });
  const menu = await screen.findByRole("menu");
  return within(menu)
    .getAllByRole("menuitem")
    .map((item) => item.textContent);
}

describe("Sales -> Invoices", () => {
  it("lists every invoice and says which are standalone", async () => {
    renderRoute({ path: BASE, children: screens });

    const table = await screen.findByRole("table");
    expect(within(table).getAllByRole("rowheader")).toHaveLength(3);
    const loose = within(table).getByRole("rowheader", { name: /IN\/DLM\/2627\/0002/ }).closest("tr")!;
    expect(within(loose).getByText("Standalone")).toBeInTheDocument();
    expect(within(table).queryByText("Due")).not.toBeInTheDocument();
  });

  it("filters to standalone ones", async () => {
    renderRoute({ path: `${BASE}?status=STANDALONE`, children: screens });
    await screen.findByRole("table");

    const rows = within(screen.getByRole("table")).getAllByRole("rowheader");
    expect(rows.map((r) => r.textContent)).toEqual([expect.stringContaining("IN/DLM/2627/0002")]);
  });

  it("offers Void on an issued invoice and nothing to change on a void one", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");
    const escape = () =>
      fireEvent.keyDown(document.activeElement ?? document.body, { key: "Escape" });

    expect(await menuOf("IN/DLM/2627/0001")).toEqual(["View / print", "Record payment", "Void"]);
    escape();
    expect(await menuOf("IN/DLM/2627/0003")).toEqual(["View / print"]);
  });

  it("voids an issued invoice with its reason", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.keyDown(screen.getByRole("button", { name: "More actions for IN/DLM/2627/0001" }), {
      key: "Enter",
    });
    fireEvent.click(await screen.findByRole("menuitem", { name: "Void" }));
    fireEvent.change(await screen.findByLabelText(/Reason/), { target: { value: "Wrong price" } });
    fireEvent.click(screen.getByRole("button", { name: "Void invoice" }));

    await waitFor(() =>
      expect(vi.mocked(voidInvoice)).toHaveBeenCalledWith("acme-motors", "i1", "Wrong price"),
    );
  });

  it("opens an invoice beside the list with its tax split", async () => {
    renderRoute({ path: `${BASE}/i1`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "IN/DLM/2627/0001" });
    expect(within(panel).getByText(/CGST ₹90\.00 \+ SGST ₹90\.00/)).toBeInTheDocument();
    expect(within(panel).getByText(/Maharashtra \(27\) · CGST \+ SGST/)).toBeInTheDocument();
  });

  it("New Invoice opens the review page", async () => {
    const { router } = renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.click(screen.getByRole("button", { name: /New Invoice/ }));

    await waitFor(() => expect(router.state.location.pathname).toBe(`${BASE}/new`));
  });
});

describe("New Invoice -- one form, the quotation's format", () => {
  it("from a sales order: filled in and locked, asks for the missing GSTIN, then view and confirm", async () => {
    const { router } = renderRoute({ path: `${BASE}/new?order=o1`, children: screens });

    await waitFor(() =>
      expect(vi.mocked(previewInvoice)).toHaveBeenCalledWith(
        "acme-motors",
        expect.objectContaining({ order_id: "o1" }),
      ),
    );
    expect(await screen.findByText(/Filled in from the sales order/)).toBeInTheDocument();
    // The quote's sections and names.
    expect(screen.getByText("From (Our Details)")).toBeInTheDocument();
    expect(screen.getByText("To (Company)")).toBeInTheDocument();
    expect(screen.queryByText(/Contact Name|Filled in from the territory/)).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Items" })).toBeInTheDocument();
    await screen.findByText("To (Company)");
    const name = document.getElementById("to-name")!;
    await waitFor(() => expect(name).toHaveValue("Acme Foods"));
    expect(name).toHaveAttribute("readonly");

    const view = screen.getByRole("button", { name: "View & Confirm" });
    expect(view).toBeDisabled();
    fireEvent.change(screen.getByLabelText(/Our GSTIN/), {
      target: { value: SELLER_GSTIN.toLowerCase() },
    });
    await waitFor(() => expect(view).toBeEnabled());
    fireEvent.click(view);

    fireEvent.click(await screen.findByRole("button", { name: "Confirm & Create invoice" }));
    await waitFor(() =>
      expect(vi.mocked(createInvoice)).toHaveBeenCalledWith(
        "acme-motors",
        expect.objectContaining({ order_id: "o1", seller_gstin: SELLER_GSTIN }),
      ),
    );
    await waitFor(() => expect(router.state.location.pathname).toBe(`${BASE}/i1`));
  });

  it("standalone: our details show at once; the company is searched and picked, its details read only", async () => {
    vi.mocked(previewInvoice).mockResolvedValue({ ...PREVIEW, missing: [], seller_gstin: SELLER_GSTIN });
    renderRoute({ path: `${BASE}/new`, children: screens });

    // From (Our Details) is filled in before any customer is chosen -- the
    // territory's, never changed here (2026-12-01).
    const [ourName] = await screen.findAllByLabelText("Company Name");
    await waitFor(() => expect(ourName).toHaveValue("Delhi Motors"));
    expect(ourName).toHaveAttribute("readonly");
    expect(screen.getByLabelText("Address")).toHaveAttribute("readonly");
    expect(screen.getByRole("heading", { name: "Items" })).toBeInTheDocument();
    expect(screen.queryByLabelText(/Payment Terms/)).not.toBeInTheDocument();

    // THE ENQUIRY PAGE'S WAY: search existing companies and pick one.
    expect(screen.queryByRole("button", { name: /New Company/ })).not.toBeInTheDocument();
    const company = document.getElementById("to-name")!;
    fireEvent.focus(company);
    await waitFor(() =>
      expect(
        within(screen.getByRole("listbox")).getAllByRole("option").map((o) => o.textContent),
      ).toEqual([expect.stringContaining("Acme Foods"), expect.stringContaining("Zen Mills")]),
    );
    fireEvent.mouseDown(screen.getByRole("option", { name: /Zen Mills/ }));
    expect(company).toHaveValue("Zen Mills");

    // The customer's details show in FIELDS like "From", READ ONLY -- the place
    // of supply among them, no dropdown when the company's state is known.
    const place = screen.getByLabelText(/Place of Supply/);
    await waitFor(() => expect(place).toHaveValue("Maharashtra (27)"));
    expect(place.tagName).toBe("INPUT");
    expect(place).toHaveAttribute("readonly");
    expect(screen.getByLabelText("Contact Person")).toHaveAttribute("readonly");
    expect(screen.getByLabelText("Billing Address")).toHaveAttribute("readonly");

    const item = screen.getByRole("combobox", { name: "Item of line 1" });
    fireEvent.focus(item);
    fireEvent.change(item, { target: { value: "filter" } });
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Filter cartridge/ }));

    const view = screen.getByRole("button", { name: "View & Confirm" });
    await waitFor(() => expect(view).toBeEnabled());
    fireEvent.click(view);
    fireEvent.click(await screen.findByRole("button", { name: "Confirm & Create invoice" }));
    await waitFor(() =>
      expect(vi.mocked(createInvoice)).toHaveBeenCalledWith(
        "acme-motors",
        expect.objectContaining({
          company_id: "c2",
          lines: [
            expect.objectContaining({ product_id: "p1", description: "Filter cartridge", base_price: 250 }),
          ],
        }),
      ),
    );
    expect(vi.mocked(createInvoice).mock.calls[0]?.[1]).not.toHaveProperty("to_details");
  });

  it("standalone: a company nobody has is added from the search, then a contact the same way", async () => {
    vi.mocked(previewInvoice).mockResolvedValue({ ...PREVIEW, missing: [], seller_gstin: SELLER_GSTIN });
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findAllByLabelText("Company Name");

    const company = document.getElementById("to-name")!;
    fireEvent.focus(company);
    fireEvent.change(company, { target: { value: "Walk-in Traders" } });
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Add new company/ }));

    // The same New Company dialog as the enquiry page, the name carried in.
    const dialog = await screen.findByRole("dialog", { name: "New Company" });
    expect(within(dialog).getByLabelText(/^Name/)).toHaveValue("Walk-in Traders");
    fireEvent.click(within(dialog).getByRole("button", { name: "Add Company" }));
    await waitFor(() => expect(createCustomer).toHaveBeenCalled());
    await waitFor(() => expect(company).toHaveValue("Walk-in Traders"));

    const contact = document.getElementById("to-contact")!;
    fireEvent.focus(contact);
    fireEvent.change(contact, { target: { value: "Ravi" } });
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Add new contact/ }));
    const contactDialog = await screen.findByRole("dialog", { name: "New Contact" });
    expect(within(contactDialog).getByLabelText(/^Name/)).toHaveValue("Ravi");
    fireEvent.click(within(contactDialog).getByRole("button", { name: "Add Contact" }));
    await waitFor(() => expect(createContact).toHaveBeenCalled());

    fireEvent.change(screen.getByLabelText("Description of line 1"), { target: { value: "Service" } });
    await waitFor(() =>
      expect(vi.mocked(previewInvoice)).toHaveBeenLastCalledWith(
        "acme-motors",
        expect.objectContaining({ company_id: "c9", contact_id: "k9" }),
      ),
    );
  });

  it("standalone: a contact alone may be the customer, picked from the contact search", async () => {
    vi.mocked(previewInvoice).mockResolvedValue({ ...PREVIEW, missing: [], seller_gstin: SELLER_GSTIN });
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findAllByLabelText("Company Name");

    const contact = document.getElementById("to-contact")!;
    fireEvent.focus(contact);
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Meena/ }));
    fireEvent.change(screen.getByLabelText("Description of line 1"), { target: { value: "Service" } });

    await waitFor(() =>
      expect(vi.mocked(previewInvoice)).toHaveBeenLastCalledWith(
        "acme-motors",
        expect.objectContaining({ company_id: null, contact_id: "k1" }),
      ),
    );
  });

  it("standalone: with no state known for the customer, the place of supply is asked", async () => {
    vi.mocked(previewInvoice).mockResolvedValue({
      ...PREVIEW, missing: ["place_of_supply"], seller_gstin: SELLER_GSTIN,
      place_of_supply: "", place_of_supply_code: "",
    });
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findAllByLabelText("Company Name");
    expect(screen.getByLabelText(/Place of Supply/).tagName).toBe("INPUT");

    const company = document.getElementById("to-name")!;
    fireEvent.focus(company);
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Zen Mills/ }));

    await waitFor(() => expect(screen.getByLabelText(/Place of Supply/).tagName).toBe("SELECT"));
    fireEvent.change(screen.getByLabelText(/Place of Supply/), { target: { value: "Karnataka" } });
    await waitFor(() =>
      expect(vi.mocked(previewInvoice)).toHaveBeenLastCalledWith(
        "acme-motors",
        expect.objectContaining({ place_of_supply: "Karnataka" }),
      ),
    );
  });

  it("standalone: nobody chosen is refused before anything is sent", async () => {
    vi.mocked(previewInvoice).mockResolvedValue({ ...PREVIEW, missing: [], seller_gstin: SELLER_GSTIN });
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findAllByLabelText("Company Name");
    fireEvent.change(screen.getByLabelText("Description of line 1"), { target: { value: "Service" } });

    const view = screen.getByRole("button", { name: "View & Confirm" });
    await waitFor(() => expect(view).toBeEnabled());
    fireEvent.click(view);

    expect(
      await screen.findByText("Choose the company or the contact this invoice is for."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Confirm & Create invoice" })).not.toBeInTheDocument();
  });

  it("standalone: an item that is not there is added in New Item and fills the line", async () => {
    vi.mocked(previewInvoice).mockResolvedValue({ ...PREVIEW, missing: [], seller_gstin: SELLER_GSTIN });
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findAllByLabelText("Company Name");

    const item = screen.getByRole("combobox", { name: "Item of line 1" });
    fireEvent.focus(item);
    fireEvent.change(item, { target: { value: "Dosing pump" } });
    fireEvent.mouseDown(await screen.findByRole("option", { name: "+ Add new item “Dosing pump”" }));

    // The same New Item form as DMS -> Items, in a dialog, the name carried in.
    const dialog = await screen.findByRole("dialog", { name: "New Item" });
    expect(within(dialog).getByLabelText(/^Name/)).toHaveValue("Dosing pump");
    fireEvent.change(within(dialog).getByLabelText(/Selling price/), { target: { value: "4200" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save Item" }));
    await waitFor(() => expect(createItem).toHaveBeenCalled());

    // Saved: the line is that item.
    await waitFor(() => expect(screen.getByLabelText("Description of line 1")).toHaveValue("Dosing pump"));
    expect(screen.getByLabelText("Base price of line 1")).toHaveValue(4200);
    expect(screen.queryByRole("dialog", { name: "New Item" })).not.toBeInTheDocument();
  });

  it("ship to: same as billing, or typed for this invoice only; the customer's PAN shows", async () => {
    vi.mocked(previewInvoice).mockResolvedValue({
      ...PREVIEW, missing: [], seller_gstin: SELLER_GSTIN,
      buyer_gstin: "27AAPFU0939F1ZV", buyer_pan: "AAPFU0939F",
      billing_address: "Plot 1, Pune", shipping_address: "Plot 9, Nashik",
    });
    renderRoute({ path: `${BASE}/new?order=o1`, children: screens });

    await waitFor(() => expect(screen.getByLabelText("Customer PAN")).toHaveValue("AAPFU0939F"));
    const ship = screen.getByLabelText("Shipping Address");
    await waitFor(() => expect(ship).toHaveValue("Plot 9, Nashik"));

    // Typed: for this invoice only -- even one from a sales order.
    fireEvent.change(ship, { target: { value: "Warehouse 2" } });
    await waitFor(() =>
      expect(vi.mocked(previewInvoice)).toHaveBeenLastCalledWith(
        "acme-motors",
        expect.objectContaining({ order_id: "o1", shipping_address: "Warehouse 2" }),
      ),
    );

    // Same as billing: the billing address, and the box is locked.
    fireEvent.click(screen.getByRole("checkbox", { name: "Same as billing address" }));
    expect(ship).toHaveValue("Plot 1, Pune");
    expect(ship).toHaveAttribute("readonly");
    await waitFor(() =>
      expect(vi.mocked(previewInvoice)).toHaveBeenLastCalledWith(
        "acme-motors",
        expect.objectContaining({ shipping_address: "Plot 1, Pune" }),
      ),
    );
  });

  it("takes an optional PO number and TIN", async () => {
    vi.mocked(previewInvoice).mockResolvedValue({ ...PREVIEW, missing: [], seller_gstin: SELLER_GSTIN });
    renderRoute({ path: `${BASE}/new?order=o1`, children: screens });

    fireEvent.change(await screen.findByLabelText("PO Number"), { target: { value: "PO-778" } });
    fireEvent.change(screen.getByLabelText("TIN"), { target: { value: "tin123" } });

    await waitFor(() =>
      expect(vi.mocked(previewInvoice)).toHaveBeenLastCalledWith(
        "acme-motors",
        expect.objectContaining({ order_id: "o1", po_number: "PO-778", tin: "TIN123" }),
      ),
    );
  });
});
