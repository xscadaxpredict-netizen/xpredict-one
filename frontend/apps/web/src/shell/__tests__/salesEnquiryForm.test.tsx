/**
 * Sales -> Enquiries -> New Enquiry / Edit enquiry ON THEIR OWN PAGE (the owner,
 * 2026-11-27; they were a dialog), and the CUSTOMER PICKED, NOT TYPED: the
 * customer holds contact person, phone, email, address and pincode; the page
 * shows them read only and sends only `customer_id`. Company AND Contact are
 * search-and-pick fields (2026-11-30), with no "+ New" buttons: a name nobody
 * has is offered in the list as "+ Add new company / contact", which opens
 * that dialog with the name, and what it adds becomes the enquiry's.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as enquiriesApi from "../../products/dms/sales/api/enquiries";
import type * as customersApi from "../../products/dms/sales/api/customers";
import type * as contactsApi from "../../products/dms/sales/api/contacts";
import { createContact } from "../../products/dms/sales/api/contacts";
import { createEnquiry, fetchEnquiries, updateEnquiry } from "../../products/dms/sales/api/enquiries";
import { createCustomer } from "../../products/dms/sales/api/customers";
import type { Customer, Enquiry } from "../../products/dms/sales/api/types";
import { ApiError } from "@xpredict/api-client";
import DmsRoutes from "../../products/dms/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

const ACME_CUSTOMER: Customer = {
  id: "c1",
  name: "Acme Foods",
  email: "",
  gstin: "",
  billing_address: { street1: "Rajajinagar", street2: "", city: "", state: "", zip_code: "560010", country: "" },
  shipping_address: { street1: "", street2: "", city: "", state: "", zip_code: "", country: "" },
  contacts: [{ id: "ct-Ravi", name: "Ravi", email: "", phone: "9000000001" }],
  created_at: "",
};

const BLUE: Customer = {
  id: "c2",
  name: "Blue Hotels",
  email: "meena@blue.example",
  gstin: "",
  billing_address: { street1: "MG Road", street2: "", city: "", state: "", zip_code: "560001", country: "" },
  shipping_address: { street1: "", street2: "", city: "", state: "", zip_code: "", country: "" },
  contacts: [{ id: "ct-Meena", name: "Meena", email: "", phone: "9000000002" }],
  created_at: "",
};

const ACME: Enquiry = {
  id: "e1",
  enquiry_no: "ENQ/HO/26-27/0001",
  customer_id: "c1",
  customer_name: "Acme Foods",
  customer: ACME_CUSTOMER,
  remarks: "Wants a 10 KLD plant",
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
  fetchEnquiries: vi.fn(() => Promise.resolve([ACME])),
  fetchCustomers: vi.fn(() => Promise.resolve([ACME_CUSTOMER, BLUE])),
  createEnquiry: vi.fn(() => Promise.resolve({ ...ACME, id: "e9" })),
  updateEnquiry: vi.fn(() => Promise.resolve(ACME)),
}));

vi.mock("../../products/dms/sales/api/customers", async (importOriginal) => ({
  ...(await importOriginal<typeof customersApi>()),
  createCustomer: vi.fn(() =>
    Promise.resolve({
      ...BLUE,
      id: "c9",
      name: "Sri Water",
      contacts: [{ id: "ct-anil", name: "Anil", email: "", phone: "" }],
      updated_at: "",
      enquiry_count: 0,
      order_count: 0,
    }),
  ),
}));

vi.mock("../../products/dms/sales/api/contacts", async (importOriginal) => ({
  ...(await importOriginal<typeof contactsApi>()),
  // Everybody's contacts, for an enquiry with no company picked yet.
  fetchContactPicker: vi.fn(() =>
    Promise.resolve([
      { ...BLUE.contacts[0]!, company: { id: "c2", name: "Blue Hotels" }, enquiry_count: 0, created_at: "", updated_at: "" },
      { id: "ct-solo", name: "Kiran", email: "", phone: "9000000009", company: null, enquiry_count: 0, created_at: "", updated_at: "" },
    ]),
  ),
  createContact: vi.fn(() =>
    Promise.resolve({
      id: "ct-new",
      name: "Lakshmi",
      email: "",
      phone: "",
      company: { id: "c1", name: "Acme Foods" },
      enquiry_count: 0,
      created_at: "",
      updated_at: "",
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
const LIST = "/acme-motors/dms/sales/enquiries";

const EVERYTHING = [
  "dms.enquiry.create",
  "dms.enquiry.update",
  "dms.customer.create",
  "dms.contact.create",
];

/** The owner, holding what the page uses (the real `/me` sends the owner all). */
function signIn(permissions: string[] = EVERYTHING) {
  const owner = ownerMembership();
  vi.mocked(fetchMe).mockResolvedValue(
    me({
      memberships: [
        {
          ...owner,
          apps: owner.apps.map((app) =>
            app.key === "dms"
              ? {
                  ...app,
                  // Edit is `dms.enquiry.update` (`permissions/0029`).
                  permissions,
                }
              : app,
          ),
        },
      ],
    }),
  );
}

