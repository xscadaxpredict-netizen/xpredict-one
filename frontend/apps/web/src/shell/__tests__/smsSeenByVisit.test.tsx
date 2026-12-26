/**
 * A TECHNICIAN ON THEIR OWN VISIT (the owner, 2026-12-26; Q166, Q167): they
 * open its work order and its machine, see no prices, and change nothing --
 * and they start the visit without being able to edit it. The server decides
 * each (`only_by_visit`, `in_sight`, `sms.service_appointment.start`); these
 * pin that the screens show it.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as appointmentsApi from "../../products/sms/services/appointments/api/appointments";
import {
  fetchAppointments,
  setAppointmentStatus,
  type Appointment,
} from "../../products/sms/services/appointments/api/appointments";
import type * as assetsApi from "../../products/sms/services/assets/api/assets";
import type { Asset } from "../../products/sms/services/assets/api/assets";
import type * as reportsApi from "../../products/sms/services/service-reports/api/serviceReports";
import {
  fetchServiceReports,
  type ServiceReport,
} from "../../products/sms/services/service-reports/api/serviceReports";
import type * as workOrdersApi from "../../products/sms/services/work-orders/api/workOrders";
import {
  fetchWorkOrders,
  type WorkOrder,
} from "../../products/sms/services/work-orders/api/workOrders";
import SmsRoutes from "../../products/sms/routes";
import { useUiStore } from "../../stores/uiStore";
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
const CUSTOMER = { id: "c1", name: "Narang Plastics" };
const WHEN = { created_at: "2026-12-04T10:00:00Z", updated_at: "2026-12-04T10:00:00Z" };
const JOB = { id: "w1", wo_no: "WO/DLA/26-27/0001", summary: "Fix the RO" };

/** As the server sends the work order of a visit: no prices in it anywhere. */
function workOrder(overrides: Partial<WorkOrder> = {}): WorkOrder {
  return {
    ...JOB,
    ...WHEN,
    request: { id: "r1", request_no: "REQ/DLA/26-27/0001", in_sight: false },
    description: "",
    work_type: "BREAKDOWN",
    priority: "HIGH",
    customer: CUSTOMER,
    contact: null,
    party_name: "Narang Plastics",
    assets: [],
    address: NO_ADDRESS,
    due_date: null,
    preferred_date: null,
    preferred_time: "ANY",
    items: [
      {
        id: "l1",
        product_id: "i1",
        item_name: "Membrane cleaning",
        description: "",
        hsn: "",
        unit: "nos",
        base_price: null,
        margin: null,
        gst_rate: null,
        quantity: 1,
        line_type: "SERVICE",
        total_amount: null,
      },
    ],
    amount: null,
    only_by_visit: true,
    status: "NEW",
    is_overdue: false,
    completed_at: null,
    cancelled_at: null,
    cancel_reason: "",
    history: [],
    territory_id: "t1",
    created_by_name: "Meena",
    ...overrides,
  };
}

const MACHINE: Asset = {
  ...WHEN,
  id: "a1",
  name: "Peenya RO",
  item: { id: "i9", name: "RO Plant", item_code: "" },
  serial_number: null,
  customer: CUSTOMER,
  contact: null,
  party_name: "Narang Plastics",
  address: NO_ADDRESS,
  installed_on: null,
  warranty_expires_on: null,
  in_warranty: null,
  amc: null,
  only_by_visit: true,
  status: "ACTIVE",
  notes: "",
  territory_id: "t1",
};

function visit(overrides: Partial<Appointment> = {}): Appointment {
  return {
    ...WHEN,
    id: "s1",
    sa_no: "SA/DLA/26-27/0001",
    work_order: { ...JOB, status: "NEW", in_sight: true },
    customer: CUSTOMER,
    assets: [],
    address: NO_ADDRESS,
    scheduled_date: "2099-12-10",
    start_time: "09:00",
    end_time: "11:00",
    technician: { id: "u6", name: "Ravi" },
    notes: "",
    services: [],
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
    ...overrides,
  };
}

