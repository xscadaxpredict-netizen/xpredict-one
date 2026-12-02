/**
 * Sales -> Companies (the owner, 2026-11-26; reshaped 2026-11-30): first in the
 * Sales sidebar, the list format with NO filter, ONE ROW PER COMPANY with its
 * Territory (two companies may share a name in two territories), a panel at its
 * own address with six tabs -- Details, Address, Contacts, Enquiries,
 * Quotations, Sales Orders -- and New / Edit in a white dialog. No delete.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as customersApi from "../../products/dms/sales/api/customers";
import type * as enquiriesApi from "../../products/dms/sales/api/enquiries";
import type * as ordersApi from "../../products/dms/sales/api/salesOrders";
import type { Enquiry, SalesOrder } from "../../products/dms/sales/api/types";
import {
  createCustomer,
  updateCustomer,
  type CustomerRecord,
} from "../../products/dms/sales/api/customers";
import { fetchEnquiries } from "../../products/dms/sales/api/enquiries";
import { fetchSalesOrders } from "../../products/dms/sales/api/salesOrders";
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

function customer(overrides: Partial<CustomerRecord>): CustomerRecord {
  return {
    id: "c1",
    name: "Acme Foods",
    email: "ravi@acme.example",
    gstin: "",
    billing_address: { street1: "12 Mill Road", street2: "", city: "", state: "", zip_code: "560001", country: "" },
    shipping_address: { street1: "", street2: "", city: "", state: "", zip_code: "", country: "" },
    contacts: [{ id: "ct-Ravi", name: "Ravi", email: "", phone: "9000000001" }],
    created_at: "2026-11-20T10:00:00Z",
    updated_at: "2026-11-20T10:00:00Z",
    enquiry_count: 2,
    order_count: 1,
    territory_name: "Delhi Motors",
    ...overrides,
  };
}

const CUSTOMERS: CustomerRecord[] = [
  customer({}),
  customer({
    id: "c2",
    name: "Blue Hotels",
    email: "",
    contacts: [{ id: "ct-blue", name: "", email: "", phone: "9000000002" }],
  }),
];

vi.mock("../../products/dms/sales/api/customers", async (importOriginal) => ({
  ...(await importOriginal<typeof customersApi>()),
  fetchCustomerDirectory: vi.fn(() => Promise.resolve(CUSTOMERS)),
  createCustomer: vi.fn(() => Promise.resolve({ ...CUSTOMERS[1]!, id: "c9", name: "New One" })),
  updateCustomer: vi.fn(() => Promise.resolve(CUSTOMERS[0])),
}));

/*
 * Two enquiries for Acme (one with two quotes) and one for Blue Hotels; one
 * sales order each for Acme's first enquiry and Blue's. The company's tabs
 * must show only Acme's.
 */
const ENQUIRIES = [
  {
    id: "e1",
    enquiry_no: "ENQ/DLM/26-27/0001",
    customer_id: "c1",
    status: "CLOSED",
    created_at: "2026-11-21T10:00:00Z",
    quotes: [
      { id: "q1", quote_no: "QT/DLM/26-27/0001", type: "STANDARD", status: "CONFIRMED", amount: 118000 },
      { id: "q2", quote_no: "QT/DLM/26-27/0002", type: "AMC", status: "REJECTED", amount: 5000 },
    ],
  },
  {
    id: "e2",
    enquiry_no: "ENQ/DLM/26-27/0002",
    customer_id: "c1",
    status: "OPEN",
    created_at: "2026-11-22T10:00:00Z",
    quotes: [],
  },
  {
    id: "e3",
    enquiry_no: "ENQ/DLM/26-27/0003",
    customer_id: "c2",
    status: "QUOTED",
    created_at: "2026-11-23T10:00:00Z",
    quotes: [{ id: "q3", quote_no: "QT/DLM/26-27/0003", type: "STANDARD", status: "SENT", amount: 1 }],
  },
] as unknown as Enquiry[];

