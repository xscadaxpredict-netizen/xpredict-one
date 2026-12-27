/**
 * DMS -> Services -> Service Appointments (the owner, 2026-12-03): one visit by
 * one technician for some of a work order's services. Fourth under Services,
 * the list format (today and upcoming by default), the panel with Details,
 * Services and History, the moves on the ⋮ (Cancel asks for a reason), and New
 * / Edit Appointment on their own page: work order, technician, date and
 * times, and the work order's services picked Zoho's way -- chips in the box,
 * the list under it (one already on another appointment is greyed and cannot
 * be picked).
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as appointmentsApi from "../../products/sms/services/appointments/api/appointments";
import {
  createAppointment,
  fetchAppointmentServices,
  fetchAppointments,
  fetchAppointmentWorkOrder,
  setAppointmentStatus,
  updateAppointment,
  type Appointment,
} from "../../products/sms/services/appointments/api/appointments";
import SmsRoutes from "../../products/sms/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { me, smsOwnerMembership as ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

const NO_ADDRESS = { street1: "", street2: "", city: "", state: "", zip_code: "", country: "" };

/** `YYYY-MM-DD`, `days` from today (the person's own day, as the screen counts). */
function dayFromToday(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() + days);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${String(d.getFullYear())}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

function sa(overrides: Partial<Appointment>): Appointment {
  return {
    id: "s1",
    sa_no: "SA/DLA/26-27/0001",
    work_order: {
      id: "w1",
      wo_no: "WO/DLA/26-27/0001",
      summary: "Quarterly service",
      status: "NEW",
      in_sight: true,
    },
    customer: { id: "c1", name: "Narang Plastics" },
    assets: [{ id: "a1", name: "Narang RO – Peenya", serial_number: "RO1K-0042", item_name: "RO Plant" }],
    address: { ...NO_ADDRESS, city: "Peenya" },
    scheduled_date: dayFromToday(2),
    start_time: "09:00",
    end_time: "11:00",
    technician: { id: "u7", name: "Kiru" },
    notes: "Bring the ladder",
    services: [
      { id: "l1", item_name: "Membrane cleaning", description: "", quantity: 1, unit: "nos" },
    ],
    status: "SCHEDULED",
    is_overdue: false,
    started_at: null,
    completed_at: null,
    cancelled_at: null,
    cancel_reason: "",
    history: [
      { at: "2026-12-01T10:00:00Z", by: "u1", by_name: "Meena", to: "SCHEDULED" },
      {
        at: "2026-12-02T10:00:00Z",
        by: "u1",
        by_name: "Meena",
        to: "SCHEDULED",
        from: "SCHEDULED",
        reason: "Rescheduled from 03 Dec 2026 09:00-11:00.",
      },
    ],
    report: null,
    territory_id: "t2",
    created_by_name: "Meena",
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-02T10:00:00Z",
    ...overrides,
  };
}

const APPOINTMENTS: Appointment[] = [
  sa({}),
  sa({
    id: "s2",
    sa_no: "SA/DLA/26-27/0002",
    scheduled_date: dayFromToday(-3),
    is_overdue: true,
    history: [],
  }),
  sa({ id: "s3", sa_no: "SA/DLA/26-27/0003", status: "COMPLETED", history: [] }),
];

const QUARTERLY = {
  id: "w1",
  wo_no: "WO/DLA/26-27/0001",
  summary: "Quarterly service",
  status: "NEW" as const,
  customer: { id: "c1", name: "Narang Plastics" },
};

