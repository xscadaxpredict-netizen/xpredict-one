/**
 * The quote form on its own page (the owner, 2026-11-26). Opened from an
 * enquiry it offers both quote types -- Standard Quote or AMC -- and shows
 * what the quote is for as a read-only Reference field: the enquiry number.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { quotesOf } from "./salesQuotes";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as enquiriesApi from "../../products/dms/sales/api/enquiries";
import type * as sitesApi from "../../products/dms/site-services/api/siteServices";
import type { Enquiry } from "../../products/dms/sales/api/types";
import {
  fetchBanks,
  fetchCustomers,
  fetchEnquiries,
  fetchProductPresets,
  saveQuotation,
} from "../../products/dms/sales/api/enquiries";
import { createCustomer } from "../../products/dms/sales/api/customers";
import { createItem } from "../../products/dms/items/api/items";
import type * as itemsApi from "../../products/dms/items/api/items";
import type * as customersApi from "../../products/dms/sales/api/customers";
import DmsRoutes from "../../products/dms/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { contactPerson, CUSTOMER_EXTRAS, me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

const ENQUIRY: Enquiry = {
  id: "e1",
  territory_id: "root",
  enquiry_no: "ENQ/HO/26-27/0007",
  customer_id: "c1",
  customer_name: "Acme Foods",
  // The customer holds the contact details (2026-11-27).
  customer: {
    id: "c1",
    name: "Acme Foods",
    email: "",
    ...CUSTOMER_EXTRAS,
    billing_address: { attention: "", street1: "Rajajinagar", street2: "", city: "", state: "", zip_code: "560010", country: "", phone: "" },
    shipping_address: { attention: "", street1: "", street2: "", city: "", state: "", zip_code: "", country: "", phone: "" },
    contacts: [contactPerson("ct-Ravi", "Ravi", "", "9000000001")],
    created_at: "",
  },
  remarks: "",
  status: "OPEN",
  confirmed_quote_id: null,
  contact_id: null,
  contact: null,
  oc_number: null,
  sales_order: null,
  followups: [],
  quotes: [],
  created_at: "2026-11-20T10:00:00Z",
  updated_at: "2026-11-20T10:00:00Z",
};

vi.mock("../../products/dms/sales/api/enquiries", async (importOriginal) => ({
  ...(await importOriginal<typeof enquiriesApi>()),
  fetchEnquiries: vi.fn(() => Promise.resolve([ENQUIRY])),
  // Every quote of those enquiries, as `quotations/` sends them (2026-12-09).
  fetchQuotations: vi.fn(() => Promise.resolve(quotesOf([ENQUIRY]))),
  fetchBanks: vi.fn(() => Promise.resolve([])),
  fetchAmcTypesAt: vi.fn(() => Promise.resolve([])),
  fetchProductPresets: vi.fn(() => Promise.resolve([])),
  fetchDealerProfile: vi.fn(() => Promise.resolve(null)),
  // The customer picker of a quote with no enquiry (2026-12-02).
  fetchCustomers: vi.fn(() => Promise.resolve([ENQUIRY.customer])),
  saveQuotation: vi.fn(() => Promise.resolve({ id: "q9" })),
}));

vi.mock("../../products/dms/items/api/items", async (importOriginal) => ({
  ...(await importOriginal<typeof itemsApi>()),
  createItem: vi.fn(),
}));

vi.mock("../../products/dms/sales/api/customers", async (importOriginal) => ({
  ...(await importOriginal<typeof customersApi>()),
  createCustomer: vi.fn(),
}));

vi.mock("../../products/dms/site-services/api/siteServices", async (importOriginal) => ({
  ...(await importOriginal<typeof sitesApi>()),
  listSites: vi.fn(() => Promise.resolve([])),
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
const BACK = encodeURIComponent("/acme-motors/dms/sales/enquiries/e1");

beforeEach(() => {
  // jsdom has no `showModal()` / `close()` on <dialog>: enough for New Customer.
  HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
    this.removeAttribute("open");
    this.dispatchEvent(new Event("close"));
  };
  vi.mocked(fetchMe).mockResolvedValue(me({ memberships: [ownerMembership()] }));
  window.localStorage.clear();
  useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
});

describe("the quote form, opened from an enquiry", () => {
  it("is a page, offers every quote type, and shows the enquiry number as its Reference", async () => {
    renderRoute({
      path: `/acme-motors/dms/sales/quotations/new?enquiry=e1&back=${BACK}`,
      children: screens,
    });

    expect(await screen.findByRole("heading", { level: 1, name: "New Quote" })).toBeInTheDocument();
    const details = screen.getByRole("region", { name: "Quote details" });

    const type = within(details).getByRole("combobox", { name: "Quote Type" });
    expect(type).toBeEnabled();
    expect(within(type).getAllByRole("option").map((option) => option.textContent)).toEqual([
      "Standard Quote",
      "AMC Quote",
    ]);

    expect(await within(details).findByLabelText("Reference")).toHaveValue("ENQ/HO/26-27/0007");
    // The enquiry is fixed by the page: no picker, and no box above the form any more.
    expect(within(details).queryByText(/Select Enquiry/)).not.toBeInTheDocument();
    expect(screen.queryByText("Quotation for enquiry")).not.toBeInTheDocument();
  });

  it("starts the To block from the customer's email, GSTIN and place of supply", async () => {
    vi.mocked(fetchEnquiries).mockResolvedValueOnce([
      {
        ...ENQUIRY,
        customer: {
          ...ENQUIRY.customer,
          email: "accounts@acme.example",
          gstin: "29AABCU9603R1ZJ",
          place_of_supply: "Karnataka",
        },
      },
    ]);
    renderRoute({
      path: `/acme-motors/dms/sales/quotations/new?enquiry=e1&back=${BACK}`,
      children: screens,
    });
    await screen.findByRole("heading", { level: 1, name: "New Quote" });

    expect(await screen.findByDisplayValue("29AABCU9603R1ZJ")).toBeInTheDocument();
    expect(screen.getByDisplayValue("accounts@acme.example")).toBeInTheDocument();
    expect(screen.getByDisplayValue("Karnataka")).toBeInTheDocument();
  });

  it("keeps the same Reference when the type is changed to AMC", async () => {
    renderRoute({
      path: `/acme-motors/dms/sales/quotations/new?enquiry=e1&back=${BACK}`,
      children: screens,
    });

    const details = await screen.findByRole("region", { name: "Quote details" });
    // Once the form has filled itself in from the enquiry (its first render is empty).
    await within(details).findByLabelText("Reference");
    await screen.findByDisplayValue("Acme Foods");
    fireEvent.change(within(details).getByRole("combobox", { name: "Quote Type" }), {
      target: { value: "AMC" },
    });
    expect(within(details).getByLabelText("Reference")).toHaveValue("ENQ/HO/26-27/0007");
    expect(await within(details).findByLabelText(/^AMC Type/)).toBeInTheDocument();
  });

  it("says To (Customer), and plain GSTIN / PAN on both sides (2026-12-02)", async () => {
    renderRoute({
      path: `/acme-motors/dms/sales/quotations/new?enquiry=e1&back=${BACK}`,
      children: screens,
    });
    await screen.findByDisplayValue("Acme Foods");

    expect(screen.getByRole("heading", { name: "To (Customer)" })).toBeInTheDocument();
    expect(screen.queryByText(/Company \/ Contact/)).not.toBeInTheDocument();
    expect(screen.getAllByText("GSTIN")).toHaveLength(2);
    expect(screen.getAllByText("PAN")).toHaveLength(2);
    expect(screen.queryByText(/Our GSTIN|Our PAN|Customer GSTIN|Customer PAN/)).not.toBeInTheDocument();
  });

  it("offers the bank accounts of the enquiry's territory, its default chosen (R4)", async () => {
    vi.mocked(fetchEnquiries).mockResolvedValue([{ ...ENQUIRY, territory_id: "t-north" }]);
    vi.mocked(fetchBanks).mockImplementation((_org, territory) =>
      Promise.resolve(
        territory === "t-north"
          ? [
              { id: "n1", bank_name: "North One", account_no: "1", ifsc_code: "I" },
              { id: "n2", bank_name: "North Two", account_no: "2", ifsc_code: "I", is_default: true },
            ]
          : [{ id: "ho", bank_name: "Head Office", account_no: "9", ifsc_code: "I", is_default: true }],
      ),
    );
    renderRoute({
      path: `/acme-motors/dms/sales/quotations/new?enquiry=e1&back=${BACK}`,
      children: screens,
    });

    const option = await screen.findByRole("option", { name: /North Two/ });
    const picker = option.closest("select")!;
    await waitFor(() => expect(picker).toHaveValue("n2"));
    expect(screen.queryByRole("option", { name: /Head Office/ })).not.toBeInTheDocument();
    vi.mocked(fetchEnquiries).mockImplementation(() => Promise.resolve([ENQUIRY]));
    vi.mocked(fetchBanks).mockImplementation(() => Promise.resolve([]));
  });

  it("goes back to the enquiry on Cancel", async () => {
    const { router } = renderRoute({
      path: `/acme-motors/dms/sales/quotations/new?enquiry=e1&back=${BACK}`,
      children: screens,
    });

    fireEvent.click(await screen.findByRole("button", { name: "Cancel" }));
    expect(router.state.location.pathname).toBe("/acme-motors/dms/sales/enquiries/e1");
  });
});

describe("Standard or AMC; an enquiry's quote is made on the enquiry (the owner, 2026-12-02)", () => {
  const FROM_QUOTATIONS = `/acme-motors/dms/sales/quotations/new?back=${encodeURIComponent(
    "/acme-motors/dms/sales/quotations",
  )}`;

  it("has no enquiry picker: New Quote on Quotations is a direct quote", async () => {
    renderRoute({ path: FROM_QUOTATIONS, children: screens });
    const details = await screen.findByRole("region", { name: "Quote details" });

    // A quote of an enquiry is made on the enquiry; here the customer is picked.
    expect(within(details).queryByRole("combobox", { name: /Enquiry/ })).not.toBeInTheDocument();
    expect(within(details).getByRole("combobox", { name: /^Customer/ })).toBeInTheDocument();
    expect(within(details).getByLabelText("Reference")).toHaveValue("");
  });

  it("shows the AMC fields only for an AMC, on the same enquiry", async () => {
    renderRoute({
      path: `/acme-motors/dms/sales/quotations/new?enquiry=e1&back=${BACK}`,
      children: screens,
    });
    const details = await screen.findByRole("region", { name: "Quote details" });
    await waitFor(() => expect(within(details).getByRole("combobox", { name: "Quote Type" })).toBeEnabled());

    // A Standard quote has no AMC fields at all (2026-12-02; they were greyed).
    expect(within(details).queryByLabelText(/^AMC Type/)).not.toBeInTheDocument();
    expect(within(details).queryByLabelText(/Service Interval/)).not.toBeInTheDocument();

    fireEvent.change(within(details).getByRole("combobox", { name: "Quote Type" }), {
      target: { value: "AMC" },
    });
    expect(within(details).getByLabelText(/^AMC Type/)).toBeEnabled();
    expect(within(details).getByLabelText(/Service Interval/)).toBeEnabled();

    // And gone again when switched back.
    fireEvent.change(within(details).getByRole("combobox", { name: "Quote Type" }), {
      target: { value: "STANDARD" },
    });
    expect(within(details).queryByLabelText(/^AMC Type/)).not.toBeInTheDocument();
    fireEvent.change(within(details).getByRole("combobox", { name: "Quote Type" }), {
      target: { value: "AMC" },
    });
    // Still for the same enquiry, whatever the type.
    expect(within(details).getByLabelText("Reference")).toHaveValue("ENQ/HO/26-27/0007");
  });

  it("offers Net 15 / 30 / 45 / 90 validity, Net 30 by default, counted from sending", async () => {
    // 2026-11-30: validity is its own field; the default terms no longer say it.
    renderRoute({
      path: `/acme-motors/dms/sales/quotations/new?enquiry=e1&back=${BACK}`,
      children: screens,
    });
    const details = await screen.findByRole("region", { name: "Quote details" });
    await screen.findByDisplayValue("Acme Foods");

    const validity = within(details).getByRole("combobox", { name: "Validity" });
    expect(within(validity).getAllByRole("option").map((o) => o.textContent)).toEqual([
      "Net 15",
      "Net 30",
      "Net 45",
      "Net 90",
    ]);
    expect(validity).toHaveValue("30");
    fireEvent.change(validity, { target: { value: "45" } });
    expect(within(details).getByText("Valid for 45 days from the day it is sent.")).toBeInTheDocument();
    expect(screen.queryByDisplayValue(/Validity: 30 days/)).not.toBeInTheDocument();
  });

  it("saves as a draft or sends", async () => {
    renderRoute({
      path: `/acme-motors/dms/sales/quotations/new?enquiry=e1&back=${BACK}`,
      children: screens,
    });
    expect(await screen.findByRole("button", { name: "Save as Draft" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save and Send" })).toBeInTheDocument();
  });
});

describe("quote lines pick DMS items (2026-11-27)", () => {
  it("offers code · name, any sellable item; a picked item fills its unit and sales description", async () => {
    vi.mocked(fetchProductPresets).mockResolvedValue([
      {
        id: "p1",
        name: "RO Membrane 4040",
        item_code: "ITM-0002",
        unit: "set",
        sales_description: "RO element",
        hsn: "842199",
        base_price: 8500,
        gst_rate: 18,
      },
      { id: "p2", name: "AMC plan", unit: "year", sales_description: "", hsn: "", base_price: 1, gst_rate: 18 },
    ]);
    renderRoute({
      path: `/acme-motors/dms/sales/quotations/new?enquiry=e1&back=${BACK}`,
      children: screens,
    });
    await screen.findByDisplayValue("Acme Foods");

    // The first line, which the form starts with: its item is SEARCHED and
    // picked (2026-12-02), by name or code; every sellable item is offered.
    const picker = screen.getByRole("combobox", { name: "Item on line 1" });
    fireEvent.focus(picker);
    expect(await screen.findByRole("option", { name: /AMC plan/ })).toBeInTheDocument();
    fireEvent.change(picker, { target: { value: "ITM-0002" } });
    fireEvent.mouseDown(await screen.findByRole("option", { name: /RO Membrane 4040/ }));

    expect(picker).toHaveValue("RO Membrane 4040");
    expect(screen.getByRole("combobox", { name: "Unit of line 1" })).toHaveValue("set");
    expect(screen.getByLabelText("Description on line 1")).toHaveValue("RO element");
  });

  it("adds a new item in a dialog and puts it on the line", async () => {
    vi.mocked(fetchProductPresets).mockResolvedValue([]);
    vi.mocked(createItem).mockResolvedValue({
      id: "p9",
      name: "Softener 10",
      unit: "nos",
      sales_description: "",
      hsn: "",
      base_price: 4200,
      gst_rate: 18,
    } as never);
    renderRoute({
      path: `/acme-motors/dms/sales/quotations/new?enquiry=e1&back=${BACK}`,
      children: screens,
    });
    await screen.findByDisplayValue("Acme Foods");

    const picker = screen.getByRole("combobox", { name: "Item on line 1" });
    fireEvent.focus(picker);
    fireEvent.change(picker, { target: { value: "Softener 10" } });
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Add new item “Softener 10”/ }));

    const dialog = await screen.findByRole("dialog", { name: "New Item" });
    // Never a form inside the quote's form (2026-12-03): the browser then sent
    // the whole page as a GET and the item was never saved.
    expect(dialog.closest("form#quote-form")).toBeNull();
    expect(within(dialog).getByLabelText(/^Name/)).toHaveValue("Softener 10");
    fireEvent.change(within(dialog).getByLabelText(/Selling price/), { target: { value: "4200" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save Item" }));

    await waitFor(() => expect(createItem).toHaveBeenCalled());
    // Saving the item does not also try to save the quote.
    expect(saveQuotation).not.toHaveBeenCalled();
    // Still on New Quote, the new item on the line with its price; no description needed.
    await waitFor(() => expect(picker).toHaveValue("Softener 10"));
    expect(screen.getByRole("heading", { level: 1, name: "New Quote" })).toBeInTheDocument();
    expect(screen.getByLabelText("Description on line 1")).toHaveValue("");
  });
});

describe("a quote with no enquiry (the owner, 2026-12-02, Zoho's way)", () => {
  const FROM_QUOTATIONS = `/acme-motors/dms/sales/quotations/new?back=${encodeURIComponent(
    "/acme-motors/dms/sales/quotations",
  )}`;
  const customerBox = () => screen.getByRole("combobox", { name: /^Customer/ });

  it("will not save without a customer", async () => {
    renderRoute({ path: FROM_QUOTATIONS, children: screens });
    await screen.findByRole("region", { name: "Quote details" });

    fireEvent.click(screen.getByRole("button", { name: "Save as Draft" }));
    expect(
      (await screen.findAllByText(/Choose the customer this quote is for/)).length,
    ).toBeGreaterThan(0);
    expect(saveQuotation).not.toHaveBeenCalled();
  });

  it("picks a customer, fills To from them, and saves with no enquiry", async () => {
    vi.mocked(fetchBanks).mockResolvedValue([
      { id: "b1", bank_name: "SBI", account_no: "1", ifsc_code: "SBIN0", is_default: true },
    ]);
    renderRoute({ path: FROM_QUOTATIONS, children: screens });
    await screen.findByRole("region", { name: "Quote details" });

    // Typing the customer's exact name picks them; To fills from the customer.
    await waitFor(() => expect(fetchCustomers).toHaveBeenCalled());
    fireEvent.change(customerBox(), { target: { value: "Acme Foods" } });
    expect(await screen.findByDisplayValue("Quotation for Acme Foods")).toBeInTheDocument();
    expect(screen.getAllByDisplayValue("Acme Foods").length).toBeGreaterThan(0);
    expect(screen.getByDisplayValue("Ravi")).toBeInTheDocument();
    // The To block stays editable.
    expect(screen.getByDisplayValue(/Rajajinagar/)).not.toHaveAttribute("readonly");

    fireEvent.change(screen.getByLabelText("Reference"), { target: { value: "PO-77" } });
    // A custom line (no item): its description is what it says.
    fireEvent.change(screen.getByLabelText("Description on line 1"), {
      target: { value: "RO plant" },
    });
    // Our own address (no dealer profile in this test).
    const fromAddress = document.querySelector('[data-field="from_details.address"]');
    fireEvent.change(fromAddress!, { target: { value: "Peenya, Bengaluru" } });
    await waitFor(() => expect(screen.getByRole("button", { name: "Save as Draft" })).toBeEnabled());
    fireEvent.click(screen.getByRole("button", { name: "Save as Draft" }));

    await waitFor(() => expect(saveQuotation).toHaveBeenCalled());
    const [, enquiryId, body] = vi.mocked(saveQuotation).mock.calls[0]!;
    expect(enquiryId).toBeNull();
    expect(body).toMatchObject({ customer_id: "c1", reference_no: "PO-77", status: "DRAFT" });
  });

  it("adds a new customer in a dialog, without leaving the quote", async () => {
    const SRI = { ...ENQUIRY.customer, id: "c9", name: "Sri Water", contacts: [] };
    vi.mocked(createCustomer).mockResolvedValue({ ...SRI, contacts: [] } as never);
    renderRoute({ path: FROM_QUOTATIONS, children: screens });
    await screen.findByRole("region", { name: "Quote details" });
    // Typed before adding the customer: the dialog must not lose it.
    fireEvent.change(screen.getByLabelText("Reference"), { target: { value: "PO-1" } });

    fireEvent.focus(customerBox());
    fireEvent.change(customerBox(), { target: { value: "Sri Water" } });
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Add new customer “Sri Water”/ }));

    const dialog = await screen.findByRole("dialog", { name: "New Customer" });
    expect(within(dialog).getByLabelText(/^Display Name/)).toHaveValue("Sri Water");
    vi.mocked(fetchCustomers).mockResolvedValue([ENQUIRY.customer, SRI]);
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));

    await waitFor(() => expect(createCustomer).toHaveBeenCalled());
    // Still on New Quote, with the new customer picked.
    await waitFor(() => expect(customerBox()).toHaveValue("Sri Water"));
    expect(screen.getByRole("heading", { level: 1, name: "New Quote" })).toBeInTheDocument();
    expect(screen.getAllByDisplayValue("Sri Water").length).toBeGreaterThan(1);
    expect(screen.getByLabelText("Reference")).toHaveValue("PO-1");
  });
});
