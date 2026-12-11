/**
 * Sales -> Enquiries -> New Enquiry / Edit enquiry ON THEIR OWN PAGE (the owner,
 * 2026-11-27; they were a dialog), and the CUSTOMER PICKED, NOT TYPED: the
 * customer holds contact person, phone, email, address and pincode; the page
 * shows them read only and sends only `customer_id`. Customer AND contact
 * person are search-and-pick fields, with no "+ New" buttons: a customer nobody
 * has is offered as "+ Add new customer", which opens New Customer with the
 * name. Contact persons live inside their customer (2026-12-01): they are added
 * there, and a person picked alone brings their customer.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { quotesOf } from "./salesQuotes";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as enquiriesApi from "../../products/dms/sales/api/enquiries";
import type * as customersApi from "../../products/dms/sales/api/customers";
import type * as contactsApi from "../../products/dms/sales/api/contacts";
import {
  createEnquiry,
  fetchCustomers,
  fetchEnquiries,
  updateEnquiry,
} from "../../products/dms/sales/api/enquiries";
import { createCustomer } from "../../products/dms/sales/api/customers";
import type { Customer, Enquiry } from "../../products/dms/sales/api/types";
import { ApiError } from "@xpredict/api-client";
import DmsRoutes from "../../products/dms/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { contactPerson, CUSTOMER_EXTRAS, me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

const ACME_CUSTOMER: Customer = {
  id: "c1",
  name: "Acme Foods",
  email: "",
  ...CUSTOMER_EXTRAS,
  billing_address: { attention: "", street1: "Rajajinagar", street2: "", city: "", state: "", zip_code: "560010", country: "", phone: "" },
  shipping_address: { attention: "", street1: "", street2: "", city: "", state: "", zip_code: "", country: "", phone: "" },
  contacts: [contactPerson("ct-Ravi", "Ravi", "", "9000000001")],
  created_at: "",
};

const BLUE: Customer = {
  id: "c2",
  name: "Blue Hotels",
  email: "meena@blue.example",
  ...CUSTOMER_EXTRAS,
  billing_address: { attention: "", street1: "MG Road", street2: "", city: "", state: "", zip_code: "560001", country: "", phone: "" },
  shipping_address: { attention: "", street1: "", street2: "", city: "", state: "", zip_code: "", country: "", phone: "" },
  contacts: [contactPerson("ct-Meena", "Meena", "", "9000000002")],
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
  // Every quote of those enquiries, as `quotations/` sends them (2026-12-09).
  fetchQuotations: vi.fn(() => Promise.resolve(quotesOf([ACME]))),
  fetchCustomers: vi.fn(() => Promise.resolve([ACME_CUSTOMER, BLUE])),
  createEnquiry: vi.fn(() => Promise.resolve({ ...ACME, id: "e9" })),
  updateEnquiry: vi.fn(() => Promise.resolve(ACME)),
}));

/** The customer the New Customer page makes in these tests. */
const SRI_WATER = {
  ...BLUE,
  id: "c9",
  name: "Sri Water",
  contacts: [contactPerson("ct-anil", "Anil", "", "")],
};

vi.mock("../../products/dms/sales/api/customers", async (importOriginal) => ({
  ...(await importOriginal<typeof customersApi>()),
  fetchCustomerDirectory: vi.fn(() => Promise.resolve([])),
  createCustomer: vi.fn(() =>
    Promise.resolve({
      ...SRI_WATER,
      updated_at: "",
      enquiry_count: 0,
      order_count: 0,
      territory_name: "",
    }),
  ),
}));

vi.mock("../../products/dms/sales/api/contacts", async (importOriginal) => ({
  ...(await importOriginal<typeof contactsApi>()),
  // Everybody's contact persons, each with their customer, for an enquiry
  // with no customer picked yet.
  fetchContactPicker: vi.fn(() =>
    Promise.resolve([
      {
        id: BLUE.contacts[0]!.id,
        name: BLUE.contacts[0]!.name,
        email: BLUE.contacts[0]!.email,
        phone: BLUE.contacts[0]!.phone,
        customer: { id: "c2", name: "Blue Hotels" },
      },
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
  vi.mocked(fetchCustomers).mockResolvedValue([ACME_CUSTOMER, BLUE]);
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
    const shown = within(screen.getByLabelText("Customer details"));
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

    expect(await screen.findByText(/Choose the customer this enquiry is for/)).toBeInTheDocument();
    expect(createEnquiry).not.toHaveBeenCalled();
  });

  it("adds a new customer from the picker, and the enquiry is for them", async () => {
    renderRoute({ path: `${LIST}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Enquiry" });
    // Typed BEFORE adding the customer: the dialog must not lose it (Q111).
    fireEvent.change(screen.getByLabelText(/Enquiry Remarks/), { target: { value: "RO plant" } });

    const picker = customerBox();
    fireEvent.focus(picker);
    fireEvent.change(picker, { target: { value: "Sri Water" } });
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Add new customer “Sri Water”/ }));

    // NEW CUSTOMER IS A DIALOG OVER THE FORM (2026-12-02), started with the typed name.
    const dialog = await screen.findByRole("dialog", { name: "New Customer" });
    expect(within(dialog).getByLabelText(/^Display Name/)).toHaveValue("Sri Water");
    // Once saved, the enquiry form's list has it.
    vi.mocked(fetchCustomers).mockResolvedValue([ACME_CUSTOMER, BLUE, SRI_WATER]);
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));

    await waitFor(() => expect(createCustomer).toHaveBeenCalled());
    // Still on New Enquiry, nothing lost, the new customer picked, its contact person offered.
    await waitFor(() => expect(customerBox()).toHaveValue("Sri Water"));
    expect(screen.getByRole("heading", { level: 1, name: "New Enquiry" })).toBeInTheDocument();
    expect(screen.getByLabelText(/Enquiry Remarks/)).toHaveValue("RO plant");
    fireEvent.focus(contactBox());
    expect(await screen.findByRole("option", { name: /Anil/ })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Save Enquiry" }));
    await waitFor(() => expect(createEnquiry).toHaveBeenCalled());
    expect(vi.mocked(createEnquiry).mock.calls[0]![1]).toMatchObject({ customer_id: "c9" });
  });

  it("has no separate New Customer button", async () => {
    renderRoute({ path: `${LIST}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Enquiry" });

    expect(screen.queryByRole("button", { name: /New Customer/ })).not.toBeInTheDocument();
  });

  it("searches contact persons, and a person brings their customer", async () => {
    renderRoute({ path: `${LIST}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Enquiry" });

    // With no customer picked, everybody's people are searched (by phone too).
    fireEvent.focus(contactBox());
    fireEvent.change(contactBox(), { target: { value: "0002" } });
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Meena/ }));

    expect(contactBox()).toHaveValue("Meena");
    expect(customerBox()).toHaveValue("Blue Hotels");
  });

  it("offers no Add to somebody who may not add customers, and never a contact person", async () => {
    signIn(["dms.enquiry.create", "dms.enquiry.update"]);
    renderRoute({ path: `${LIST}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Enquiry" });

    fireEvent.focus(customerBox());
    fireEvent.change(customerBox(), { target: { value: "Sri Water" } });
    expect(screen.queryByRole("option", { name: /Add new customer/ })).not.toBeInTheDocument();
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
    expect(within(screen.getByLabelText("Customer details")).getByText(/Rajajinagar/)).toBeInTheDocument();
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

/** The customer picker and the contact-person picker: both comboboxes. */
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
    expect(screen.getByText(/has a confirmed order, so its customer cannot change/)).toBeInTheDocument();
    fireEvent.focus(customerBox());
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });
});
