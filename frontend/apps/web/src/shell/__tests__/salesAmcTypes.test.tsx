/**
 * THE AMC TYPE OF AN AMC QUOTE AND SALES ORDER (the owner, 2026-12-19): the
 * organisation's own types (Masters -> AMC Types) that fit the territory the
 * record is filed at, not two fixed choices. The server decides which fit
 * (`test_amc_types_on_records.py`); here: which territory is asked about, what
 * is offered, what is sent, and what a saved record keeps.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as enquiriesApi from "../../products/dms/sales/api/enquiries";
import {
  fetchAmcTypesAt,
  fetchQuotations,
  saveQuotation,
} from "../../products/dms/sales/api/enquiries";
import type * as salesOrdersApi from "../../products/dms/sales/api/salesOrders";
import {
  createSalesOrder,
  fetchSalesOrder,
  updateSalesOrder,
} from "../../products/dms/sales/api/salesOrders";
import DmsRoutes from "../../products/dms/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { contactPerson, CUSTOMER_EXTRAS, me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

const ADDRESS = {
  attention: "", street1: "Peenya", street2: "", city: "", state: "", zip_code: "", country: "", phone: "",
};
const customer = (id: string, name: string, territory_id: string) => ({
  id,
  name,
  territory_id,
  email: "",
  ...CUSTOMER_EXTRAS,
  billing_address: ADDRESS,
  shipping_address: ADDRESS,
  contacts: [contactPerson(`ct-${id}`, "Anil", "", "9000000009")],
  created_at: "",
});

/** What each territory offers, as the server would answer. */
const TYPES: Record<string, { id: string; name: string }[]> = {
  north: [
    { id: "gold-n", name: "Gold North" },
    { id: "sliver", name: "Sliver" },
  ],
  south: [{ id: "sliver", name: "Sliver" }],
  empty: [],
};

vi.mock("../../products/dms/sales/api/enquiries", async (importOriginal) => ({
  ...(await importOriginal<typeof enquiriesApi>()),
  fetchEnquiries: vi.fn(() => Promise.resolve([])),
  fetchQuotations: vi.fn(() => Promise.resolve([])),
  fetchBanks: vi.fn(() =>
    Promise.resolve([
      { id: "b1", bank_name: "SBI", account_no: "1", ifsc_code: "SBIN0", is_default: true },
    ]),
  ),
  fetchAmcTypesAt: vi.fn((_org: string, territory: string) => Promise.resolve(TYPES[territory])),
  fetchProductPresets: vi.fn(() => Promise.resolve([])),
  fetchDealerProfile: vi.fn(() =>
    Promise.resolve({ company_name: "Xpredict", address: "Peenya", phone: "", email: "", state: "", gstin: "", pan: "" }),
  ),
  fetchCustomers: vi.fn(() =>
    Promise.resolve([
      customer("c1", "Acme North", "north"),
      customer("c2", "Blue South", "south"),
      customer("c3", "Cold Empty", "empty"),
    ]),
  ),
  saveQuotation: vi.fn(() => Promise.resolve({ id: "q9" })),
}));

const DRAFT = {
  id: "o1",
  order_no: "OC/HO/26-27/0001",
  type: "AMC",
  status: "DRAFT",
  quotation_id: null,
  enquiry_id: null,
  territory_id: "north",
  from_details: { company_name: "Xpredict", address: "Peenya" },
  from_company_name: "Xpredict",
  from_address: "Peenya",
  billing_address: "Peenya",
  customer_name: "Acme North",
  amc_type: "Old Gold",
  amc_type_id: "old-gold",
  service_interval: "",
  amc_start: null,
  amc_end: null,
  items: [
    { id: "l1", product_id: null, item_name: "", description: "Service", hsn: "", unit: "", base_price: 1, margin: 0, gst_rate: 18, quantity: 1 },
  ],
};