/* jsdom has no `showModal()` / `close()` on <dialog>: enough of them for the customer dialog. */
beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
    this.removeAttribute("open");
    this.dispatchEvent(new Event("close"));
  };
});

beforeEach(() => {
  vi.clearAllMocks();
  signIn();
  window.localStorage.clear();
  useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
});

async function pickCustomer(search: string, name: RegExp) {
  const picker = customerBox();
  fireEvent.focus(picker);
  fireEvent.change(picker, { target: { value: search } });
  fireEvent.mouseDown(await screen.findByRole("option", { name }));
}

describe("New Enquiry, on its own page", () => {
  it("opens from the list as a page, with no contact fields of its own", async () => {
    const { router } = renderRoute({ path: LIST, children: screens });
    await screen.findByRole("table");

    fireEvent.click(screen.getByRole("button", { name: "New Enquiry" }));

    expect(await screen.findByRole("heading", { level: 1, name: "New Enquiry" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe(`${LIST}/new`);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    // The customer holds these now (2026-11-27).
    for (const label of [/Contact Person/, /Phone Number/, /^Address/, /^Pincode/]) {
      expect(screen.queryByLabelText(label)).not.toBeInTheDocument();
    }
    expect(screen.queryByLabelText("Enquiry Number")).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Initial Follow-up" })).toBeInTheDocument();
  });

  it("shows the picked customer's details and sends only the customer", async () => {
    const { router } = renderRoute({ path: `${LIST}/new?back=${encodeURIComponent(LIST)}`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Enquiry" });

    await pickCustomer("blue", /Blue Hotels/);
    const shown = within(screen.getByLabelText("Company details"));
    expect(shown.getByText(/MG Road/)).toBeInTheDocument();
    // Its contacts are offered; the one picked goes with the enquiry (2026-11-30).
    fireEvent.focus(contactBox());
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Meena/ }));
    expect(contactBox()).toHaveValue("Meena");
    fireEvent.change(screen.getByLabelText(/Enquiry Remarks/), { target: { value: "Laundry water reuse" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Enquiry" }));

    await waitFor(() => expect(createEnquiry).toHaveBeenCalled());
    const body = vi.mocked(createEnquiry).mock.calls[0]![1];
    expect(body).toEqual({
      customer_id: "c2",
      contact_id: "ct-Meena",
      remarks: "Laundry water reuse",
      followup_remarks: "",
      followup_next_date: null,
      agent_name: "",
      lead_fee: 0,
    });
    await waitFor(() => expect(router.state.location.pathname).toBe(`${LIST}/e9`));
  });

  it("will not save without a picked customer", async () => {
    renderRoute({ path: `${LIST}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Enquiry" });

    // A name nobody has is not a customer.
    fireEvent.change(customerBox(), { target: { value: "Nobody Ltd" } });
    fireEvent.change(screen.getByLabelText(/Enquiry Remarks/), { target: { value: "x" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Enquiry" }));

    expect(await screen.findByText(/Choose the company or the contact this enquiry is for/)).toBeInTheDocument();
    expect(createEnquiry).not.toHaveBeenCalled();
  });

  it("adds a new customer from the picker, and the enquiry is for them", async () => {
    renderRoute({ path: `${LIST}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Enquiry" });

    const picker = customerBox();
    fireEvent.focus(picker);
    fireEvent.change(picker, { target: { value: "Sri Water" } });
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Add new company “Sri Water”/ }));

    const dialog = await screen.findByRole("dialog", { name: "New Company" });
    expect(within(dialog).getByLabelText(/^Name/)).toHaveValue("Sri Water");
    fireEvent.click(within(dialog).getByRole("button", { name: "Add Company" }));

    await waitFor(() => expect(createCustomer).toHaveBeenCalled());
    // The new company's attached contact is offered.
    expect(customerBox()).toHaveValue("Sri Water");
    fireEvent.focus(contactBox());
    expect(await screen.findByRole("option", { name: /Anil/ })).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/Enquiry Remarks/), { target: { value: "RO plant" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Enquiry" }));
    await waitFor(() => expect(createEnquiry).toHaveBeenCalled());
    expect(vi.mocked(createEnquiry).mock.calls[0]![1]).toMatchObject({ customer_id: "c9" });
  });

  it("has no separate New Company or New Contact button", async () => {
    renderRoute({ path: `${LIST}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Enquiry" });

    expect(screen.queryByRole("button", { name: /New Company/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /New Contact/ })).not.toBeInTheDocument();
  });

  it("searches contacts, and a contact attached to a company brings the company", async () => {
    renderRoute({ path: `${LIST}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Enquiry" });

    // With no company picked, everybody's contacts are searched (by phone too).
    fireEvent.focus(contactBox());
    fireEvent.change(contactBox(), { target: { value: "0002" } });
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Meena/ }));

    expect(contactBox()).toHaveValue("Meena");
    expect(customerBox()).toHaveValue("Blue Hotels");
  });

  it("adds a new contact from the picker, and the enquiry names them", async () => {
    renderRoute({ path: `${LIST}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Enquiry" });
    await pickCustomer("acme", /Acme Foods/);

    fireEvent.focus(contactBox());
    fireEvent.change(contactBox(), { target: { value: "Lakshmi" } });
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Add new contact “Lakshmi”/ }));

    const dialog = await screen.findByRole("dialog", { name: "New Contact" });
    expect(within(dialog).getByLabelText(/^Name/)).toHaveValue("Lakshmi");
    fireEvent.click(within(dialog).getByRole("button", { name: "Add Contact" }));

    await waitFor(() => expect(createContact).toHaveBeenCalled());
    // Started attached to the picked company.
    expect(vi.mocked(createContact).mock.calls[0]![1]).toMatchObject({ name: "Lakshmi", company_id: "c1" });
    await waitFor(() => expect(contactBox()).toHaveValue("Lakshmi"));

    fireEvent.change(screen.getByLabelText(/Enquiry Remarks/), { target: { value: "RO plant" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Enquiry" }));
    await waitFor(() => expect(createEnquiry).toHaveBeenCalled());
    expect(vi.mocked(createEnquiry).mock.calls[0]![1]).toMatchObject({
      customer_id: "c1",
      contact_id: "ct-new",
    });
  });

  it("offers no Add to somebody who may not add companies or contacts", async () => {
    signIn(["dms.enquiry.create", "dms.enquiry.update"]);
    renderRoute({ path: `${LIST}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Enquiry" });

    fireEvent.focus(customerBox());
    fireEvent.change(customerBox(), { target: { value: "Sri Water" } });
    expect(screen.queryByRole("option", { name: /Add new company/ })).not.toBeInTheDocument();
    fireEvent.focus(contactBox());
    fireEvent.change(contactBox(), { target: { value: "Lakshmi" } });
    expect(screen.queryByRole("option", { name: /Add new contact/ })).not.toBeInTheDocument();
  });

  it("stays on the page and says why when the server refuses", async () => {
    vi.mocked(createEnquiry).mockRejectedValueOnce(
      new ApiError({
        type: "about:blank",
        title: "Conflict",
        status: 409,
        detail: "“Head office” has no code yet.",
        code: "territory_code_missing",
        trace_id: "",
      }),
    );
    const { router } = renderRoute({ path: `${LIST}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Enquiry" });

    await pickCustomer("acme", /Acme Foods/);
    fireEvent.change(screen.getByLabelText(/Enquiry Remarks/), { target: { value: "Small unit" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Enquiry" }));

    expect(await screen.findByText(/has no code yet/)).toBeInTheDocument();
    expect(router.state.location.pathname).toBe(`${LIST}/new`);
    expect(screen.getByLabelText(/Enquiry Remarks/)).toHaveValue("Small unit");
  });
});

describe("Edit enquiry, on its own page", () => {
  it("opens from the row's ⋮ with its customer picked, the number read only, no first follow-up", async () => {
    const { router } = renderRoute({ path: LIST, children: screens });
    await screen.findByRole("table");

    fireEvent.keyDown(screen.getByRole("button", { name: "More actions for Acme Foods" }), { key: "Enter" });
    const menu = await screen.findByRole("menu");
    fireEvent.click(within(menu).getByRole("menuitem", { name: "Edit" }));

    expect(await screen.findByRole("heading", { level: 1, name: "Edit Enquiry" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe(`${LIST}/e1/edit`);
    expect(screen.getByLabelText("Enquiry Number")).toHaveAttribute("readonly");
    expect(customerBox()).toHaveValue("Acme Foods");
    expect(within(screen.getByLabelText("Company details")).getByText(/Rajajinagar/)).toBeInTheDocument();
    expect(screen.getByLabelText(/Enquiry Remarks/)).toHaveValue("Wants a 10 KLD plant");
    expect(screen.queryByRole("heading", { name: "Initial Follow-up" })).not.toBeInTheDocument();
  });

  it("saves the customer and remarks, and goes back where it came from", async () => {
    const back = `${LIST}/e1`;
    const { router } = renderRoute({
      path: `${LIST}/e1/edit?back=${encodeURIComponent(back)}`,
      children: screens,
    });
    await screen.findByRole("heading", { level: 1, name: "Edit Enquiry" });

    fireEvent.change(screen.getByLabelText(/Enquiry Remarks/), { target: { value: "Wants a 20 KLD plant" } });
    fireEvent.click(screen.getByRole("button", { name: "Update Enquiry" }));

    await waitFor(() => expect(updateEnquiry).toHaveBeenCalled());
    const [, id, body] = vi.mocked(updateEnquiry).mock.calls[0]!;
    expect(id).toBe("e1");
    expect(body).toEqual({
      customer_id: "c1",
      contact_id: null,
      remarks: "Wants a 20 KLD plant",
      agent_name: "",
      lead_fee: 0,
    });
    await waitFor(() => expect(router.state.location.pathname).toBe(back));
  });

  it("never goes back to a page outside this organisation's DMS", async () => {
    const { router } = renderRoute({
      path: `${LIST}/e1/edit?back=${encodeURIComponent("https://evil.example/")}`,
      children: screens,
    });
    await screen.findByRole("heading", { level: 1, name: "Edit Enquiry" });

    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

    await waitFor(() => expect(router.state.location.pathname).toBe(LIST));
  });

  it("says so when the enquiry is gone", async () => {
    renderRoute({ path: `${LIST}/missing/edit`, children: screens });

    expect(await screen.findByText(/That enquiry no longer exists/)).toBeInTheDocument();
  });
});

/** The company picker and the contact picker: both comboboxes (2026-11-30). */
function customerBox() {
  return document.getElementById("enq-customer") as HTMLInputElement;
}

function contactBox() {
  return document.getElementById("enq-contact") as HTMLInputElement;
}

describe("a won enquiry keeps its customer (2026-11-27)", () => {
  it("shows the customer read only, and says why", async () => {
    vi.mocked(fetchEnquiries).mockResolvedValueOnce([{ ...ACME, status: "CLOSED" }]);
    renderRoute({ path: `${LIST}/e1/edit`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "Edit Enquiry" });

    expect(customerBox()).toBeDisabled();
    expect(screen.getByText(/has a confirmed order, so its company cannot change/)).toBeInTheDocument();
    fireEvent.focus(customerBox());
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });
});