function report(inSight: boolean): ServiceReport {
  return {
    ...WHEN,
    id: "sr1",
    sr_no: "SR/DLA/26-27/0001",
    status: "DRAFT",
    appointment: {
      id: "s1",
      sa_no: "SA/DLA/26-27/0001",
      status: "IN_PROGRESS",
      scheduled_date: "2026-12-08",
      start_time: "09:00",
      end_time: "11:00",
      started_at: null,
      completed_at: null,
    },
    work_order: { ...JOB, status: "IN_PROGRESS", in_sight: inSight },
    customer: CUSTOMER,
    assets: [],
    address: NO_ADDRESS,
    technician: { id: "u6", name: "Ravi" },
    findings: "",
    remarks: "",
    items: [],
    photos: [],
    technician_signature: null,
    customer_name: "",
    customer_signature: null,
    customer_signed_via: "",
    sign_link: null,
    you: { sign: true, send_sign_link: true },
    history: [],
    territory_id: "t1",
    created_by_name: "Ravi",
  };
}

vi.mock("../../products/sms/services/work-orders/api/workOrders", async (importOriginal) => ({
  ...(await importOriginal<typeof workOrdersApi>()),
  fetchWorkOrders: vi.fn(),
}));
vi.mock("../../products/sms/services/assets/api/assets", async (importOriginal) => ({
  ...(await importOriginal<typeof assetsApi>()),
  fetchAssets: vi.fn(() => Promise.resolve([MACHINE])),
}));
vi.mock(
  "../../products/sms/services/appointments/api/appointments",
  async (importOriginal) => ({
    ...(await importOriginal<typeof appointmentsApi>()),
    fetchAppointments: vi.fn(),
    fetchAppointmentServices: vi.fn(() => Promise.resolve([])),
    setAppointmentStatus: vi.fn(() => Promise.resolve(visit({ status: "IN_PROGRESS" }))),
  }),
);
vi.mock(
  "../../products/sms/services/service-reports/api/serviceReports",
  async (importOriginal) => ({
    ...(await importOriginal<typeof reportsApi>()),
    fetchServiceReports: vi.fn(),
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
const BASE = "/acme-motors/sms/services";

/** Every SMS permission, or only these. */
function signedInWith(permissions: string[] = SMS_PERMISSIONS) {
  const owner = ownerMembership();
  vi.mocked(fetchMe).mockResolvedValue(
    me({
      memberships: [
        {
          ...owner,
          apps: owner.apps.map((app) => (app.key === "sms" ? smsAccessWith(...permissions) : app)),
        },
      ],
    }),
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  signedInWith();
  vi.mocked(fetchWorkOrders).mockResolvedValue([workOrder()]);
  vi.mocked(fetchAppointments).mockResolvedValue([visit()]);
  window.localStorage.clear();
  useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
});

/** The panel's ⋮ (the row has the same one). */
async function panelMenu(panel: HTMLElement, label: string) {
  fireEvent.keyDown(within(panel).getByRole("button", { name: `More actions for ${label}` }), {
    key: "Enter",
  });
  return screen.findByRole("menu");
}

const greyed = (menu: HTMLElement) =>
  within(menu)
    .getAllByRole("menuitem")
    .map((item) => [item.textContent, item.getAttribute("aria-disabled") === "true"]);

describe("the work order of their visit", () => {
  // Their role holds every permission: what greys it is the rule.
  it("lists what to do and shows no price, column or total", async () => {
    renderRoute({ path: `${BASE}/work-orders/w1`, children: screens });

    const panel = await screen.findByRole("complementary", { name: JOB.wo_no });
    fireEvent.click(within(panel).getByRole("tab", { name: "Services & parts (1)" }));
    expect(within(panel).getByText("Membrane cleaning")).toBeInTheDocument();
    expect(
      within(panel)
        .getAllByRole("columnheader")
        .map((column) => column.textContent),
    ).toEqual(["Item", "Type", "Qty"]);
    expect(within(panel).queryByText(/₹|Total/)).not.toBeInTheDocument();
  });

  it("cannot be edited, moved, deleted or booked again, and says why", async () => {
    renderRoute({ path: `${BASE}/work-orders/w1`, children: screens });

    const panel = await screen.findByRole("complementary", { name: JOB.wo_no });
    fireEvent.click(within(panel).getByRole("tab", { name: /Appointments/ }));
    const book = within(panel).getByRole("button", { name: "Schedule appointment" });
    expect(book).toHaveAttribute("aria-disabled", "true");
    expect(book).toHaveAttribute("title", expect.stringContaining("because of a visit"));

    const menu = await panelMenu(panel, JOB.wo_no);
    const items = greyed(menu);
    expect(items.map(([label]) => label)).toEqual(
      expect.arrayContaining(["Edit", "Cancel work order", "Delete"]),
    );
    expect(items.every(([, disabled]) => disabled)).toBe(true);
    expect(within(menu).getByText(/because of a visit/)).toBeInTheDocument();
  });

  it("has no form at its edit address", async () => {
    renderRoute({ path: `${BASE}/work-orders/w1/edit`, children: screens });

    expect(await screen.findByText(/because of a visit/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save" })).not.toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: /Summary/ })).not.toBeInTheDocument();
  });

  it("names its request without a link they could not follow", async () => {
    renderRoute({ path: `${BASE}/work-orders/w1`, children: screens });

    const panel = await screen.findByRole("complementary", { name: JOB.wo_no });
    expect(within(panel).getByText("REQ/DLA/26-27/0001")).toBeInTheDocument();
    expect(within(panel).queryByRole("link", { name: "REQ/DLA/26-27/0001" })).toBeNull();
  });
});

describe("the machine of their visit", () => {
  it("opens, and is neither edited nor deleted", async () => {
    renderRoute({ path: `${BASE}/assets/a1`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "Peenya RO" });
    const menu = await panelMenu(panel, "Peenya RO");
    expect(greyed(menu)).toEqual([
      ["Edit", true],
      ["Delete", true],
    ]);
    expect(within(menu).getByText(/because of a visit/)).toBeInTheDocument();
  });

  it("has no form at its edit address", async () => {
    renderRoute({ path: `${BASE}/assets/a1/edit`, children: screens });

    expect(await screen.findByText(/because of a visit/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save" })).not.toBeInTheDocument();
  });
});

describe("a visit's work order", () => {
  it.each([
    ["is a link they can follow", true, SMS_PERMISSIONS, true],
    ["is plain text once the visit is cancelled", false, SMS_PERMISSIONS, false],
    [
      "is plain text for a role without work orders",
      true,
      SMS_PERMISSIONS.filter((code) => !code.startsWith("sms.work_order.")),
      false,
    ],
  ])("%s", async (_what, in_sight, permissions, linked) => {
    signedInWith(permissions);
    const work_order = { ...JOB, status: "NEW" as const, in_sight };
    vi.mocked(fetchAppointments).mockResolvedValue([visit({ work_order })]);
    vi.mocked(fetchServiceReports).mockResolvedValue([report(in_sight)]);

    const { unmount } = renderRoute({ path: `${BASE}/appointments/s1`, children: screens });
    let panel = await screen.findByRole("complementary", { name: "SA/DLA/26-27/0001" });
    expect(within(panel).getByText(JOB.wo_no)).toBeInTheDocument();
    expect(within(panel).queryByRole("link", { name: JOB.wo_no }) !== null).toBe(linked);
    unmount();

    renderRoute({ path: `${BASE}/service-reports/sr1`, children: screens });
    panel = await screen.findByRole("complementary", { name: "SR/DLA/26-27/0001" });
    expect(within(panel).getByText(JOB.wo_no)).toBeInTheDocument();
    expect(within(panel).queryByRole("link", { name: JOB.wo_no }) !== null).toBe(linked);
  });
});

describe("starting a visit is not editing it", () => {
  const VIEW = "sms.service_appointment.view";

  async function menuFor(permissions: string[], overrides: Partial<Appointment> = {}) {
    signedInWith(permissions);
    vi.mocked(fetchAppointments).mockResolvedValue([visit(overrides)]);
    renderRoute({ path: `${BASE}/appointments/s1`, children: screens });
    const panel = await screen.findByRole("complementary", { name: "SA/DLA/26-27/0001" });
    return panelMenu(panel, "SA/DLA/26-27/0001");
  }

  it("a technician who may start one starts it and does nothing else", async () => {
    const menu = await menuFor([VIEW, "sms.service_appointment.start"]);
    expect(greyed(menu)).toEqual([
      ["Edit", true],
      ["Start visit", false],
      ["Cancel appointment", true],
      ["Delete", true],
    ]);
    expect(within(menu).queryByText(/but not change them/)).not.toBeInTheDocument();
    fireEvent.click(within(menu).getByRole("menuitem", { name: "Start visit" }));
    await waitFor(() => expect(setAppointmentStatus).toHaveBeenCalled());
  });

  it("somebody who may only edit one does not start it", async () => {
    const menu = await menuFor([VIEW, "sms.service_appointment.update"]);
    expect(greyed(menu)).toEqual([
      ["Edit", false],
      ["Start visit", true],
      ["Cancel appointment", true],
      ["Delete", true],
    ]);
  });

  it("restoring a cancelled one is editing it", async () => {
    const menu = await menuFor([VIEW, "sms.service_appointment.start"], { status: "CANCELLED" });
    expect(greyed(menu)).toContainEqual(["Restore", true]);
  });
});
