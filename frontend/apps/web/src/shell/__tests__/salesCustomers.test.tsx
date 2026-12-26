/**
 * Sales -> Companies (the owner, 2026-11-26; reshaped 2026-11-30): first in the
 * Sales sidebar, the list format with NO filter, ONE ROW PER COMPANY with its
 * Territory (two companies may share a name in two territories), a panel at its
 * own address with six tabs -- Details, Address, Contacts, Enquiries,
 * Quotations, Sales Orders -- and New / Edit in a white dialog. No delete.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { quotesOf } from "./salesQuotes";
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
import { fetchEnquiries, fetchQuotations } from "../../products/dms/sales/api/enquiries";
import { fetchSalesOrders } from "../../products/dms/sales/api/salesOrders";
import { ApiError } from "@xpredict/api-client";
import AccountsRoutes from "../../products/accounts/routes";
import DmsRoutes from "../../products/dms/routes";
import SmsRoutes from "../../products/sms/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import {
  appAccess,
  contactPerson,
  CUSTOMER_EXTRAS,
  me,
  ownerMembership,
  ownerWithApps,
  smsAccessWith,
  smsOwnerMembership,
} from "./factories";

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
    ...CUSTOMER_EXTRAS,
    billing_address: { attention: "", street1: "12 Mill Road", street2: "", city: "", state: "", zip_code: "560001", country: "", phone: "" },
    shipping_address: { attention: "", street1: "", street2: "", city: "", state: "", zip_code: "", country: "", phone: "" },
    contacts: [contactPerson("ct-Ravi", "Ravi", "", "9000000001")],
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
    contacts: [contactPerson("ct-blue", "", "", "9000000002")],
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
    customer_id: "c1",
    status: "CONFIRMED",
    order_date: "2026-11-24",
    amount: 118000,
  },
  {
    id: "o3",
    order_no: "OC/DLM/26-27/0003",
    enquiry_id: "e3",
    customer_id: "c2",
    status: "DRAFT",
    order_date: "2026-11-25",
    amount: 1,
  },
] as unknown as SalesOrder[];

vi.mock("../../products/dms/sales/api/enquiries", async (importOriginal) => ({
  ...(await importOriginal<typeof enquiriesApi>()),
  fetchEnquiries: vi.fn(() => Promise.resolve(ENQUIRIES)),
  // Every quote of those enquiries, as `quotations/` sends them (2026-12-09).
  fetchQuotations: vi.fn(() => Promise.resolve(quotesOf(ENQUIRIES))),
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
const BASE = "/acme-motors/dms/sales/customers";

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

    const customers = screen.getByRole("link", { name: "Customers" });
    const enquiries = screen.getByRole("link", { name: "Enquiries" });
    expect(customers.compareDocumentPosition(enquiries) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("shows one row per customer: name, territory, contact, phone and email", async () => {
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
    expect(screen.getByText("2 customers")).toBeInTheDocument();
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
    fireEvent.change(screen.getByPlaceholderText("Search customers"), { target: { value: "0002" } });
    expect(
      within(screen.getByRole("table")).getAllByRole("rowheader").map((row) => row.textContent),
    ).toEqual(["Blue Hotels"]);
  });

  it("opens a customer beside the list with six tabs, Details first", async () => {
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

  it.each([
    ["enquiries", "dms.order.view", "Enquiries", "Sales orders"],
    ["orders", "dms.enquiry.view", "Sales orders", "Enquiries"],
  ])("leaves out how many %s for somebody who cannot see them: a 0 would say none", async (_what, may, hidden, shown) => {
    signedInWith(["dms.customer.view", may]);
    renderRoute({ path: `${BASE}/c1`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "Acme Foods" });
    const details = within(within(panel).getByRole("tabpanel"));
    expect(details.getByText(shown)).toBeInTheDocument();
    expect(details.queryByText(hidden)).not.toBeInTheDocument();
  });

  it.each([
    ["sms", "/acme-motors/sms/customers/c1", ["Details", "Address", "Contacts"]],
    ["accounts", "/acme-motors/accounts/sales/customers/c1", ["Details", "Address", "Contacts", "Sales Orders"]],
  ] as const)("in %s shows only what that app keeps (2026-12-24)", async (app, path, tabs) => {
    const owner = app === "sms" ? smsOwnerMembership() : ownerWithApps(app);
    vi.mocked(fetchMe).mockResolvedValue(me({ memberships: [owner] }));
    window.history.pushState({}, "", path);
    const Screens = app === "sms" ? SmsRoutes : AccountsRoutes;
    renderRoute({ path, children: [{ path: `${app}/*`, element: <Screens /> }] });

    const panel = await screen.findByRole("complementary", { name: "Acme Foods" });
    expect(within(panel).getAllByRole("tab").map((tab) => tab.textContent)).toEqual(tabs);
    expect(within(panel).queryByText("Enquiries")).not.toBeInTheDocument();
    if (app === "accounts") {
      fireEvent.click(within(panel).getByRole("tab", { name: "Sales Orders" }));
      expect(await within(panel).findByRole("link", { name: "OC/DLM/26-27/0001" })).toHaveAttribute(
        "href",
        "/acme-motors/accounts/sales/orders/o1",
      );
    }
    expect(fetchEnquiries).not.toHaveBeenCalled();
    window.history.pushState({}, "", "/");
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

  it("lists the customer's contact persons on Contacts, the primary marked", async () => {
    renderRoute({ path: `${BASE}/c1`, children: screens });
    const panel = await screen.findByRole("complementary", { name: "Acme Foods" });

    fireEvent.click(within(panel).getByRole("tab", { name: "Contacts" }));
    const tab = within(panel).getByRole("tabpanel");
    expect(within(tab).getByText("Ravi (primary)")).toBeInTheDocument();
  });

  it("lists only this customer's enquiries, quotations and sales orders", async () => {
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

  /*
   * SMS AND ACCOUNTS SHOW THE SAME PANEL, to people who may hold no DMS: DMS
   * refuses them (2026-12-24), so the panel must not ask it, and must say so.
   */
  describe("open in another app, for somebody without DMS", () => {
    function holdingOnly(key: "sms" | "accounts") {
      const owner = ownerMembership();
      vi.mocked(fetchMe).mockResolvedValue(
        me({
          memberships: [
            {
              ...owner,
              role: "member",
              apps: [key === "sms" ? smsAccessWith("sms.customer.view") : appAccess(key)],
            },
          ],
        }),
      );
    }
    afterEach(() => window.history.replaceState({}, "", "/"));

    it("asks DMS for nothing in SMS", async () => {
      holdingOnly("sms");
      window.history.replaceState({}, "", "/acme-motors/sms/customers/c1");
      renderRoute({
        path: "/acme-motors/sms/customers/c1",
        children: [{ path: "sms/*", element: <SmsRoutes /> }],
      });
      const panel = await screen.findByRole("complementary", { name: "Acme Foods" });

      expect(within(panel).getAllByRole("tab").map((tab) => tab.textContent)).toEqual([
        "Details",
        "Address",
        "Contacts",
      ]);
      expect(fetchEnquiries).not.toHaveBeenCalled();
      expect(fetchQuotations).not.toHaveBeenCalled();
      expect(fetchSalesOrders).not.toHaveBeenCalled();
    });

    it("still lists the sales orders in Accounts, which has its own list of them", async () => {
      holdingOnly("accounts");
      window.history.replaceState({}, "", "/acme-motors/accounts/sales/customers/c1");
      renderRoute({
        path: "/acme-motors/accounts/sales/customers/c1",
        children: [{ path: "accounts/*", element: <AccountsRoutes /> }],
      });
      const panel = await screen.findByRole("complementary", { name: "Acme Foods" });

      fireEvent.click(within(panel).getByRole("tab", { name: "Sales Orders" }));
      expect(await within(panel).findByRole("link", { name: "OC/DLM/26-27/0001" })).toBeVisible();
      expect(within(panel).queryByRole("tab", { name: "Enquiries" })).not.toBeInTheDocument();
      expect(fetchEnquiries).not.toHaveBeenCalled();
    });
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

    expect(screen.getByRole("button", { name: "New Customer" })).toHaveAttribute("aria-disabled", "true");
    const [edit] = await menuOf("Acme Foods");
    expect(edit).toHaveAttribute("data-disabled");
  });
});