vi.mock("../../products/dms/sales/api/salesOrders", async (importOriginal) => ({
  ...(await importOriginal<typeof salesOrdersApi>()),
  fetchSalesOrders: vi.fn(() => Promise.resolve([])),
  fetchSalesOrder: vi.fn(() => Promise.resolve(DRAFT)),
  createSalesOrder: vi.fn(() => Promise.resolve({ ...DRAFT, id: "o9" })),
  updateSalesOrder: vi.fn(() => Promise.resolve(DRAFT)),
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
const SALES = "/acme-motors/dms/sales";

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(fetchMe).mockResolvedValue(me({ memberships: [ownerMembership()] }));
  window.localStorage.clear();
  useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
});

const typeBox = () => screen.getByLabelText(/^AMC type/i);
const offered = () =>
  within(typeBox())
    .getAllByRole("option")
    .map((option) => option.textContent);
const pickCustomer = (name: string) =>
  fireEvent.change(screen.getByRole("combobox", { name: /^Customer/ }), { target: { value: name } });

async function newAmcQuote() {
  renderRoute({ path: `${SALES}/quotations/new`, children: screens });
  await screen.findByRole("region", { name: "Quote details" });
  await screen.findByRole("option", { name: /SBI/ });
  fireEvent.change(screen.getByLabelText("Quote Type"), { target: { value: "AMC" } });
}

async function newAmcOrder() {
  renderRoute({ path: `${SALES}/orders/new`, children: screens });
  await screen.findByRole("heading", { level: 1, name: "New Sales Order" });
  await screen.findByDisplayValue("Xpredict");
  fireEvent.change(screen.getByLabelText(/type/i, { selector: "#so-type" }), {
    target: { value: "AMC" },
  });
}

describe("an AMC quote", () => {
  it("offers the types of its customer's territory, once there is a customer", async () => {
    await newAmcQuote();
    expect(typeBox()).toBeDisabled();
    expect(offered()).toEqual(["Pick the customer first"]);
    expect(fetchAmcTypesAt).not.toHaveBeenCalled();

    pickCustomer("Acme North");
    await waitFor(() => expect(offered()).toEqual(["Choose…", "Gold North", "Sliver"]));
    expect(fetchAmcTypesAt).toHaveBeenCalledWith("acme-motors", "north");
    expect(screen.queryByRole("option", { name: /Comprehensive/ })).not.toBeInTheDocument();
  });

  it("lets go of a type the next customer's territory does not offer, and keeps one it does", async () => {
    await newAmcQuote();
    pickCustomer("Acme North");
    await screen.findByRole("option", { name: "Gold North" });
    fireEvent.change(typeBox(), { target: { value: "gold-n" } });
    pickCustomer("Blue South");
    await waitFor(() => expect(offered()).toEqual(["Choose…", "Sliver"]));
    expect(typeBox()).toHaveValue("");
    // Really let go, not only missing from the list: the form asks for one again.
    fireEvent.change(screen.getByLabelText("Description on line 1"), { target: { value: "AMC" } });
    fireEvent.click(screen.getByRole("button", { name: "Save as Draft" }));
    expect((await screen.findAllByText(/Choose the AMC type/)).length).toBeGreaterThan(0);
    expect(saveQuotation).not.toHaveBeenCalled();

    fireEvent.change(typeBox(), { target: { value: "sliver" } });
    pickCustomer("Acme North");
    await screen.findByRole("option", { name: "Gold North" });
    expect(typeBox()).toHaveValue("sliver");
  });

  it("will not save without one, then sends the one picked", async () => {
    await newAmcQuote();
    pickCustomer("Acme North");
    await screen.findByRole("option", { name: "Gold North" });
    fireEvent.change(screen.getByLabelText("Description on line 1"), { target: { value: "AMC" } });
    fireEvent.click(screen.getByRole("button", { name: "Save as Draft" }));
    expect((await screen.findAllByText(/Choose the AMC type/)).length).toBeGreaterThan(0);
    expect(saveQuotation).not.toHaveBeenCalled();

    fireEvent.change(typeBox(), { target: { value: "gold-n" } });
    fireEvent.click(screen.getByRole("button", { name: "Save as Draft" }));
    await waitFor(() => expect(saveQuotation).toHaveBeenCalled());
    const body = vi.mocked(saveQuotation).mock.calls[0]![2];
    expect(body).toMatchObject({ type: "AMC", amc_type_id: "gold-n" });
    expect(body).not.toHaveProperty("amc_type");
  });

  it("says where types come from when the territory has none", async () => {
    await newAmcQuote();
    pickCustomer("Cold Empty");
    expect(await screen.findByText(/DMS settings → Masters → AMC Types/)).toBeInTheDocument();
  });

  it.each([
    ["a type no longer offered", "old-gold", "old-gold", ["Choose…", "Old Gold", "Gold North", "Sliver"]],
    ["wording from before the types", null, "", ["Old Gold", "Gold North", "Sliver"]],
  ])("keeps %s while it is edited", async (_what, typeId, value, options) => {
    vi.mocked(fetchQuotations).mockResolvedValue([
      {
        ...DRAFT,
        id: "q1",
        title: "AMC 2027",
        quote_no: "QT/1",
        customer_id: "c1",
        customer_name: "Acme North",
        amc_type_id: typeId,
        service_interval: "3 Months",
        to_details: { company_name: "Acme North", address: "Peenya" },
        selected_bank_id: "b1",
        terms: "",
        date: "2026-12-19",
        payouts: [],
      } as never,
    ]);
    renderRoute({ path: `${SALES}/quotations/q1/edit`, children: screens });
    await screen.findByDisplayValue("AMC 2027");
    await waitFor(() => expect(offered()).toEqual(options));
    expect(typeBox()).toHaveValue(value);

    fireEvent.click(screen.getByRole("button", { name: "Save as Draft" }));
    await waitFor(() => expect(saveQuotation).toHaveBeenCalled());
    expect(vi.mocked(saveQuotation).mock.calls[0]![2]).toMatchObject({ amc_type_id: typeId });
  });
});

describe("an AMC sales order", () => {
  it("offers its customer's territory's types, needs one, and sends it", async () => {
    await newAmcOrder();
    expect(typeBox()).toBeDisabled();
    pickCustomer("Acme North");
    await waitFor(() => expect(offered()).toEqual(["Choose…", "Gold North", "Sliver"]));

    fireEvent.change(screen.getByLabelText("Description on line 1"), { target: { value: "AMC" } });
    fireEvent.click(screen.getByRole("button", { name: "Save draft" }));
    expect(await screen.findByText("Choose the AMC type.")).toBeInTheDocument();
    expect(createSalesOrder).not.toHaveBeenCalled();

    fireEvent.change(typeBox(), { target: { value: "sliver" } });
    fireEvent.click(screen.getByRole("button", { name: "Save draft" }));
    await waitFor(() => expect(createSalesOrder).toHaveBeenCalled());
    expect(vi.mocked(createSalesOrder).mock.calls[0]![1]).toMatchObject({ amc_type_id: "sliver" });
  });

  it("keeps the type it has when a draft is edited", async () => {
    renderRoute({ path: `${SALES}/orders/o1/edit`, children: screens });
    await screen.findByRole("heading", { level: 1 });
    await waitFor(() => expect(fetchSalesOrder).toHaveBeenCalled());
    await waitFor(() =>
      expect(offered()).toEqual(["Choose…", "Old Gold", "Gold North", "Sliver"]),
    );
    expect(typeBox()).toHaveValue("old-gold");
    fireEvent.click(screen.getByRole("button", { name: /^Save/ }));
    await waitFor(() => expect(updateSalesOrder).toHaveBeenCalled());
    expect(vi.mocked(updateSalesOrder).mock.calls[0]![2]).toMatchObject({ amc_type_id: "old-gold" });
  });
});
