/**
 * Sales -> Customers (the owner, 2026-11-26): first in the Sales sidebar, the
 * list format with NO filter, a table of Name / Contact person / Phone / Email
 * only, a panel with Details at its own address, and New Customer / Edit in a
 * white dialog. No delete.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as customersApi from "../../products/dms/sales/api/customers";
import {
  createCustomer,
  updateCustomer,
  type CustomerRecord,
} from "../../products/dms/sales/api/customers";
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
    contact_person: "Ravi",
    phone: "9000000001",
    email: "ravi@acme.example",
    address: "12 Mill Road",
    pincode: "560001",
    created_at: "2026-11-20T10:00:00Z",
    updated_at: "2026-11-20T10:00:00Z",
    enquiry_count: 2,
    order_count: 1,
    ...overrides,
  };
}

const CUSTOMERS: CustomerRecord[] = [
  customer({}),
  customer({ id: "c2", name: "Blue Hotels", contact_person: "", email: "", phone: "9000000002" }),
];

vi.mock("../../products/dms/sales/api/customers", async (importOriginal) => ({
  ...(await importOriginal<typeof customersApi>()),
  fetchCustomerDirectory: vi.fn(() => Promise.resolve(CUSTOMERS)),
  createCustomer: vi.fn(() => Promise.resolve({ ...CUSTOMERS[1]!, id: "c9", name: "New One" })),
  updateCustomer: vi.fn(() => Promise.resolve(CUSTOMERS[0])),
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

const EVERYTHING = ["dms.customer.view", "dms.customer.create", "dms.customer.update"];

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

  it("shows just name, contact person, phone and email", async () => {
    renderRoute({ path: BASE, children: screens });

    const table = await screen.findByRole("table");
    expect(within(table).getAllByRole("columnheader").map((th) => th.textContent)).toEqual([
      "Name",
      "Contact person",
      "Phone",
      "Email",
      "Actions",
    ]);
    expect(screen.getByText("2 customers")).toBeInTheDocument();
    const acme = within(table).getByRole("rowheader", { name: "Acme Foods" }).closest("tr")!;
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

  it("opens a customer beside the list with Details only", async () => {
    renderRoute({ path: `${BASE}/c1`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "Acme Foods" });
    expect(within(panel).getAllByRole("tab").map((tab) => tab.textContent)).toEqual(["Details"]);
    expect(within(panel).getByText("ravi@acme.example")).toBeInTheDocument();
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

describe("New Customer and Edit, in a dialog", () => {
  it("adds a customer and opens it beside the list", async () => {
    const { router } = renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.click(screen.getByRole("button", { name: "New Customer" }));
    const dialog = await screen.findByRole("dialog", { name: "New Customer" });
    // The customer's six fields (address and pincode back, 2026-11-27).
    expect(within(dialog).getAllByRole("textbox").map((box) => box.id)).toEqual([
      "customer-name",
      "customer-contact_person",
      "customer-phone",
      "customer-email",
      "customer-address",
      "customer-pincode",
    ]);
    fireEvent.change(within(dialog).getByLabelText(/^Name/), { target: { value: "New One" } });
    fireEvent.change(within(dialog).getByLabelText("Phone"), { target: { value: "9000000009" } });
    fireEvent.change(within(dialog).getByLabelText("Address"), { target: { value: "MG Road" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Add Customer" }));

    await waitFor(() => expect(createCustomer).toHaveBeenCalled());
    expect(vi.mocked(createCustomer).mock.calls[0]![1]).toEqual({
      name: "New One",
      contact_person: "",
      phone: "9000000009",
      email: "",
      address: "MG Road",
      pincode: "",
    });
    await waitFor(() => expect(router.state.location.pathname).toBe(`${BASE}/c9`));
    expect(screen.queryByRole("dialog", { name: "New Customer" })).not.toBeInTheDocument();
  });

  it("asks for a name before sending anything", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.click(screen.getByRole("button", { name: "New Customer" }));
    const dialog = await screen.findByRole("dialog", { name: "New Customer" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Add Customer" }));

    expect(await within(dialog).findByText("A customer needs a name.")).toBeInTheDocument();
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

    fireEvent.click(screen.getByRole("button", { name: "New Customer" }));
    const dialog = await screen.findByRole("dialog", { name: "New Customer" });
    fireEvent.change(within(dialog).getByLabelText(/^Name/), { target: { value: "Acme Foods" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Add Customer" }));

    const name = within(dialog).getByLabelText(/^Name/);
    await waitFor(() => expect(name).toHaveAttribute("aria-invalid", "true"));
    expect(within(dialog).getByText(/already exists here/)).toBeInTheDocument();
  });

  it("edits a customer in the dialog, filled in", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.click((await menuOf("Acme Foods")).find((item) => item.textContent === "Edit")!);
    const dialog = await screen.findByRole("dialog", { name: "Edit Customer" });
    expect(within(dialog).getByLabelText(/^Name/)).toHaveValue("Acme Foods");
    expect(within(dialog).getByLabelText("Email")).toHaveValue("ravi@acme.example");
    fireEvent.change(within(dialog).getByLabelText("Phone"), { target: { value: "9000000099" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));

    await waitFor(() => expect(updateCustomer).toHaveBeenCalled());
    const [, id, body] = vi.mocked(updateCustomer).mock.calls[0]!;
    expect(id).toBe("c1");
    expect(body).toMatchObject({ name: "Acme Foods", phone: "9000000099" });
    await waitFor(() =>
      expect(screen.queryByRole("dialog", { name: "Edit Customer" })).not.toBeInTheDocument(),
    );
  });

  it("closes on Cancel without saving", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.click(screen.getByRole("button", { name: "New Customer" }));
    const dialog = await screen.findByRole("dialog", { name: "New Customer" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));

    await waitFor(() =>
      expect(screen.queryByRole("dialog", { name: "New Customer" })).not.toBeInTheDocument(),
    );
    expect(createCustomer).not.toHaveBeenCalled();
  });
});
