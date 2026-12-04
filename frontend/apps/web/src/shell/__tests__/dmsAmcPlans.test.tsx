/**
 * DMS -> Services -> AMC Plans (Zoho FSM's Scheduled Maintenance; the owner,
 * 2026-12-04): one maintenance contract per plan. Fifth under Services, the
 * list format (active and upcoming by default), the panel with Details,
 * Assets, Visits and History, Cancel / Restore on the ⋮ (Cancel asks why), and
 * New / Edit AMC Plan on their own page: the customer, then several of their
 * machines picked Zoho's way, the type, the period, the service interval, what
 * each visit does -- and the planned visits shown before saving.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as amcApi from "../../products/dms/services/amc-plans/api/amcPlans";
import {
  createAmcPlan,
  fetchAmcAssetChoices,
  setAmcPlanStatus,
  updateAmcPlan,
  type AmcPlan,
} from "../../products/dms/services/amc-plans/api/amcPlans";
import { tenureEnd, visitDates } from "../../products/dms/services/amc-plans/amcPlanWords";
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

/** `YYYY-MM-DD`, `days` from the person's today. */
function dayFromToday(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() + days);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${String(d.getFullYear())}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

function plan(overrides: Partial<AmcPlan>): AmcPlan {
  return {
    id: "m1",
    amc_no: "AMC/DLA/26-27/0001",
    customer: { id: "c1", name: "Narang Plastics" },
    party_name: "Narang Plastics",
    assets: [
      { id: "a1", name: "Narang RO – Peenya", serial_number: "RO1K-0042", item_name: "RO Plant" },
      { id: "a2", name: "Narang RO – Hosur", serial_number: "", item_name: "RO Plant" },
    ],
    amc_type: "COMPREHENSIVE",
    start_date: "2026-04-01",
    tenure_months: 12,
    end_date: "2027-03-31",
    frequency: "QUARTERLY",
    notes: "Gate code 4411",
    items: [{ id: "l1", product_id: "i1", item_name: "Quarterly service", description: "", quantity: 1 }],
    visits: [
      { id: "v1", visit_no: 1, due_date: "2026-04-01", status: "DONE" },
      { id: "v2", visit_no: 2, due_date: "2026-07-01", status: "DONE" },
      { id: "v3", visit_no: 3, due_date: "2026-10-01", status: "SKIPPED" },
      { id: "v4", visit_no: 4, due_date: "2027-01-01", status: "PLANNED" },
    ],
    status: "ACTIVE",
    state: "ACTIVE",
    next_visit: "2027-01-01",
    visits_done: 2,
    cancelled_at: null,
    cancel_reason: "",
    history: [{ at: "2026-04-01T10:00:00Z", by: "u1", by_name: "Meena", to: "ACTIVE" }],
    territory_id: "t1",
    created_by_name: "Meena",
    created_at: "2026-04-01T10:00:00Z",
    updated_at: "2026-04-01T10:00:00Z",
    ...overrides,
  };
}

const PLANS: AmcPlan[] = [
  plan({}),
  plan({
    id: "m2",
    amc_no: "AMC/DLA/26-27/0002",
    customer: { id: "c2", name: "Walk-in Ravi" },
    assets: [{ id: "a3", name: "Ravi's RO", serial_number: "", item_name: "RO Plant" }],
    amc_type: "NON_COMPREHENSIVE",
    start_date: dayFromToday(10),
    end_date: dayFromToday(375),
    state: "UPCOMING",
    next_visit: dayFromToday(10),
    visits: [],
    visits_done: 0,
  }),
  plan({
    id: "m3",
    amc_no: "AMC/DLA/25-26/0007",
    state: "EXPIRED",
    start_date: "2025-01-01",
    end_date: "2025-12-31",
    next_visit: null,
  }),
];

