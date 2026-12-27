/**
 * DMS -> Services -> Work Orders (the owner, 2026-12-02): the job itself, made
 * directly or by converting a request. Second under Services, the list format
 * (Open by default), the panel with Details, Services & parts and History, the
 * status moves on the ⋮ (Cancel asks for a reason), New / Edit Work Order on
 * their own page with the quote's line table -- and, on Requests, "Convert to
 * work order", after which the request follows its work order. The panel's
 * Appointments tab (2026-12-04): the visits and "Schedule appointment".
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as workOrdersApi from "../../products/sms/services/work-orders/api/workOrders";
import {
  convertRequest,
  createWorkOrder,
  fetchWorkOrders,
  setWorkOrderStatus,
  type WorkOrder,
} from "../../products/sms/services/work-orders/api/workOrders";
import type * as requestsApi from "../../products/sms/services/requests/api/requests";
import type { ServiceRequest } from "../../products/sms/services/requests/api/requests";
import SmsRoutes from "../../products/sms/routes";
import { useUiStore } from "../../stores/uiStore";
import { createCustomer } from "../../products/dms/sales/api/customers";
import type * as customersApi from "../../products/dms/sales/api/customers";
import type * as appointmentsApi from "../../products/sms/services/appointments/api/appointments";
import {
  fetchAppointments,
  fetchAppointmentServices,
  type Appointment,
} from "../../products/sms/services/appointments/api/appointments";
import { renderRoute } from "./harness";
import {
  me,
  SMS_PERMISSIONS,
  smsAccessWith,
  smsOwnerMembership as ownerMembership,
} from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

const NO_ADDRESS = { street1: "", street2: "", city: "", state: "", zip_code: "", country: "" };
const PRESET = { hsn: "", unit: "nos", gst_rate: 18, sales_description: "" };

function wo(overrides: Partial<WorkOrder>): WorkOrder {
  return {
    id: "w1",
    wo_no: "WO/HO/26-27/0001",
    request: { id: "r1", request_no: "REQ/HO/26-27/0001", in_sight: true },
    summary: "RO not producing water",
    description: "Replace the membrane",
    work_type: "BREAKDOWN",
    priority: "HIGH",
    customer: { id: "c1", name: "Narang Plastics" },
    contact: { id: "p1", name: "Priya" },
    party_name: "Narang Plastics",
    assets: [{ id: "a1", name: "Narang RO – Peenya", serial_number: "RO1K-0042", item_name: "RO Plant" }],
    address: { ...NO_ADDRESS, street1: "Unit 2", city: "Peenya" },
    due_date: "2026-11-20",
    preferred_date: null,
    preferred_time: "MORNING",
    items: [
      {
        id: "l1",
        product_id: "i1",
        item_name: "Filter cartridge",
        description: "",
        hsn: "",
        unit: "nos",
        base_price: 450,
        margin: 0,
        gst_rate: 18,
        quantity: 2,
        line_type: "PART",
        total_amount: 1062,
      },
    ],
    amount: 1062,
    only_by_visit: false,
    status: "NEW",
    is_overdue: true,
    completed_at: null,
    cancelled_at: null,
    cancel_reason: "",
    history: [{ at: "2026-11-18T10:00:00Z", by: "u1", by_name: "Meena", to: "NEW" }],
    territory_id: "t1",
    created_by_name: "Meena",
    created_at: "2026-11-18T10:00:00Z",
    updated_at: "2026-11-18T10:00:00Z",
    ...overrides,
  };
}

const WORK_ORDERS: WorkOrder[] = [
  wo({}),
  wo({
    id: "w2",
    wo_no: "WO/HO/26-27/0002",
    request: null,
    summary: "Quarterly service",
    priority: "LOW",
    items: [],
    amount: 0,
    status: "IN_PROGRESS",
    is_overdue: false,
  }),
  wo({ id: "w3", wo_no: "WO/HO/26-27/0003", request: null, status: "COMPLETED", is_overdue: false }),
];

vi.mock("../../products/sms/services/work-orders/api/workOrders", async (importOriginal) => ({
  ...(await importOriginal<typeof workOrdersApi>()),
  fetchWorkOrders: vi.fn(() => Promise.resolve(WORK_ORDERS)),
  fetchWorkOrderAssetChoices: vi.fn(() =>
    Promise.resolve([
      {
        id: "a1",
        name: "Narang RO – Peenya",
        serial_number: "RO1K-0042",
        item_name: "RO Plant",
        customer: { id: "c1", name: "Narang Plastics" },
        contact: { id: "p1", name: "Priya" },
        address: { ...NO_ADDRESS, street1: "Unit 2", city: "Peenya" },
      },
    ]),
  ),
  fetchWorkOrderCustomerChoices: vi.fn(() =>
    Promise.resolve([{ id: "c1", name: "Narang Plastics", shipping_address: NO_ADDRESS }]),
  ),
  fetchWorkOrderContactChoices: vi.fn(() => Promise.resolve([])),
  fetchWorkOrderItemChoices: vi.fn(() =>
    Promise.resolve([
      { ...PRESET, id: "i2", name: "Membrane cleaning", item_type: "SERVICE", base_price: 2000 },
      { ...PRESET, id: "i1", name: "Filter cartridge", item_type: "GOODS", base_price: 450 },
    ]),
  ),
  createWorkOrder: vi.fn(() => Promise.resolve({ ...WORK_ORDERS[1]!, id: "w9" })),
  setWorkOrderStatus: vi.fn(() => Promise.resolve(WORK_ORDERS[0])),
  convertRequest: vi.fn(() => Promise.resolve({ ...WORK_ORDERS[0]!, id: "w8" })),
}));

const REQUEST: ServiceRequest = {
  id: "r5",
  request_no: "REQ/HO/26-27/0005",
  summary: "Low pressure",
  description: "",
  request_type: "BREAKDOWN",
  priority: "MEDIUM",
  raised_via: "PHONE",
  customer: { id: "c1", name: "Narang Plastics" },
  contact: null,
  party_name: "Narang Plastics",
  assets: [],
  address: NO_ADDRESS,
  due_date: null,
  preferred_date: null,
  preferred_time: "ANY",
  status: "NEW",
  is_overdue: false,
  completed_at: null,
  cancelled_at: null,
  cancel_reason: "",
  history: [{ at: "2026-11-18T10:00:00Z", by: "u1", by_name: "Meena", to: "NEW" }],
  work_order: null,
  territory_id: "t1",
  created_by_name: "Meena",
  created_at: "2026-11-18T10:00:00Z",
  updated_at: "2026-11-18T10:00:00Z",
};

vi.mock("../../products/sms/services/requests/api/requests", async (importOriginal) => ({
  ...(await importOriginal<typeof requestsApi>()),
  fetchRequests: vi.fn(() =>
    Promise.resolve([
      REQUEST,
      {
        ...REQUEST,
        id: "r6",
        request_no: "REQ/HO/26-27/0006",
        status: "IN_PROGRESS",
        work_order: { id: "w1", wo_no: "WO/HO/26-27/0001", status: "NEW" },
      },
    ]),
  ),
  setRequestStatus: vi.fn(),
}));

vi.mock("../../products/dms/sales/api/customers", async (importOriginal) => ({
  ...(await importOriginal<typeof customersApi>()),
  createCustomer: vi.fn(),
}));

function sa(overrides: Partial<Appointment>): Appointment {
  return {
    id: "s1",
    sa_no: "SA/HO/26-27/0001",
    work_order: { id: "w1", wo_no: "WO/HO/26-27/0001", summary: "RO", status: "IN_PROGRESS", in_sight: true },
    customer: { id: "c1", name: "Narang Plastics" },
    assets: [],
    address: NO_ADDRESS,
    scheduled_date: "2026-12-10",
    start_time: "09:00",
    end_time: "11:00",
    technician: { id: "u6", name: "Ravi" },
    notes: "",
    services: [{ id: "l1", item_name: "Membrane cleaning", description: "", quantity: 1, unit: "nos" }],
    status: "SCHEDULED",
    is_overdue: false,
    started_at: null,
    completed_at: null,
    cancelled_at: null,
    cancel_reason: "",
    history: [],
    report: null,
    territory_id: "t1",
    created_by_name: "Meena",
    created_at: "2026-12-04T10:00:00Z",
    updated_at: "2026-12-04T10:00:00Z",
    ...overrides,
  };
}

vi.mock(
  "../../products/sms/services/appointments/api/appointments",
  async (importOriginal) => ({
    ...(await importOriginal<typeof appointmentsApi>()),
    fetchAppointments: vi.fn(() =>
      Promise.resolve([
        sa({}),
        // Another work order's: not on w1's tab.
        sa({
          id: "s9",
          sa_no: "SA/HO/26-27/0009",
          work_order: { id: "w2", wo_no: "WO/HO/26-27/0002", summary: "Q", status: "IN_PROGRESS", in_sight: true },
        }),
      ]),
    ),
    fetchAppointmentServices: vi.fn(() => Promise.resolve([])),
    fetchAppointmentWorkOrders: vi.fn(() => Promise.resolve([])),
    fetchAppointmentWorkOrder: vi.fn(() => Promise.resolve([])),
    fetchAppointmentTechnicians: vi.fn(() => Promise.resolve([])),
  }),
);

vi.mock("../hooks/useNotifications", () => ({
  useNotifications: () => ({
    notifications: [],
    readIds: new Set<string>(),
    unreadCount: 0,
    markAsRead: vi.fn(),
    markAllAsRead: vi.fn(),
  }),
}));

const screens = [{ path: "sms/*", element: <SmsRoutes /> }];
const BASE = "/acme-motors/sms/services/work-orders";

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

function rows() {
  return within(screen.getByRole("table"))
    .getAllByRole("rowheader")
    .map((row) => row.textContent);
}

async function openMenu(label: string) {
  fireEvent.keyDown(screen.getByRole("button", { name: `More actions for ${label}` }), {
    key: "Enter",
  });
  return screen.findByRole("menu");
}

describe("Work Orders in the sidebar", () => {
  it("comes last under Services: Assets, Requests, Work Orders (2026-12-03)", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    const assets = screen.getByRole("link", { name: "Assets" });
    const requests = screen.getByRole("link", { name: "Requests" });
    const workOrders = screen.getByRole("link", { name: "Work Orders" });
    expect(assets.compareDocumentPosition(requests) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(requests.compareDocumentPosition(workOrders) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
});

describe("the Work Orders list", () => {
  it("shows open ones by default, with where each came from", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    expect(rows()).toEqual([
      expect.stringContaining("WO/HO/26-27/0001"),
      expect.stringContaining("WO/HO/26-27/0002"),
    ]);
    expect(screen.getByText(/from REQ\/HO\/26-27\/0001/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "COMPLETED" } });
    expect(rows()).toEqual([expect.stringContaining("0003")]);
  });

  it("opens one beside the list with its request, services & parts and history", async () => {
    renderRoute({ path: `${BASE}/w1`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "WO/HO/26-27/0001" });
    expect(within(panel).getByRole("link", { name: "REQ/HO/26-27/0001" })).toBeInTheDocument();
    fireEvent.click(within(panel).getByRole("tab", { name: "Services & parts (1)" }));
    expect(within(panel).getByText("Filter cartridge")).toBeInTheDocument();
    // Each line says Service or Part (2026-12-03).
    expect(within(panel).getByRole("columnheader", { name: "Type" })).toBeInTheDocument();
    expect(within(panel).getByText("Part")).toBeInTheDocument();
    expect(within(panel).getAllByText("₹1,062").length).toBeGreaterThan(0);
    fireEvent.click(within(panel).getByRole("tab", { name: "History (1)" }));
    expect(within(panel).getByText("Made as New")).toBeInTheDocument();
  });

  it("is never started by hand; a New one with no services is completed by hand", async () => {
    // The owner, 2026-12-03: its first appointment starting starts it.
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    // w1 has a part and no services: no visit can be made for it.
    const menu = await openMenu("WO/HO/26-27/0001");
    expect(within(menu).queryByRole("menuitem", { name: "Start work" })).not.toBeInTheDocument();
    fireEvent.click(within(menu).getByRole("menuitem", { name: "Mark completed" }));
    await waitFor(() => expect(setWorkOrderStatus).toHaveBeenCalled());
    expect(vi.mocked(setWorkOrderStatus).mock.calls[0]!.slice(1, 3)).toEqual(["w1", "COMPLETED"]);
  });

  it("greys Mark completed on a New one with services: its appointments finish it", async () => {
    vi.mocked(fetchWorkOrders).mockResolvedValueOnce([
      wo({
        items: [{ ...WORK_ORDERS[0]!.items[0]!, item_name: "Membrane cleaning", line_type: "SERVICE" }],
      }),
    ]);
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    const menu = await openMenu("WO/HO/26-27/0001");
    expect(within(menu).getByRole("menuitem", { name: "Mark completed" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
  });
});

describe("the panel's Appointments tab (2026-12-04)", () => {
  const SERVICE_LINE = { ...WORK_ORDERS[0]!.items[0]!, line_type: "SERVICE" as const };
  const withServices = wo({
    status: "IN_PROGRESS",
    items: [
      { ...SERVICE_LINE, id: "l1", item_name: "Membrane cleaning" },
      { ...SERVICE_LINE, id: "l2", item_name: "Filter replacement" },
    ],
  });

  it("shows its visits and schedules one with the work order picked", async () => {
    vi.mocked(fetchWorkOrders).mockResolvedValueOnce([withServices]);
    vi.mocked(fetchAppointmentServices).mockResolvedValue([
      {
        id: "l1",
        item_name: "Membrane cleaning",
        description: "",
        quantity: 1,
        unit: "nos",
        booked_on: { id: "s1", sa_no: "SA/HO/26-27/0001", status: "SCHEDULED" },
      },
      { id: "l2", item_name: "Filter replacement", description: "", quantity: 1, unit: "nos", booked_on: null },
    ]);
    const { router } = renderRoute({ path: `${BASE}/w1`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "WO/HO/26-27/0001" });
    fireEvent.click(await within(panel).findByRole("tab", { name: "Appointments (1)" }));

    // No "Not scheduled" list (the owner, 2026-12-04): New Appointment shows the free services.
    expect(within(panel).queryByText("Not scheduled")).not.toBeInTheDocument();
    expect(within(panel).queryByText("Filter replacement")).not.toBeInTheDocument();

    const visits = await within(panel).findByRole("table", {
      name: "Appointments for WO/HO/26-27/0001",
    });
    expect(within(visits).getByRole("link", { name: "SA/HO/26-27/0001" })).toHaveAttribute(
      "href",
      "/acme-motors/sms/services/appointments/s1",
    );
    expect(within(visits).queryByText("SA/HO/26-27/0009")).not.toBeInTheDocument();
    expect(within(visits).getByText("Ravi")).toBeInTheDocument();

    const schedule = within(panel).getByRole("button", { name: "Schedule appointment" });
    await waitFor(() => expect(schedule).not.toHaveAttribute("aria-disabled"));
    fireEvent.click(schedule);
    await waitFor(() =>
      expect(router.state.location.pathname).toBe("/acme-motors/sms/services/appointments/new"),
    );
    const params = new URLSearchParams(router.state.location.search);
    expect(params.get("work_order")).toBe("w1");
    expect(params.get("back")).toBe(`${BASE}/w1`);
  });

  it("is not there for somebody who may not see appointments", async () => {
    const owner = ownerMembership();
    const kept = SMS_PERMISSIONS.filter((code) => !code.startsWith("sms.service_appointment."));
    vi.mocked(fetchMe).mockResolvedValue(
      me({
        memberships: [
          {
            ...owner,
            apps: owner.apps.map((app) => (app.key === "sms" ? smsAccessWith(...kept) : app)),
          },
        ],
      }),
    );
    renderRoute({ path: `${BASE}/w1`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "WO/HO/26-27/0001" });
    expect(within(panel).getByRole("tab", { name: /History/ })).toBeInTheDocument();
    expect(within(panel).queryByRole("tab", { name: /Appointments/ })).not.toBeInTheDocument();
    expect(fetchAppointments).not.toHaveBeenCalled();
  });

  it("is greyed with the reason when every service is booked", async () => {
    vi.mocked(fetchWorkOrders).mockResolvedValueOnce([withServices]);
    vi.mocked(fetchAppointmentServices).mockResolvedValue(
      ["l1", "l2"].map((id) => ({
        id,
        item_name: id,
        description: "",
        quantity: 1,
        unit: "nos",
        booked_on: { id: "s1", sa_no: "SA/HO/26-27/0001", status: "SCHEDULED" as const },
      })),
    );
    const { router } = renderRoute({ path: `${BASE}/w1`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "WO/HO/26-27/0001" });
    fireEvent.click(await within(panel).findByRole("tab", { name: "Appointments (1)" }));
    const button = within(panel).getByRole("button", { name: "Schedule appointment" });
    await waitFor(() =>
      expect(button).toHaveAttribute("title", "Every service is already on an appointment."),
    );
    expect(button).toHaveAttribute("aria-disabled", "true");
    fireEvent.click(button);
    expect(router.state.location.pathname).toBe(`${BASE}/w1`);
  });

  it("has nothing to book on a parts-only work order", async () => {
    // w1 as listed: one part, no services.
    renderRoute({ path: `${BASE}/w1`, children: screens });
    const panel = await screen.findByRole("complementary", { name: "WO/HO/26-27/0001" });
    fireEvent.click(await within(panel).findByRole("tab", { name: "Appointments (1)" }));
    expect(within(panel).getByRole("button", { name: "Schedule appointment" })).toHaveAttribute(
      "title",
      "This work order has no services: parts need no visit.",
    );
    expect(fetchAppointmentServices).not.toHaveBeenCalled();
  });

  it("has nothing to book on a finished work order", async () => {
    renderRoute({ path: `${BASE}/w3`, children: screens });
    const panel = await screen.findByRole("complementary", { name: "WO/HO/26-27/0003" });
    fireEvent.click(await within(panel).findByRole("tab", { name: "Appointments (0)" }));
    expect(within(panel).getByText("No appointments yet.")).toBeInTheDocument();
    expect(within(panel).getByRole("button", { name: "Schedule appointment" })).toHaveAttribute(
      "title",
      "Only an open work order gets appointments; this one is completed.",
    );
  });

});

describe("New Work Order", () => {
  it("is made directly: customer first, then their machine, with optional services & parts", async () => {
    const { router } = renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Work Order" });

    fireEvent.change(screen.getByLabelText(/^Summary/), { target: { value: "Quarterly service" } });
    const asset = screen.getByRole("combobox", { name: "Assets" });
    expect(asset).toBeDisabled();
    fireEvent.focus(screen.getByRole("combobox", { name: /^Customer/ }));
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Narang Plastics/ }));
    await waitFor(() => expect(asset).toBeEnabled());
    fireEvent.focus(asset);
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Narang RO – Peenya/ }));
    expect(screen.getByLabelText("City")).toHaveValue("Peenya");

    // EVERY LINE IS AN ITEM (2026-12-03): a typed line alone is not saved.
    fireEvent.click(screen.getByRole("button", { name: "+ Add Item" }));
    fireEvent.change(screen.getByLabelText("Description on line 1"), {
      target: { value: "Two hours" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save Work Order" }));
    expect(await screen.findByText(/Every line needs an item/)).toBeInTheDocument();
    expect(createWorkOrder).not.toHaveBeenCalled();

    fireEvent.focus(screen.getByRole("combobox", { name: "Item on line 1" }));
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Membrane cleaning/ }));
    fireEvent.change(screen.getByLabelText("Description on line 1"), {
      target: { value: "Two hours" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save Work Order" }));

    await waitFor(() => expect(createWorkOrder).toHaveBeenCalled());
    expect(vi.mocked(createWorkOrder).mock.calls[0]![1]).toMatchObject({
      summary: "Quarterly service",
      customer_id: "c1",
      asset_ids: ["a1"],
      items: [expect.objectContaining({ product_id: "i2", description: "Two hours", quantity: 1 })],
    });
    await waitFor(() => expect(router.state.location.pathname).toBe(`${BASE}/w9`));
  });

  it("shows Service or Part as the picked item is, with nothing to choose", async () => {
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Work Order" });

    fireEvent.click(screen.getByRole("button", { name: "+ Add Item" }));
    fireEvent.click(screen.getByRole("button", { name: "+ Add Item" }));
    fireEvent.focus(screen.getByRole("combobox", { name: "Item on line 1" }));
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Membrane cleaning/ }));
    fireEvent.focus(screen.getByRole("combobox", { name: "Item on line 2" }));
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Filter cartridge/ }));

    expect(screen.getByLabelText("Type of line 1")).toHaveTextContent("Service");
    expect(screen.getByLabelText("Type of line 2")).toHaveTextContent("Part");
    // Plain text: no box to change it.
    expect(screen.queryByRole("combobox", { name: /Type of line/ })).not.toBeInTheDocument();
  });
});

describe("Convert to work order, on Requests", () => {
  const REQUESTS = "/acme-motors/sms/services/requests";

  it("opens New Work Order filled in from the request; Save makes it", async () => {
    // The owner, 2026-12-04: nothing is made until Save; the customer is locked.
    const { router } = renderRoute({ path: REQUESTS, children: screens });
    await screen.findByRole("table");

    const menu = await openMenu("REQ/HO/26-27/0005");
    fireEvent.click(within(menu).getByRole("menuitem", { name: "Convert to work order" }));
    await screen.findByRole("heading", { level: 1, name: "New Work Order" });
    expect(router.state.location.pathname).toBe(`${BASE}/new`);
    expect(new URLSearchParams(router.state.location.search).get("request")).toBe("r5");
    expect(convertRequest).not.toHaveBeenCalled();

    expect(screen.getByText(/Converting request/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "REQ/HO/26-27/0005" })).toBeInTheDocument();
    expect(screen.getByLabelText(/^Summary/)).toHaveValue("Low pressure");
    const customer = screen.getByRole("combobox", { name: /^Customer/ });
    expect(customer).toHaveValue("Narang Plastics");
    expect(customer).toBeDisabled();

    fireEvent.change(screen.getByLabelText(/^Summary/), {
      target: { value: "Low pressure at the tap" },
    });
    fireEvent.click(screen.getByRole("button", { name: "+ Add Item" }));
    fireEvent.focus(screen.getByRole("combobox", { name: "Item on line 1" }));
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Membrane cleaning/ }));
    fireEvent.click(screen.getByRole("button", { name: "Save Work Order" }));

    await waitFor(() => expect(convertRequest).toHaveBeenCalled());
    const [, requestId, input] = vi.mocked(convertRequest).mock.calls[0]!;
    expect(requestId).toBe("r5");
    expect(input).toMatchObject({
      summary: "Low pressure at the tap",
      customer_id: "c1",
      items: [expect.objectContaining({ product_id: "i2", quantity: 1 })],
    });
    expect(createWorkOrder).not.toHaveBeenCalled();
    await waitFor(() => expect(router.state.location.pathname).toBe(`${BASE}/w8`));
  });

  it("Cancel goes back to the request and makes nothing", async () => {
    const { router } = renderRoute({
      path: `${BASE}/new?request=r5&back=${encodeURIComponent(REQUESTS)}`,
      children: screens,
    });
    await screen.findByRole("heading", { level: 1, name: "New Work Order" });
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(router.state.location.pathname).toBe(REQUESTS));
    expect(convertRequest).not.toHaveBeenCalled();
  });

  it("does not open for a request that already has a work order", async () => {
    renderRoute({ path: `${BASE}/new?request=r6`, children: screens });
    expect(
      await screen.findByText(/REQ\/HO\/26-27\/0006 already has work order WO\/HO\/26-27\/0001/),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save Work Order" })).not.toBeInTheDocument();
  });

  it("a request with a live work order follows it: no moving it by hand", async () => {
    renderRoute({ path: REQUESTS, children: screens });
    await screen.findByRole("table");

    const menu = await openMenu("REQ/HO/26-27/0006");
    expect(within(menu).getByRole("menuitem", { name: "Open work order WO/HO/26-27/0001" })).toBeInTheDocument();
    expect(within(menu).getByRole("menuitem", { name: "Mark completed" })).toHaveAttribute("data-disabled");
    expect(within(menu).getByText(/follows work order WO\/HO\/26-27\/0001/)).toBeInTheDocument();
  });
});

describe("+ Add new customer (the owner, 2026-12-03)", () => {
  const SRI = {
    id: "c9",
    name: "Sri Water",
    shipping_address: { ...NO_ADDRESS, city: "Hebbal" },
    contacts: [],
  };

  it("adds a customer in the New Customer dialog and picks them", async () => {
    vi.mocked(createCustomer).mockResolvedValue(SRI as never);
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Work Order" });

    const box = document.getElementById("request-customer")!;
    fireEvent.focus(box);
    fireEvent.change(box, { target: { value: "Sri Water" } });
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Add new customer “Sri Water”/ }));

    // The same New Customer form as Sales -> Customers, never inside this page's form.
    const dialog = await screen.findByRole("dialog", { name: "New Customer" });
    expect(dialog.parentElement?.closest("form")).toBeNull();
    expect(within(dialog).getByLabelText(/^Display Name/)).toHaveValue("Sri Water");
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));

    await waitFor(() => expect(createCustomer).toHaveBeenCalled());
    // Still on this page, with the new customer picked and their address filled.
    await waitFor(() => expect(box).toHaveValue("Sri Water"));
    expect(screen.getByRole("heading", { level: 1, name: "New Work Order" })).toBeInTheDocument();
    expect(screen.getByLabelText("City")).toHaveValue("Hebbal");
  });
});