vi.mock(
  "../../products/sms/services/appointments/api/appointments",
  async (importOriginal) => ({
    ...(await importOriginal<typeof appointmentsApi>()),
    fetchAppointments: vi.fn(() => Promise.resolve(APPOINTMENTS)),
    fetchAppointmentWorkOrders: vi.fn(() => Promise.resolve([QUARTERLY])),
    // Not in the first 50 any more: the preset is asked for by its id.
    fetchAppointmentWorkOrder: vi.fn(() => Promise.resolve([QUARTERLY])),
    fetchAppointmentTechnicians: vi.fn(() =>
      Promise.resolve([
        { user_id: "u6", name: "Ravi", email: "ravi@example.com" },
        { user_id: "u7", name: "Kiru", email: "kiru@example.com" },
      ]),
    ),
    fetchAppointmentServices: vi.fn(() =>
      Promise.resolve([
        {
          id: "l1",
          item_name: "Membrane cleaning",
          description: "",
          quantity: 1,
          unit: "nos",
          booked_on: { id: "s1", sa_no: "SA/DLA/26-27/0001", status: "SCHEDULED" },
        },
        {
          id: "l2",
          item_name: "Filter replacement",
          description: "",
          quantity: 1,
          unit: "nos",
          booked_on: null,
        },
      ]),
    ),
    createAppointment: vi.fn(() => Promise.resolve({ ...APPOINTMENTS[0]!, id: "s9" })),
    updateAppointment: vi.fn(() => Promise.resolve(APPOINTMENTS[0])),
    setAppointmentStatus: vi.fn(() => Promise.resolve(APPOINTMENTS[0])),
    deleteAppointment: vi.fn(() => Promise.resolve(undefined)),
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
const BASE = "/acme-motors/sms/services/appointments";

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

describe("Service Appointments in the sidebar", () => {
  it("comes after Work Orders under Services", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    const workOrders = screen.getByRole("link", { name: "Work Orders" });
    const appointments = screen.getByRole("link", { name: "Service Appointments" });
    expect(
      workOrders.compareDocumentPosition(appointments) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
  });
});

describe("the Service Appointments list", () => {
  it("shows today's and upcoming open ones by default; overdue and completed on their filters", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    expect(rows()).toEqual([expect.stringContaining("SA/DLA/26-27/0001")]);
    expect(screen.getByText("Kiru")).toBeInTheDocument();
    expect(screen.getByText("09:00–11:00")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "overdue" } });
    expect(rows()).toEqual([expect.stringContaining("0002")]);
    expect(screen.getByText(/Overdue · 09:00–11:00/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "COMPLETED" } });
    expect(rows()).toEqual([expect.stringContaining("0003")]);
  });

  it("opens one beside the list with its work order, services and history", async () => {
    renderRoute({ path: `${BASE}/s1`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "SA/DLA/26-27/0001" });
    expect(within(panel).getByRole("link", { name: "WO/DLA/26-27/0001" })).toBeInTheDocument();
    expect(within(panel).getByText("Kiru")).toBeInTheDocument();
    expect(within(panel).getByText("Bring the ladder")).toBeInTheDocument();
    fireEvent.click(within(panel).getByRole("tab", { name: "Services (1)" }));
    expect(within(panel).getByText("Membrane cleaning")).toBeInTheDocument();
    fireEvent.click(within(panel).getByRole("tab", { name: "History (2)" }));
    expect(
      within(panel).getByText(/Changed: Rescheduled from 03 Dec 2026 09:00-11:00\./),
    ).toBeInTheDocument();
    expect(within(panel).getByText("Scheduled")).toBeInTheDocument();
  });

  it("says Unassigned, has its own filter, and an unassigned one is not started", async () => {
    vi.mocked(fetchAppointments).mockResolvedValueOnce([
      ...APPOINTMENTS,
      sa({
        id: "s4",
        sa_no: "SA/DLA/26-27/0004",
        technician: null,
        scheduled_date: dayFromToday(2),
        history: [],
      }),
    ]);
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    const row = within(screen.getByRole("table"))
      .getByRole("rowheader", { name: /0004/ })
      .closest("tr")!;
    expect(within(row).getByText("Unassigned")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "unassigned" } });
    expect(rows()).toEqual([expect.stringContaining("0004")]);

    const menu = await openMenu("SA/DLA/26-27/0004");
    expect(within(menu).getByRole("menuitem", { name: "Start visit" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
  });

  it("starts a visit from the ⋮; cancelling asks why", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    let menu = await openMenu("SA/DLA/26-27/0001");
    fireEvent.click(within(menu).getByRole("menuitem", { name: "Start visit" }));
    await waitFor(() => expect(setAppointmentStatus).toHaveBeenCalled());
    expect(vi.mocked(setAppointmentStatus).mock.calls[0]!.slice(1, 3)).toEqual([
      "s1",
      "IN_PROGRESS",
    ]);

    menu = await openMenu("SA/DLA/26-27/0001");
    fireEvent.click(within(menu).getByRole("menuitem", { name: "Cancel appointment" }));
    const dialog = await screen.findByRole("dialog", { name: "Cancel SA/DLA/26-27/0001" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel appointment" }));
    expect(await within(dialog).findByText("Say why the appointment is cancelled.")).toBeInTheDocument();
    fireEvent.change(within(dialog).getByLabelText(/Reason/), {
      target: { value: "Customer away" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel appointment" }));
    await waitFor(() => expect(setAppointmentStatus).toHaveBeenCalledTimes(2));
    expect(vi.mocked(setAppointmentStatus).mock.calls[1]!.slice(1)).toEqual([
      "s1",
      "CANCELLED",
      "Customer away",
    ]);
  });
});

describe("New / Edit Appointment", () => {
  async function pickWorkOrder() {
    fireEvent.focus(document.getElementById("sa-work-order")!);
    fireEvent.mouseDown(await screen.findByRole("option", { name: /WO\/DLA\/26-27\/0001/ }));
  }

  /** Opens the services list and answers its options. */
  async function servicesList() {
    fireEvent.focus(document.getElementById("sa-services")!);
    return within(await screen.findByRole("listbox"));
  }

  it("picks the work order, then its technician and free services, and saves", async () => {
    const { router } = renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Appointment" });

    // Nothing to choose until the work order is picked.
    expect(screen.getByLabelText(/^Technician/)).toBeDisabled();
    await pickWorkOrder();
    await waitFor(() => expect(screen.getByLabelText(/^Technician/)).toBeEnabled());

    // A service on another appointment is greyed and says where; picking it does nothing.
    let list = await servicesList();
    const cleaning = await list.findByRole("option", { name: /Membrane cleaning/ });
    expect(cleaning).toHaveAttribute("aria-disabled", "true");
    expect(cleaning).toHaveTextContent("On SA/DLA/26-27/0001");
    fireEvent.mouseDown(cleaning);
    expect(screen.queryByRole("button", { name: "Remove Membrane cleaning" })).not.toBeInTheDocument();
    // A free one becomes a chip in the box, and the list stays open with it ticked.
    fireEvent.mouseDown(list.getByRole("option", { name: /Filter replacement/ }));
    expect(screen.getByRole("button", { name: "Remove Filter replacement" })).toBeInTheDocument();
    list = within(screen.getByRole("listbox"));
    expect(list.getByRole("option", { name: /Filter replacement/ })).toHaveAttribute(
      "aria-selected",
      "true",
    );

    fireEvent.change(screen.getByLabelText(/^Technician/), { target: { value: "u6" } });
    fireEvent.change(screen.getByLabelText(/^Date/), { target: { value: dayFromToday(1) } });
    fireEvent.change(screen.getByLabelText(/^Start time/), { target: { value: "14:00" } });
    fireEvent.change(screen.getByLabelText(/^End time/), { target: { value: "13:00" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Appointment" }));
    expect(await screen.findByText("The appointment ends after it starts.")).toBeInTheDocument();
    expect(createAppointment).not.toHaveBeenCalled();

    fireEvent.change(screen.getByLabelText(/^End time/), { target: { value: "16:00" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Appointment" }));
    await waitFor(() => expect(createAppointment).toHaveBeenCalled());
    expect(vi.mocked(createAppointment).mock.calls[0]![1]).toEqual({
      work_order_id: "w1",
      technician_user_id: "u6",
      line_ids: ["l2"],
      scheduled_date: dayFromToday(1),
      start_time: "14:00",
      end_time: "16:00",
      notes: "",
    });
    await waitFor(() => expect(router.state.location.pathname).toBe(`${BASE}/s9`));
  });

  it("needs the work order and at least one service -- not the technician", async () => {
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Appointment" });

    fireEvent.click(screen.getByRole("button", { name: "Save Appointment" }));
    expect(await screen.findByText("Choose the work order this visit is for.")).toBeInTheDocument();
    expect(screen.getByText("Pick at least one of the work order's services.")).toBeInTheDocument();
    expect(screen.queryByText("Choose the technician.")).not.toBeInTheDocument();
    expect(createAppointment).not.toHaveBeenCalled();
  });

  it("saves one unassigned, to assign later (2026-12-07)", async () => {
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Appointment" });
    await pickWorkOrder();
    await waitFor(() => expect(screen.getByLabelText(/^Technician/)).toBeEnabled());
    expect(screen.getByLabelText(/^Technician/)).toHaveValue("");
    expect(screen.getByRole("option", { name: "Unassigned (assign later)" })).toBeInTheDocument();

    const list = await servicesList();
    fireEvent.mouseDown(await list.findByRole("option", { name: /Filter replacement/ }));
    fireEvent.change(screen.getByLabelText(/^Date/), { target: { value: dayFromToday(1) } });
    fireEvent.change(screen.getByLabelText(/^Start time/), { target: { value: "10:00" } });
    fireEvent.change(screen.getByLabelText(/^End time/), { target: { value: "12:00" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Appointment" }));

    await waitFor(() => expect(createAppointment).toHaveBeenCalled());
    expect(vi.mocked(createAppointment).mock.calls[0]![1]).toMatchObject({
      technician_user_id: null,
      line_ids: ["l2"],
    });
  });

  it("comes with the work order picked from its panel's Schedule appointment", async () => {
    renderRoute({ path: `${BASE}/new?work_order=w1`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Appointment" });

    await waitFor(() =>
      expect(document.getElementById("sa-work-order")).toHaveValue("WO/DLA/26-27/0001"),
    );
    expect(fetchAppointmentWorkOrder).toHaveBeenCalledWith("acme-motors", "w1");
    await waitFor(() => expect(document.getElementById("sa-services")).toBeEnabled());
    const list = await servicesList();
    expect(await list.findByRole("option", { name: /Filter replacement/ })).not.toHaveAttribute(
      "aria-disabled",
    );
  });

  it("edits one: its work order is fixed and its own services count as free", async () => {
    vi.mocked(fetchAppointmentServices).mockResolvedValueOnce([
      { id: "l1", item_name: "Membrane cleaning", description: "", quantity: 1, unit: "nos", booked_on: null },
      { id: "l2", item_name: "Filter replacement", description: "", quantity: 1, unit: "nos", booked_on: null },
    ]);
    renderRoute({ path: `${BASE}/s1/edit`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "Edit SA/DLA/26-27/0001" });

    expect(document.getElementById("sa-work-order")).toBeDisabled();
    expect(vi.mocked(fetchAppointmentServices).mock.calls[0]![1]).toEqual({
      workOrderId: "w1",
      appointmentId: "s1",
    });
    // Its own service is already a chip.
    expect(
      await screen.findByRole("button", { name: "Remove Membrane cleaning" }),
    ).toBeInTheDocument();
    const list = await servicesList();
    fireEvent.mouseDown(await list.findByRole("option", { name: /Filter replacement/ }));
    // Backspace in the empty search takes the last chip off; × takes any off.
    fireEvent.keyDown(document.getElementById("sa-services")!, { key: "Backspace" });
    expect(screen.queryByRole("button", { name: "Remove Filter replacement" })).not.toBeInTheDocument();
    fireEvent.mouseDown(list.getByRole("option", { name: /Filter replacement/ }));
    fireEvent.click(screen.getByRole("button", { name: "Save Appointment" }));

    await waitFor(() => expect(updateAppointment).toHaveBeenCalled());
    const [, id, input] = vi.mocked(updateAppointment).mock.calls[0]!;
    expect(id).toBe("s1");
    expect(input).toMatchObject({ technician_user_id: "u7", line_ids: ["l1", "l2"] });
    expect(input).not.toHaveProperty("work_order_id");
  });
});