vi.mock("../../products/dms/services/amc-plans/api/amcPlans", async (importOriginal) => ({
  ...(await importOriginal<typeof amcApi>()),
  fetchAmcPlans: vi.fn(() => Promise.resolve(PLANS)),
  fetchAmcCustomerChoices: vi.fn(() =>
    Promise.resolve([{ id: "c1", name: "Narang Plastics", shipping_address: NO_ADDRESS }]),
  ),
  fetchAmcAssetChoices: vi.fn(() =>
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
      {
        id: "a2",
        name: "Narang RO – Hosur",
        serial_number: "",
        item_name: "RO Plant",
        customer: { id: "c1", name: "Narang Plastics" },
        contact: null,
        address: NO_ADDRESS,
      },
    ]),
  ),
  fetchAmcItemChoices: vi.fn(() =>
    Promise.resolve([
      { id: "i1", name: "Quarterly service", item_type: "SERVICE", hsn: "" },
      { id: "i2", name: "Filter cartridge", item_type: "GOODS", hsn: "" },
    ]),
  ),
  createAmcPlan: vi.fn(() => Promise.resolve({ ...PLANS[0]!, id: "m9" })),
  updateAmcPlan: vi.fn(() => Promise.resolve(PLANS[0])),
  setAmcPlanStatus: vi.fn(() => Promise.resolve(PLANS[0])),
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
const BASE = "/acme-motors/dms/services/amc-plans";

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

describe("the end date, worked out from the start and the tenure (2026-12-04)", () => {
  it("is the day before the same date that many months later", () => {
    expect(tenureEnd("2026-12-04", 12)).toBe("2027-12-03");
    expect(tenureEnd("2026-04-01", 3)).toBe("2026-06-30");
    expect(tenureEnd("2026-04-01", 60)).toBe("2031-03-31");
    // A date the short month lacks runs to that month's end.
    expect(tenureEnd("2026-01-31", 3)).toBe("2026-04-30");
    expect(tenureEnd("2028-02-29", 12)).toBe("2029-02-28");
    expect(tenureEnd("", 12)).toBe("");
  });
});

describe("the planned visits, worked out as the server does", () => {
  it("starts on the start date and counts each one from the start", () => {
    expect(visitDates("2026-04-01", "2027-03-31", "QUARTERLY")).toEqual([
      "2026-04-01",
      "2026-07-01",
      "2026-10-01",
      "2027-01-01",
    ]);
    expect(visitDates("2026-01-31", "2026-04-30", "MONTHLY")).toEqual([
      "2026-01-31",
      "2026-02-28",
      "2026-03-31",
      "2026-04-30",
    ]);
    expect(visitDates("2026-05-05", "2026-05-01", "YEARLY")).toEqual([]);
  });
});

describe("AMC Plans in the sidebar", () => {
  it("comes after Service Appointments under Services", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    const appointments = screen.getByRole("link", { name: "Service Appointments" });
    const plans = screen.getByRole("link", { name: "AMC Plans" });
    expect(appointments.compareDocumentPosition(plans) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
});

describe("the AMC Plans list", () => {
  it("shows active and upcoming ones by default; expired on its filter", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    expect(rows()).toEqual([
      expect.stringContaining("AMC/DLA/26-27/0001"),
      expect.stringContaining("AMC/DLA/26-27/0002"),
    ]);
    expect(screen.getByText("and 1 more")).toBeInTheDocument();
    const upcoming = within(screen.getByRole("table"))
      .getByRole("rowheader", { name: /0002/ })
      .closest("tr")!;
    expect(within(upcoming).getByText("Non-Comprehensive")).toBeInTheDocument();
    expect(within(upcoming).getByText("Upcoming")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "EXPIRED" } });
    expect(rows()).toEqual([expect.stringContaining("AMC/DLA/25-26/0007")]);
  });

  it("opens one beside the list with its assets, visits and history", async () => {
    renderRoute({ path: `${BASE}/m1`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "AMC/DLA/26-27/0001" });
    expect(within(panel).getByText("Comprehensive")).toBeInTheDocument();
    expect(within(panel).getByText("Quarterly")).toBeInTheDocument();
    expect(within(panel).getByText("2 of 4")).toBeInTheDocument();
    expect(within(panel).getByText("Quarterly service")).toBeInTheDocument();
    fireEvent.click(within(panel).getByRole("tab", { name: "Assets (2)" }));
    expect(within(panel).getByText("Narang RO – Hosur")).toBeInTheDocument();
    fireEvent.click(within(panel).getByRole("tab", { name: "Visits (4)" }));
    expect(within(panel).getAllByText("Done")).toHaveLength(2);
    expect(within(panel).getByText("Skipped")).toBeInTheDocument();
    expect(within(panel).getByText("Planned")).toBeInTheDocument();
    fireEvent.click(within(panel).getByRole("tab", { name: "History (1)" }));
    expect(within(panel).getByText("Made")).toBeInTheDocument();
  });

  it("cancels from the ⋮ only with a reason; a plan with a visit done is not deleted", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    const menu = await openMenu("AMC/DLA/26-27/0001");
    expect(within(menu).getByRole("menuitem", { name: "Delete" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    fireEvent.click(within(menu).getByRole("menuitem", { name: "Cancel plan" }));
    const dialog = await screen.findByRole("dialog", { name: "Cancel AMC/DLA/26-27/0001" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel plan" }));
    expect(await within(dialog).findByText("Say why the AMC plan is cancelled.")).toBeInTheDocument();
    expect(setAmcPlanStatus).not.toHaveBeenCalled();
    fireEvent.change(within(dialog).getByLabelText(/Reason/), {
      target: { value: "Customer did not renew" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel plan" }));
    await waitFor(() => expect(setAmcPlanStatus).toHaveBeenCalled());
    expect(vi.mocked(setAmcPlanStatus).mock.calls[0]!.slice(1)).toEqual([
      "m1",
      "CANCELLED",
      "Customer did not renew",
    ]);
  });
});

describe("New / Edit AMC Plan", () => {
  /** Opens the picker of that input and answers its own list (another may still be open). */
  async function listOf(inputId: string) {
    const input = document.getElementById(inputId)!;
    fireEvent.focus(input);
    await waitFor(() => expect(input).toHaveAttribute("aria-expanded", "true"));
    return within(document.getElementById(input.getAttribute("aria-controls")!)!);
  }

  it("picks the customer, then several assets, shows the visits and saves", async () => {
    const { router } = renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New AMC Plan" });

    // Machines wait for the customer.
    expect(document.getElementById("amc-assets")).toBeDisabled();
    fireEvent.focus(screen.getByRole("combobox", { name: /^Customer/ }));
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Narang Plastics/ }));
    await waitFor(() => expect(document.getElementById("amc-assets")).toBeEnabled());
    expect(vi.mocked(fetchAmcAssetChoices).mock.calls[0]![1]).toBe("c1");

    const list = await listOf("amc-assets");
    fireEvent.mouseDown(await list.findByRole("option", { name: /Narang RO – Peenya/ }));
    fireEvent.mouseDown(list.getByRole("option", { name: /Narang RO – Hosur/ }));
    expect(screen.getByRole("button", { name: "Remove Narang RO – Peenya" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Remove Narang RO – Hosur" })).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("AMC type"), {
      target: { value: "NON_COMPREHENSIVE" },
    });
    // The end date is shown, never typed: start + tenure (1 year unless changed).
    const end = screen.getByLabelText("End date");
    expect(end).toHaveAttribute("readonly");
    expect(screen.getByLabelText("AMC tenure")).toHaveValue("12");
    fireEvent.change(screen.getByLabelText(/^Start date/), { target: { value: "2027-04-01" } });
    expect(end).toHaveValue("31 Mar 2028");
    fireEvent.change(screen.getByLabelText("AMC tenure"), { target: { value: "6" } });
    expect(end).toHaveValue("30 Sep 2027");
    fireEvent.change(screen.getByLabelText("AMC tenure"), { target: { value: "12" } });
    fireEvent.change(screen.getByLabelText("Service interval"), {
      target: { value: "HALF_YEARLY" },
    });
    // The visits, before saving: the first on the start date, then every six months.
    const visits = screen.getByRole("list", { name: "Planned visit dates" });
    expect(within(visits).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "1. 01 Apr 2027",
      "2. 01 Oct 2027",
    ]);

    const items = await listOf("amc-items");
    fireEvent.mouseDown(await items.findByRole("option", { name: /Quarterly service/ }));

    fireEvent.click(screen.getByRole("button", { name: "Save AMC Plan" }));
    await waitFor(() => expect(createAmcPlan).toHaveBeenCalled());
    expect(vi.mocked(createAmcPlan).mock.calls[0]![1]).toEqual({
      customer_id: "c1",
      asset_ids: ["a1", "a2"],
      amc_type: "NON_COMPREHENSIVE",
      start_date: "2027-04-01",
      tenure_months: 12,
      frequency: "HALF_YEARLY",
      notes: "",
      items: [{ product_id: "i1", quantity: 1 }],
    });
    await waitFor(() => expect(router.state.location.pathname).toBe(`${BASE}/m9`));
  });

  it("needs the customer, an asset and a whole period", async () => {
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New AMC Plan" });

    fireEvent.click(screen.getByRole("button", { name: "Save AMC Plan" }));
    expect(await screen.findByText("Choose the customer the AMC is with.")).toBeInTheDocument();
    expect(screen.getByText("Pick the assets the AMC covers (at least one).")).toBeInTheDocument();
    expect(screen.getByText("Give the AMC's start date.")).toBeInTheDocument();
    expect(createAmcPlan).not.toHaveBeenCalled();
  });

  it("edits one: the customer is fixed and is not sent", async () => {
    renderRoute({ path: `${BASE}/m1/edit`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "Edit AMC/DLA/26-27/0001" });

    expect(screen.getByRole("combobox", { name: /^Customer/ })).toBeDisabled();
    expect(screen.getByText(/Visits already done or skipped stay as they are/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Service interval"), { target: { value: "YEARLY" } });
    fireEvent.click(screen.getByRole("button", { name: "Save AMC Plan" }));

    await waitFor(() => expect(updateAmcPlan).toHaveBeenCalled());
    const [, planId, input] = vi.mocked(updateAmcPlan).mock.calls[0]!;
    expect(planId).toBe("m1");
    expect(input).not.toHaveProperty("customer_id");
    expect(input).toMatchObject({
      asset_ids: ["a1", "a2"],
      frequency: "YEARLY",
      items: [{ product_id: "i1", quantity: 1 }],
    });
  });
});