const ORDERS = [
  {
    id: "o1",
    order_no: "OC/DLM/26-27/0001",
    enquiry_id: "e1",
    status: "CONFIRMED",
    order_date: "2026-11-24",
    amount: 118000,
  },
  {
    id: "o3",
    order_no: "OC/DLM/26-27/0003",
    enquiry_id: "e3",
    status: "DRAFT",
    order_date: "2026-11-25",
    amount: 1,
  },
] as unknown as SalesOrder[];

vi.mock("../../products/dms/sales/api/enquiries", async (importOriginal) => ({
  ...(await importOriginal<typeof enquiriesApi>()),
  fetchEnquiries: vi.fn(() => Promise.resolve(ENQUIRIES)),
}));

vi.mock("../../products/dms/sales/api/salesOrders", async (importOriginal) => ({
  ...(await importOriginal<typeof ordersApi>()),
  fetchSalesOrders: vi.fn(() => Promise.resolve(ORDERS)),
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
const BASE = "/acme-motors/dms/sales/companies";

/** The owner, holding these DMS permissions (the real `/me` sends the owner all). */
function signedInWith(permissions: string[]) {
  const owner = ownerMembership();
  vi.mocked(fetchMe).mockResolvedValue(
    me({
      memberships: [
        {
          ...owner,
          apps: owner.apps.map((app) => (app.key === "dms" ? { ...app, permissions } : app)),
        },
      ],
    }),
  );
}

const EVERYTHING = [
  "dms.customer.view",
  "dms.customer.create",
  "dms.customer.update",
  "dms.enquiry.view",
  "dms.order.view",
];

/*
 * jsdom has no `showModal()` / `close()` on <dialog>. Just enough of them for
 * the customer dialog: `open` and the `close` event.
 */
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
  signedInWith(EVERYTHING);
  window.localStorage.clear();
  useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
});

async function menuOf(name: string) {
  fireEvent.keyDown(screen.getByRole("button", { name: `More actions for ${name}` }), { key: "Enter" });
  return within(await screen.findByRole("menu")).getAllByRole("menuitem");
}

describe("Sales -> Customers", () => {
  it("is first in the Sales sidebar", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    const customers = screen.getByRole("link", { name: "Companies" });
    const enquiries = screen.getByRole("link", { name: "Enquiries" });
    expect(customers.compareDocumentPosition(enquiries) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("shows one row per company: name, territory, contact, phone and email", async () => {
    renderRoute({ path: BASE, children: screens });

    const table = await screen.findByRole("table");
    expect(within(table).getAllByRole("columnheader").map((th) => th.textContent)).toEqual([
      "Name",
      "Territory",
      "Contact",
      "Phone",
      "Email",
      "Actions",
    ]);
    expect(screen.getByText("2 companies")).toBeInTheDocument();
    const acme = within(table).getByRole("rowheader", { name: "Acme Foods" }).closest("tr")!;
    expect(within(acme).getByText("Delhi Motors")).toBeInTheDocument();
    expect(within(acme).getByText("Ravi")).toBeInTheDocument();
    expect(within(acme).getByText("9000000001")).toBeInTheDocument();
    expect(within(acme).getByText("ravi@acme.example")).toBeInTheDocument();
  });

  it("has no filter, and is searched from the topbar", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    expect(screen.queryByLabelText("Show")).not.toBeInTheDocument();
    fireEvent.change(screen.getByPlaceholderText("Search companies"), { target: { value: "0002" } });
    expect(
      within(screen.getByRole("table")).getAllByRole("rowheader").map((row) => row.textContent),
    ).toEqual(["Blue Hotels"]);
  });

  it("opens a company beside the list with six tabs, Details first", async () => {
    renderRoute({ path: `${BASE}/c1`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "Acme Foods" });
    expect(within(panel).getAllByRole("tab").map((tab) => tab.textContent)).toEqual([
      "Details",
      "Address",
      "Contacts",
      "Enquiries",
      "Quotations",
      "Sales Orders",
    ]);
    const details = within(panel).getByRole("tabpanel");
    expect(within(details).getByText("ravi@acme.example")).toBeInTheDocument();
    expect(within(details).getByText("Enquiries").nextSibling).toHaveTextContent("2");
    expect(within(details).getByText("Sales orders").nextSibling).toHaveTextContent("1");
  });

  it("shows the billing and shipping addresses on Address", async () => {
    renderRoute({ path: `${BASE}/c1`, children: screens });
    const panel = await screen.findByRole("complementary", { name: "Acme Foods" });

    fireEvent.click(within(panel).getByRole("tab", { name: "Address" }));
    const tab = within(panel).getByRole("tabpanel");
    expect(within(tab).getByText("Billing address")).toBeInTheDocument();
    expect(within(tab).getByText(/12 Mill Road/)).toBeInTheDocument();
    expect(within(tab).getByText("Shipping address")).toBeInTheDocument();
  });

  it("lists the company's contacts on Contacts", async () => {
    renderRoute({ path: `${BASE}/c1`, children: screens });
    const panel = await screen.findByRole("complementary", { name: "Acme Foods" });

    fireEvent.click(within(panel).getByRole("tab", { name: "Contacts" }));
    const tab = within(panel).getByRole("tabpanel");
    expect(within(tab).getByRole("link", { name: "Ravi" })).toBeInTheDocument();
  });

  it("lists only this company's enquiries, quotations and sales orders", async () => {
    renderRoute({ path: `${BASE}/c1`, children: screens });
    const panel = await screen.findByRole("complementary", { name: "Acme Foods" });
    const linksOn = async (name: string) => {
      fireEvent.click(within(panel).getByRole("tab", { name }));
      const tab = within(panel).getByRole("tabpanel");
      await within(tab).findByRole("table");
      return within(tab)
        .getAllByRole("link")
        .map((link) => link.textContent);
    };

    expect(await linksOn("Enquiries")).toEqual(["ENQ/DLM/26-27/0001", "ENQ/DLM/26-27/0002"]);
    expect(await linksOn("Quotations")).toEqual(["QT/DLM/26-27/0001", "QT/DLM/26-27/0002"]);
    expect(await linksOn("Sales Orders")).toEqual(["OC/DLM/26-27/0001"]);
  });

  it("says so, and loads nothing, when the person may not see enquiries or orders", async () => {
    signedInWith(["dms.customer.view"]);
    renderRoute({ path: `${BASE}/c1`, children: screens });
    const panel = await screen.findByRole("complementary", { name: "Acme Foods" });

    fireEvent.click(within(panel).getByRole("tab", { name: "Enquiries" }));
    expect(within(panel).getByText("You cannot see enquiries.")).toBeInTheDocument();
    fireEvent.click(within(panel).getByRole("tab", { name: "Sales Orders" }));
    expect(within(panel).getByText("You cannot see sales orders.")).toBeInTheDocument();
    expect(fetchEnquiries).not.toHaveBeenCalled();
    expect(fetchSalesOrders).not.toHaveBeenCalled();
  });

  it("has Edit and no Delete on a row", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    expect((await menuOf("Acme Foods")).map((item) => item.textContent)).toEqual(["Edit"]);
  });

  it("greys New Customer and Edit for somebody who may only look", async () => {
    signedInWith(["dms.customer.view"]);
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    expect(screen.getByRole("button", { name: "New Company" })).toHaveAttribute("aria-disabled", "true");
    const [edit] = await menuOf("Acme Foods");
    expect(edit).toHaveAttribute("data-disabled");
  });
});

describe("New Customer and Edit, in a dialog", () => {
  it("adds a customer and opens it beside the list", async () => {
    const { router } = renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.click(screen.getByRole("button", { name: "New Company" }));
    const dialog = await screen.findByRole("dialog", { name: "New Company" });
    // A company with contacts (2026-11-30): name, email, two address blocks, contacts.
    expect(within(dialog).getByRole("group", { name: "Billing address" })).toBeInTheDocument();
    expect(within(dialog).getByRole("group", { name: "Shipping address" })).toBeInTheDocument();
    expect(within(dialog).getAllByLabelText("Zip Code")).toHaveLength(2);
    fireEvent.change(within(dialog).getByLabelText(/^Name/), { target: { value: "New One" } });
    fireEvent.change(within(dialog).getAllByLabelText("Street 1")[0]!, { target: { value: "MG Road" } });
    // "Same as billing" copies the block.
    fireEvent.click(within(dialog).getByRole("button", { name: "Same as billing" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Add Company" }));

    await waitFor(() => expect(createCustomer).toHaveBeenCalled());
    expect(vi.mocked(createCustomer).mock.calls[0]![1]).toEqual({
      name: "New One",
      email: "",
      gstin: "",
      billing_address: { street1: "MG Road", street2: "", city: "", state: "", zip_code: "", country: "" },
      shipping_address: { street1: "MG Road", street2: "", city: "", state: "", zip_code: "", country: "" },
    });
    await waitFor(() => expect(router.state.location.pathname).toBe(`${BASE}/c9`));
    expect(screen.queryByRole("dialog", { name: "New Company" })).not.toBeInTheDocument();
  });

  it("asks for a name before sending anything", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.click(screen.getByRole("button", { name: "New Company" }));
    const dialog = await screen.findByRole("dialog", { name: "New Company" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Add Company" }));

    expect(await within(dialog).findByText("A company needs a name.")).toBeInTheDocument();
    expect(createCustomer).not.toHaveBeenCalled();
  });

  it("shows a taken name on the Name field", async () => {
    vi.mocked(createCustomer).mockRejectedValueOnce(
      new ApiError({
        type: "about:blank",
        title: "Conflict",
        status: 409,
        detail: "A customer named “Acme Foods” already exists here.",
        code: "customer_name_taken",
        trace_id: "",
      }),
    );
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.click(screen.getByRole("button", { name: "New Company" }));
    const dialog = await screen.findByRole("dialog", { name: "New Company" });
    fireEvent.change(within(dialog).getByLabelText(/^Name/), { target: { value: "Acme Foods" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Add Company" }));

    const name = within(dialog).getByLabelText(/^Name/);
    await waitFor(() => expect(name).toHaveAttribute("aria-invalid", "true"));
    expect(within(dialog).getByText(/already exists here/)).toBeInTheDocument();
  });

  it("edits a customer in the dialog, filled in", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.click((await menuOf("Acme Foods")).find((item) => item.textContent === "Edit")!);
    const dialog = await screen.findByRole("dialog", { name: "Edit Company" });
    expect(within(dialog).getByLabelText(/^Name/)).toHaveValue("Acme Foods");
    expect(within(dialog).getByLabelText("Email")).toHaveValue("ravi@acme.example");
    fireEvent.change(within(dialog).getByLabelText("Email"), { target: { value: "accounts@acme.example" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));

    await waitFor(() => expect(updateCustomer).toHaveBeenCalled());
    const [, id, body] = vi.mocked(updateCustomer).mock.calls[0]!;
    expect(id).toBe("c1");
    expect(body).toMatchObject({ name: "Acme Foods", email: "accounts@acme.example" });
    // Contacts are their own records (Sales -> Contacts), not sent from here.
    expect(body).not.toHaveProperty("contacts");
    await waitFor(() =>
      expect(screen.queryByRole("dialog", { name: "Edit Company" })).not.toBeInTheDocument(),
    );
  });

  it("closes on Cancel without saving", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.click(screen.getByRole("button", { name: "New Company" }));
    const dialog = await screen.findByRole("dialog", { name: "New Company" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));

    await waitFor(() =>
      expect(screen.queryByRole("dialog", { name: "New Company" })).not.toBeInTheDocument(),
    );
    expect(createCustomer).not.toHaveBeenCalled();
  });
});