describe("New Customer and Edit, on their own page", () => {
  /** New Customer from the list: its own page (the owner, 2026-12-01). */
  async function openNew() {
    const rendered = renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");
    fireEvent.click(screen.getByRole("button", { name: "New Customer" }));
    await screen.findByRole("heading", { level: 1, name: "New Customer" });
    return rendered;
  }

  it("adds a customer and opens it beside the list", async () => {
    const { router } = await openNew();
    expect(router.state.location.pathname).toBe(`${BASE}/new`);
    // ZOHO INVENTORY'S LAYOUT: the main details always shown, three tabs below.
    expect(screen.getAllByRole("tab").map((tab) => tab.textContent)).toEqual([
      "Other Details",
      "Address",
      "Contact Persons (0)",
    ]);
    // The primary contact and the company name; the display name follows them.
    fireEvent.change(screen.getByLabelText("Primary Contact"), { target: { value: "Ravi" } });
    expect(screen.getByLabelText(/^Display Name/)).toHaveValue("Ravi");
    fireEvent.change(screen.getByLabelText("Company Name"), {
      target: { value: "New One Pvt Ltd" },
    });
    expect(screen.getByLabelText(/^Display Name/)).toHaveValue("New One Pvt Ltd");

    fireEvent.change(screen.getByLabelText("Payment Terms"), { target: { value: "NET_30" } });

    fireEvent.click(screen.getByRole("tab", { name: "Address" }));
    expect(screen.getByRole("group", { name: /Billing Address/ })).toBeInTheDocument();
    expect(screen.getAllByLabelText("Pin Code")).toHaveLength(2);
    fireEvent.change(screen.getAllByLabelText("Street 1")[0]!, { target: { value: "MG Road" } });
    fireEvent.click(screen.getByRole("button", { name: "Copy billing address" }));

    fireEvent.click(screen.getByRole("tab", { name: "Contact Persons (1)" }));
    fireEvent.click(screen.getByRole("button", { name: "+ Add contact person" }));
    fireEvent.change(screen.getByLabelText("First name of person 2"), {
      target: { value: "Meena" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(createCustomer).toHaveBeenCalled());
    const ADDRESS = {
      attention: "",
      street1: "MG Road",
      street2: "",
      city: "",
      state: "",
      zip_code: "",
      country: "",
      phone: "",
    };
    expect(vi.mocked(createCustomer).mock.calls[0]![1]).toMatchObject({
      customer_type: "BUSINESS",
      name: "New One Pvt Ltd",
      company_name: "New One Pvt Ltd",
      payment_terms: "NET_30",
      billing_address: ADDRESS,
      shipping_address: ADDRESS,
      contact_persons: [
        expect.objectContaining({ first_name: "Ravi", is_primary: true }),
        expect.objectContaining({ first_name: "Meena", is_primary: false }),
      ],
    });
    await waitFor(() => expect(router.state.location.pathname).toBe(`${BASE}/c9`));
  });

  it("offers the names it could take, and one typed stops following", async () => {
    await openNew();
    fireEvent.change(screen.getByLabelText("Primary Contact"), { target: { value: "Ravi" } });
    fireEvent.change(screen.getByLabelText("Company Name"), { target: { value: "Acme Industries" } });
    const offered = screen.getByLabelText("Display name suggestions");
    expect(within(offered).getAllByRole("button").map((b) => b.textContent)).toEqual([
      "Acme Industries",
      "Ravi",
    ]);

    fireEvent.click(within(offered).getByRole("button", { name: "Ravi" }));
    fireEvent.change(screen.getByLabelText("Company Name"), {
      target: { value: "Acme Industries Pvt Ltd" },
    });
    expect(screen.getByLabelText(/^Display Name/)).toHaveValue("Ravi");
  });

  it("asks a registered customer for its GSTIN before sending", async () => {
    await openNew();
    fireEvent.change(screen.getByLabelText(/^Display Name/), { target: { value: "Acme" } });
    fireEvent.change(screen.getByLabelText("GST Treatment"), {
      target: { value: "REGISTERED_REGULAR" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    expect(
      await screen.findAllByText("A registered or SEZ customer needs its GSTIN."),
    ).not.toHaveLength(0);
    expect(createCustomer).not.toHaveBeenCalled();
  });

  it("asks for a display name before sending anything", async () => {
    await openNew();
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findAllByText("A customer needs a display name.")).not.toHaveLength(0);
    expect(createCustomer).not.toHaveBeenCalled();
  });

  it("shows a taken name on the Display Name field", async () => {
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
    await openNew();
    fireEvent.change(screen.getByLabelText(/^Display Name/), { target: { value: "Acme Foods" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    const name = screen.getByLabelText(/^Display Name/);
    await waitFor(() => expect(name).toHaveAttribute("aria-invalid", "true"));
    expect(screen.getAllByText(/already exists here/)).not.toHaveLength(0);
  });

  it("edits a customer on its page, filled in, and goes back", async () => {
    const { router } = renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.click((await menuOf("Acme Foods")).find((item) => item.textContent === "Edit")!);
    await screen.findByRole("heading", { level: 1, name: "Edit Acme Foods" });
    expect(router.state.location.pathname).toBe(`${BASE}/c1/edit`);
    expect(screen.getByLabelText(/^Display Name/)).toHaveValue("Acme Foods");
    expect(screen.getByLabelText("Email Address")).toHaveValue("ravi@acme.example");
    fireEvent.change(screen.getByLabelText("Email Address"), {
      target: { value: "accounts@acme.example" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(updateCustomer).toHaveBeenCalled());
    const [, id, body] = vi.mocked(updateCustomer).mock.calls[0]!;
    expect(id).toBe("c1");
    expect(body).toMatchObject({ name: "Acme Foods", email: "accounts@acme.example" });
    // Its contact persons go back as the whole list, the primary kept (2026-12-01).
    expect(body.contact_persons).toEqual([
      expect.objectContaining({ id: "ct-Ravi", first_name: "Ravi", is_primary: true }),
    ]);
    await waitFor(() => expect(router.state.location.pathname).toBe(BASE));
  });

  it("goes back on Cancel without saving", async () => {
    const { router } = await openNew();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

    await waitFor(() => expect(router.state.location.pathname).toBe(BASE));
    expect(createCustomer).not.toHaveBeenCalled();
  });
});
