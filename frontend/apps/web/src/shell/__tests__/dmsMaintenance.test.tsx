/**
 * DMS -> Services -> Scheduled Maintenance (the owner, 2026-12-07; the AMC
 * split, step D): a standing instruction under a live AMC plan. Sixth under
 * Services, the list format (Active by default; Stopped = its plan ended or
 * was cancelled), the panel with Details (both templates, no technician),
 * Services & parts, Visits (worked out by the server, each with its work order
 * when one is made) and History, Cancel / Restore / Delete on the ⋮ (Delete
 * greyed once a work order is made), and New / Edit on their own page: the
 * customer, then one of their LIVE plans, then one of its assets -- all fixed
 * once made -- how often and the first visit, the two templates, the lines,
 * and the visit dates shown before saving. The plan's panel lists its
 * schedules.
 *
 * THE DAILY RUN (the owner, 2026-12-08): the RESPONSIBLE PERSON (whoever saves
 * it unless changed; only people who can see the plan's territory are offered)
 * and a MISSED visit (its date passed with nothing made) -- with MAKE IT NOW (a
 * day picked, today or later) and SKIP (a reason), and UNDO SKIP on a skipped
 * one.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as amcApi from "../../products/dms/services/amc-plans/api/amcPlans";
import type * as smApi from "../../products/dms/services/maintenance/api/maintenanceSchedules";
import {
  actOnMissedVisit,
  createMaintenanceSchedule,
  fetchMaintenanceAssetChoices,
  fetchMaintenanceSchedules,
  fetchMaintenancePlanChoices,
  setMaintenanceScheduleStatus,
  updateMaintenanceSchedule,
  type MaintenanceSchedule,
} from "../../products/dms/services/maintenance/api/maintenanceSchedules";
import type { AmcPlan } from "../../products/dms/services/amc-plans/api/amcPlans";
import DmsRoutes from "../../products/dms/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

const NO_ADDRESS = { street1: "", street2: "", city: "", state: "", zip_code: "", country: "" };
const PRESET = { hsn: "", unit: "nos", gst_rate: 18, sales_description: "" };

function schedule(overrides: Partial<MaintenanceSchedule>): MaintenanceSchedule {
  return {
    id: "s1",
    sm_no: "SM/DLA/26-27/0001",
    plan: {
      id: "m1",
      amc_no: "AMC/DLA/26-27/0001",
      state: "ACTIVE",
      start_date: "2026-04-01",
      end_date: "2027-03-31",
    },
    customer: { id: "c1", name: "Narang Plastics" },
    asset: { id: "a1", name: "Narang RO – Peenya", serial_number: "RO1K-0042", item_name: "RO Plant" },
    frequency: "QUARTERLY",
    first_visit_date: "2026-04-01",
    summary: "Quarterly service",
    description: "Clean the membrane",
    work_type: "GENERAL_SERVICE",
    priority: "MEDIUM",
    start_time: "10:00",
    end_time: "13:00",
    appointment_notes: "Carry a spare filter",
    items: [
      {
        id: "l1",
        product_id: "p1",
        item_name: "Membrane cleaning",
        description: "",
        hsn: "998719",
        unit: "job",
        base_price: 2000,
        margin: 10,
        gst_rate: 18,
        quantity: 2,
        line_type: "SERVICE",
        total_amount: 5192,
      },
    ],
    amount: 5192,
    status: "ACTIVE",
    makes_visits: true,
    next_visit: "2027-01-01",
    visits: [
      {
        date: "2026-04-01",
        made: true,
        missed: false,
        skipped: null,
        work_order: { id: "w1", wo_no: "WO/DLA/26-27/0007", status: "COMPLETED" },
      },
      { date: "2026-07-01", made: true, missed: false, skipped: null, work_order: null },
      { date: "2026-10-01", made: false, missed: true, skipped: null, work_order: null },
      { date: "2027-01-01", made: false, missed: false, skipped: null, work_order: null },
    ],
    cancelled_at: null,
    cancel_reason: "",
    history: [{ at: "2026-04-01T10:00:00Z", by: "u1", by_name: "Meena", to: "ACTIVE" }],
    territory_id: "t1",
    responsible: { id: "u1", name: "Meena" },
    created_by_name: "Meena",
    created_at: "2026-04-01T10:00:00Z",
    updated_at: "2026-04-01T10:00:00Z",
    ...overrides,
  };
}

const SCHEDULES: MaintenanceSchedule[] = [
  schedule({}),
  schedule({
    id: "s2",
    sm_no: "SM/DLA/26-27/0002",
    asset: { id: "a2", name: "Narang RO – Hosur", serial_number: "", item_name: "RO Plant" },
    frequency: "YEARLY",
    summary: "Yearly overhaul",
    visits: [{ date: "2026-04-01", made: false, missed: false, skipped: null, work_order: null }],
    next_visit: null,
    plan: {
      id: "m3",
      amc_no: "AMC/DLA/25-26/0007",
      state: "EXPIRED",
      start_date: "2025-04-01",
      end_date: "2026-03-31",
    },
    makes_visits: false,
  }),
  schedule({
    id: "s3",
    sm_no: "SM/DLA/26-27/0003",
    status: "CANCELLED",
    makes_visits: false,
    next_visit: null,
    cancel_reason: "Asset moved",
  }),
];

vi.mock(
  "../../products/dms/services/maintenance/api/maintenanceSchedules",
  async (importOriginal) => ({
    ...(await importOriginal<typeof smApi>()),
    fetchMaintenanceSchedules: vi.fn(() => Promise.resolve(SCHEDULES)),
    fetchMaintenanceCustomerChoices: vi.fn(() =>
      Promise.resolve([{ id: "c1", name: "Narang Plastics", shipping_address: NO_ADDRESS }]),
    ),
    fetchMaintenancePlanChoices: vi.fn(() =>
      Promise.resolve([
        {
          id: "m1",
          amc_no: "AMC/DLA/26-27/0001",
          customer: { id: "c1", name: "Narang Plastics" },
          start_date: "2026-04-01",
          end_date: "2027-03-31",
        },
      ]),
    ),
    fetchMaintenanceAssetChoices: vi.fn(() =>
      Promise.resolve([
        {
          id: "a1",
          name: "Narang RO – Peenya",
          serial_number: "RO1K-0042",
          item_name: "RO Plant",
          customer: { id: "c1", name: "Narang Plastics" },
          contact: null,
          address: NO_ADDRESS,
        },
      ]),
    ),
    fetchMaintenanceResponsibleChoices: vi.fn(() =>
      Promise.resolve([
        { user_id: "user-1", name: "Anita Fernandes", email: "anita.f@acmemotors.in" },
        { user_id: "u1", name: "Meena", email: "meena@acmemotors.in" },
      ]),
    ),
    fetchMaintenanceItemChoices: vi.fn(() =>
      Promise.resolve([
        { ...PRESET, id: "p1", name: "Membrane cleaning", item_type: "SERVICE", base_price: 2000 },
        { ...PRESET, id: "p2", name: "Filter cartridge", item_type: "GOODS", base_price: 450 },
      ]),
    ),
    createMaintenanceSchedule: vi.fn(() => Promise.resolve({ ...SCHEDULES[0]!, id: "s9" })),
    updateMaintenanceSchedule: vi.fn(() => Promise.resolve(SCHEDULES[0])),
    setMaintenanceScheduleStatus: vi.fn(() => Promise.resolve(SCHEDULES[0])),
    actOnMissedVisit: vi.fn(() => Promise.resolve(SCHEDULES[0])),
  }),
);

const PLAN: AmcPlan = {
  id: "m1",
  amc_no: "AMC/DLA/26-27/0001",
  customer: { id: "c1", name: "Narang Plastics" },
  party_name: "Narang Plastics",
  assets: [
    { id: "a1", name: "Narang RO – Peenya", serial_number: "RO1K-0042", item_name: "RO Plant" },
  ],
  plan_type: { id: "t-comp", name: "Comprehensive", covers_parts: true, is_active: true },
  clauses: [],
  documents: [],
  start_date: "2026-04-01",
  tenure_months: 12,
  end_date: "2027-03-31",
  notes: "",
  status: "ACTIVE",
  state: "ACTIVE",
  cancelled_at: null,
  cancel_reason: "",
  history: [],
  territory_id: "t1",
  created_by_name: "Meena",
  created_at: "2026-04-01T10:00:00Z",
  updated_at: "2026-04-01T10:00:00Z",
};

vi.mock("../../products/dms/services/amc-plans/api/amcPlans", async (importOriginal) => ({
  ...(await importOriginal<typeof amcApi>()),
  fetchAmcPlans: vi.fn(() => Promise.resolve([PLAN])),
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
const BASE = "/acme-motors/dms/services/scheduled-maintenance";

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

/** Opens the picker of that input and answers its own list. */
async function listOf(inputId: string) {
  const input = document.getElementById(inputId)!;
  fireEvent.focus(input);
  await waitFor(() => expect(input).toHaveAttribute("aria-expanded", "true"));
  return within(document.getElementById(input.getAttribute("aria-controls")!)!);
}

describe("Scheduled Maintenance in the sidebar", () => {
  it("comes after AMC Plans under Services", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    const plans = screen.getByRole("link", { name: "AMC Plans" });
    const maintenance = screen.getByRole("link", { name: "Scheduled Maintenance" });
    expect(plans.compareDocumentPosition(maintenance) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
});

describe("the Scheduled Maintenance list", () => {
  it("shows active ones by default; a stopped one says why on its filter", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    expect(rows()).toEqual([expect.stringContaining("SM/DLA/26-27/0001")]);
    const row = screen.getByRole("rowheader", { name: /0001/ }).closest("tr")!;
    expect(within(row).getByText("Quarterly")).toBeInTheDocument();
    expect(within(row).getByText("01 Jan 2027")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "STOPPED" } });
    expect(rows()).toEqual([expect.stringContaining("SM/DLA/26-27/0002")]);
    expect(screen.getByText("AMC/DLA/25-26/0007 ended 31 Mar 2026")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "CANCELLED" } });
    expect(rows()).toEqual([expect.stringContaining("SM/DLA/26-27/0003")]);
  });

  it("opens one beside the list: a tab per template, no technician, its visits", async () => {
    renderRoute({ path: `${BASE}/s1`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "SM/DLA/26-27/0001" });
    expect(within(panel).getByText("Quarterly, from 01 Apr 2026")).toBeInTheDocument();
    // Who the daily run makes each visit in the name of (2026-12-08).
    const responsible = within(panel).getByText("Responsible person").closest("div")!;
    expect(within(responsible).getByText("Meena")).toBeInTheDocument();
    expect(within(panel).getByText(/two days before each visit/)).toBeInTheDocument();
    expect(within(panel).getByRole("link", { name: "AMC/DLA/26-27/0001" })).toBeInTheDocument();
    // The templates have their own tabs (the owner, 2026-12-07), not sections of Details.
    expect(within(panel).queryByText("Quarterly service")).not.toBeInTheDocument();
    expect(within(panel).queryByText("10:00 – 13:00")).not.toBeInTheDocument();

    fireEvent.click(within(panel).getByRole("tab", { name: "Work order" }));
    expect(within(panel).getByText("Quarterly service")).toBeInTheDocument();
    expect(within(panel).getByText("Clean the membrane")).toBeInTheDocument();
    // The work order's own table (2026-12-07): type, qty with unit, totals.
    expect(within(panel).getByText("Services & parts (1)")).toBeInTheDocument();
    expect(within(panel).getByText("Membrane cleaning")).toBeInTheDocument();
    expect(within(panel).getByText("2 job")).toBeInTheDocument();
    expect(within(panel).getByText("Total (with tax), at today's prices")).toBeInTheDocument();

    fireEvent.click(within(panel).getByRole("tab", { name: "Appointment" }));
    expect(within(panel).getByText("10:00 – 13:00")).toBeInTheDocument();
    expect(within(panel).getByText("Assigned on each appointment")).toBeInTheDocument();
    expect(within(panel).getByText("Carry a spare filter")).toBeInTheDocument();

    fireEvent.click(within(panel).getByRole("tab", { name: "Visits (4)" }));
    // Made and seen; made but not the person's to see; missed; not made yet.
    expect(within(panel).getByRole("link", { name: "WO/DLA/26-27/0007" })).toBeInTheDocument();
    expect(within(panel).getByText("Made (not yours to see)")).toBeInTheDocument();
    expect(
      within(panel).getByText("Missed: its date passed with nothing made"),
    ).toBeInTheDocument();
    expect(within(panel).getAllByText("Not made yet")).toHaveLength(1);
  });

  it("greys Delete once a work order is made, and cancels only with a reason", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    const menu = await openMenu("SM/DLA/26-27/0001");
    expect(within(menu).getByRole("menuitem", { name: "Delete" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    fireEvent.click(within(menu).getByRole("menuitem", { name: "Cancel schedule" }));
    const dialog = await screen.findByRole("dialog", { name: "Cancel SM/DLA/26-27/0001" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel schedule" }));
    expect(
      await within(dialog).findByText("Say why the scheduled maintenance is cancelled."),
    ).toBeInTheDocument();
    expect(setMaintenanceScheduleStatus).not.toHaveBeenCalled();
    fireEvent.change(within(dialog).getByLabelText(/Reason/), {
      target: { value: "Asset moved to another site" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel schedule" }));
    await waitFor(() => expect(setMaintenanceScheduleStatus).toHaveBeenCalled());
    expect(vi.mocked(setMaintenanceScheduleStatus).mock.calls[0]!.slice(1)).toEqual([
      "s1",
      "CANCELLED",
      "Asset moved to another site",
    ]);
  });
});

describe("New / Edit Scheduled Maintenance", () => {
  it("customer, then a live plan, then its asset; the visits show before saving", async () => {
    const { router } = renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Scheduled Maintenance" });

    // Each picker waits for the one before it.
    expect(document.getElementById("sm-plan")).toBeDisabled();
    expect(document.getElementById("sm-asset")).toBeDisabled();
    expect(screen.getByText("Pick the AMC plan to see the visits.")).toBeInTheDocument();

    fireEvent.mouseDown(await (await listOf("sm-customer")).findByRole("option", { name: /Narang Plastics/ }));
    await waitFor(() => expect(document.getElementById("sm-plan")).toBeEnabled());
    expect(vi.mocked(fetchMaintenancePlanChoices).mock.calls[0]![1]).toBe("c1");

    fireEvent.mouseDown(await (await listOf("sm-plan")).findByRole("option", { name: /AMC\/DLA\/26-27\/0001/ }));
    await waitFor(() => expect(document.getElementById("sm-asset")).toBeEnabled());
    expect(vi.mocked(fetchMaintenanceAssetChoices).mock.calls[0]![1]).toBe("m1");
    fireEvent.mouseDown(await (await listOf("sm-asset")).findByRole("option", { name: /Narang RO – Peenya/ }));

    // The first visit is the plan's start unless changed; the visits follow.
    expect(screen.getByLabelText("First visit")).toHaveValue("2026-04-01");
    const visits = screen.getByRole("list", { name: "Visit dates" });
    expect(within(visits).getAllByRole("listitem")).toHaveLength(4);
    fireEvent.change(screen.getByLabelText("How often"), { target: { value: "HALF_YEARLY" } });
    expect(within(visits).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "1. 01 Apr 2026",
      "2. 01 Oct 2026",
    ]);

    fireEvent.change(screen.getByLabelText(/^Summary/), { target: { value: "Half-yearly service" } });
    fireEvent.change(screen.getByLabelText("Start time"), { target: { value: "10:00" } });
    fireEvent.change(screen.getByLabelText("End time"), { target: { value: "12:30" } });
    // No technician anywhere on the template.
    expect(screen.queryByLabelText(/Technician/)).not.toBeInTheDocument();
    // The responsible person: whoever saves it, offered from the plan's people.
    expect(await screen.findByRole("option", { name: "Anita Fernandes (you)" })).toHaveProperty(
      "selected",
      true,
    );

    // The work order's own line table, inside the Work order template card.
    const woCard = screen.getByRole("region", { name: "Work order template" });
    fireEvent.click(within(woCard).getByRole("button", { name: "+ Add Item" }));
    fireEvent.focus(within(woCard).getByRole("combobox", { name: "Item on line 1" }));
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Filter cartridge/ }));
    fireEvent.change(screen.getByLabelText("Quantity of line 1"), { target: { value: "3" } });
    fireEvent.change(screen.getByLabelText("Margin of line 1"), { target: { value: "10" } });

    fireEvent.click(screen.getByRole("button", { name: "Save Scheduled Maintenance" }));
    await waitFor(() => expect(createMaintenanceSchedule).toHaveBeenCalled());
    expect(vi.mocked(createMaintenanceSchedule).mock.calls[0]![1]).toEqual({
      plan_id: "m1",
      asset_id: "a1",
      frequency: "HALF_YEARLY",
      first_visit_date: "2026-04-01",
      summary: "Half-yearly service",
      description: "",
      work_type: "GENERAL_SERVICE",
      priority: "MEDIUM",
      start_time: "10:00",
      end_time: "12:30",
      appointment_notes: "",
      responsible_user_id: "user-1",
      items: [
        {
          product_id: "p2",
          description: "",
          hsn: "",
          unit: "nos",
          base_price: 450,
          margin: 10,
          gst_rate: 18,
          quantity: 3,
        },
      ],
    });
    await waitFor(() => expect(router.state.location.pathname).toBe(`${BASE}/s9`));
  });

  it("needs the customer, the plan, the asset and a summary; times in order", async () => {
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Scheduled Maintenance" });

    fireEvent.change(screen.getByLabelText("Start time"), { target: { value: "13:00" } });
    fireEvent.change(screen.getByLabelText("End time"), { target: { value: "10:00" } });
    fireEvent.click(screen.getByRole("button", { name: "+ Add Item" }));
    fireEvent.click(screen.getByRole("button", { name: "Save Scheduled Maintenance" }));
    expect(await screen.findByText("Choose the customer.")).toBeInTheDocument();
    expect(screen.getByText("Choose the AMC plan.")).toBeInTheDocument();
    expect(screen.getByText("Choose the asset to service.")).toBeInTheDocument();
    expect(screen.getByText("The work order template needs a summary.")).toBeInTheDocument();
    expect(screen.getByText("The appointment ends after it starts.")).toBeInTheDocument();
    expect(screen.getByText(/Every line needs an item/)).toBeInTheDocument();
    expect(createMaintenanceSchedule).not.toHaveBeenCalled();
  });

  it("edits one: customer, plan and asset are fixed and not sent", async () => {
    renderRoute({ path: `${BASE}/s1/edit`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "Edit SM/DLA/26-27/0001" });

    expect(document.getElementById("sm-customer")).toBeDisabled();
    expect(document.getElementById("sm-plan")).toBeDisabled();
    expect(document.getElementById("sm-asset")).toBeDisabled();
    expect(screen.getByText(/Work orders already made stay as they are/)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("How often"), { target: { value: "MONTHLY" } });
    // The responsible person comes filled in; another is named here.
    await screen.findByRole("option", { name: "Meena" });
    expect(screen.getByLabelText("Responsible person")).toHaveValue("u1");
    fireEvent.change(screen.getByLabelText("Responsible person"), {
      target: { value: "user-1" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save Scheduled Maintenance" }));
    await waitFor(() => expect(updateMaintenanceSchedule).toHaveBeenCalled());
    const [, scheduleId, input] = vi.mocked(updateMaintenanceSchedule).mock.calls[0]!;
    expect(scheduleId).toBe("s1");
    expect(input).not.toHaveProperty("plan_id");
    expect(input).not.toHaveProperty("asset_id");
    expect(input).toMatchObject({
      frequency: "MONTHLY",
      responsible_user_id: "user-1",
      first_visit_date: "2026-04-01",
      items: [
        {
          product_id: "p1",
          description: "",
          hsn: "998719",
          unit: "job",
          base_price: 2000,
          margin: 10,
          gst_rate: 18,
          quantity: 2,
        },
      ],
    });
  });
});

describe("an AMC plan's panel", () => {
  it("lists the scheduled maintenance under it", async () => {
    renderRoute({ path: "/acme-motors/dms/services/amc-plans/m1", children: screens });

    const panel = await screen.findByRole("complementary", { name: "AMC/DLA/26-27/0001" });
    fireEvent.click(within(panel).getByRole("tab", { name: "Schedules" }));
    expect(await within(panel).findByRole("link", { name: "SM/DLA/26-27/0001" })).toBeInTheDocument();
    // Its cancelled one too, saying so where the next visit would be.
    expect(within(panel).getByRole("link", { name: "SM/DLA/26-27/0003" })).toBeInTheDocument();
    expect(within(panel).getByText("01 Jan 2027")).toBeInTheDocument();
    expect(within(panel).getByText("Cancelled")).toBeInTheDocument();
    // Another plan's schedule is not here.
    expect(within(panel).queryByText("SM/DLA/26-27/0002")).not.toBeInTheDocument();
  });
});


describe("a missed visit (2026-12-08)", () => {
  /** Today as the dialog reads it, the person's own day. */
  const today = () => {
    const d = new Date();
    const pad = (n: number) => String(n).padStart(2, "0");
    return `${String(d.getFullYear())}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  };

  async function visitsTab() {
    const panel = await screen.findByRole("complementary", { name: "SM/DLA/26-27/0001" });
    fireEvent.click(within(panel).getByRole("tab", { name: "Visits (4)" }));
    return panel;
  }

  it("Make it now: made for the day picked, today unless changed", async () => {
    renderRoute({ path: `${BASE}/s1`, children: screens });
    const panel = await visitsTab();
    fireEvent.click(within(panel).getByRole("button", { name: "Make it now" }));

    const dialog = await screen.findByRole("dialog", {
      name: "Make the visit of 01 Oct 2026 now",
    });
    expect(within(dialog).getByText(/in Meena's name/)).toBeInTheDocument();
    expect(within(dialog).getByText("The appointment is at 10:00 – 13:00, as the template says.")).toBeInTheDocument();
    const day = within(dialog).getByLabelText(/Visit on/);
    expect(day).toHaveValue(today());

    // Not a past day.
    fireEvent.change(day, { target: { value: "2020-01-01" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Make it now" }));
    expect(
      await within(dialog).findByText("Pick when the visit will happen: today or later."),
    ).toBeInTheDocument();
    expect(actOnMissedVisit).not.toHaveBeenCalled();

    fireEvent.change(day, { target: { value: today() } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Make it now" }));
    await waitFor(() => expect(actOnMissedVisit).toHaveBeenCalled());
    expect(vi.mocked(actOnMissedVisit).mock.calls[0]!.slice(1)).toEqual([
      "s1",
      { date: "2026-10-01", action: "make", on_date: today() },
    ]);
  });

  it("Skip needs a reason", async () => {
    renderRoute({ path: `${BASE}/s1`, children: screens });
    const panel = await visitsTab();
    fireEvent.click(within(panel).getByRole("button", { name: "Skip" }));

    const dialog = await screen.findByRole("dialog", { name: "Skip the visit of 01 Oct 2026" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Skip visit" }));
    expect(await within(dialog).findByText("Say why the visit is skipped.")).toBeInTheDocument();
    expect(actOnMissedVisit).not.toHaveBeenCalled();

    fireEvent.change(within(dialog).getByLabelText(/Reason/), {
      target: { value: "Plant shut" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Skip visit" }));
    await waitFor(() => expect(actOnMissedVisit).toHaveBeenCalled());
    expect(vi.mocked(actOnMissedVisit).mock.calls[0]!.slice(1)).toEqual([
      "s1",
      { date: "2026-10-01", action: "skip", reason: "Plant shut" },
    ]);
  });

  it("a skipped visit says why and can be taken back", async () => {
    const skipped = schedule({
      visits: [
        {
          date: "2026-10-01",
          made: false,
          missed: false,
          skipped: { reason: "Plant shut", by_name: "Meena", at: "2026-10-03T10:00:00Z" },
          work_order: null,
        },
      ],
    });
    vi.mocked(fetchMaintenanceSchedules).mockResolvedValueOnce([skipped]);
    renderRoute({ path: `${BASE}/s1`, children: screens });
    const panel = await screen.findByRole("complementary", { name: "SM/DLA/26-27/0001" });
    fireEvent.click(within(panel).getByRole("tab", { name: "Visits (1)" }));

    expect(within(panel).getByText("Skipped: Plant shut")).toBeInTheDocument();
    expect(within(panel).queryByRole("button", { name: "Make it now" })).not.toBeInTheDocument();
    fireEvent.click(within(panel).getByRole("button", { name: "Undo skip" }));
    await waitFor(() => expect(actOnMissedVisit).toHaveBeenCalled());
    expect(vi.mocked(actOnMissedVisit).mock.calls[0]!.slice(1)).toEqual([
      "s1",
      { date: "2026-10-01", action: "undo_skip" },
    ]);
  });

  it("a cancelled schedule's missed visit cannot be acted on", async () => {
    vi.mocked(fetchMaintenanceSchedules).mockResolvedValueOnce([
      schedule({ status: "CANCELLED", cancel_reason: "Asset moved" }),
    ]);
    renderRoute({ path: `${BASE}/s1`, children: screens });
    const panel = await visitsTab();
    expect(within(panel).getByRole("button", { name: "Make it now" })).toBeDisabled();
    expect(within(panel).getByRole("button", { name: "Skip" })).toBeDisabled();
  });
});
