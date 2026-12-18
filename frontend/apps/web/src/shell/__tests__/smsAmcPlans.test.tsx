/**
 * DMS -> Services -> AMC Plans -- THE CONTRACT ONLY (the owner, 2026-12-04;
 * split 2026-12-07): one maintenance contract per plan. Fifth under Services,
 * the list format (active and upcoming by default), the panel with Details,
 * Assets and History, Cancel / Restore on the ⋮ (Cancel asks why), and New /
 * Edit AMC Plan on their own page: the customer, then several of their assets
 * picked Zoho's way, the type, the tenure and start (the end worked out). The
 * interval, visits and what a visit does are Scheduled Maintenance's -- not
 * here any more.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as amcApi from "../../products/sms/services/amc-plans/api/amcPlans";
import {
  createAmcPlan,
  fetchAmcAssetChoices,
  setAmcPlanStatus,
  updateAmcPlan,
  type AmcPlan,
} from "../../products/sms/services/amc-plans/api/amcPlans";
import { tenureEnd, visitDates } from "../../products/sms/services/amc-plans/amcPlanWords";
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
    plan_type: { id: "t-comp", name: "Comprehensive", covers_parts: true, is_active: true },
    clauses: [
      { id: "k1", text: "Two preventive visits a year." },
      { id: "k2", text: "Response within 48 hours." },
    ],
    documents: [{ id: "d1", title: "Terms", url: "/media/terms.pdf", created_at: "2026-04-01T10:00:00Z" }],
    start_date: "2026-04-01",
    tenure_months: 12,
    end_date: "2027-03-31",
    notes: "Gate code 4411",
    status: "ACTIVE",
    state: "ACTIVE",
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
    plan_type: { id: "t-labour", name: "Non-Comprehensive", covers_parts: false, is_active: true },
    start_date: dayFromToday(10),
    end_date: dayFromToday(375),
    state: "UPCOMING",
  }),
  plan({
    id: "m3",
    amc_no: "AMC/DLA/25-26/0007",
    state: "EXPIRED",
    start_date: "2025-01-01",
    end_date: "2025-12-31",
  }),
];

vi.mock("../../products/sms/services/amc-plans/api/amcPlans", async (importOriginal) => ({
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
  fetchAmcTypeChoices: vi.fn(() =>
    Promise.resolve([
      {
        id: "t-comp",
        name: "Comprehensive",
        description: "",
        covers_parts: true,
        is_active: true,
        clauses: [{ id: "c1", text: "Parts included." }],
        documents: [],
        plan_count: 1,
        created_at: "",
        updated_at: "",
      },
      {
        id: "t-labour",
        name: "Non-Comprehensive",
        description: "Labour only",
        covers_parts: false,
        is_active: true,
        clauses: [
          { id: "c2", text: "Two visits a year." },
          { id: "c3", text: "Parts are charged." },
        ],
        documents: [],
        plan_count: 0,
        created_at: "",
        updated_at: "",
      },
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

const screens = [{ path: "sms/*", element: <SmsRoutes /> }];
const BASE = "/acme-motors/sms/services/amc-plans";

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

describe("the planned visits, worked out as the server does (kept for Scheduled Maintenance)", () => {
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

  it("opens one beside the list: the contract, its assets and history -- no visits", async () => {
    renderRoute({ path: `${BASE}/m1`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "AMC/DLA/26-27/0001" });
    expect(within(panel).getByText("Comprehensive")).toBeInTheDocument();
    expect(within(panel).getByText("1 year")).toBeInTheDocument();
    expect(within(panel).getByText("Labour and parts")).toBeInTheDocument();
    expect(within(panel).getByText("01 Apr 2026 – 31 Mar 2027")).toBeInTheDocument();
    // The split (2026-12-07): how often and the visits are Scheduled Maintenance's.
    expect(within(panel).queryByText("Service interval")).not.toBeInTheDocument();
    expect(within(panel).queryByRole("tab", { name: /Visits/ })).not.toBeInTheDocument();
    fireEvent.click(within(panel).getByRole("tab", { name: "Assets (2)" }));
    expect(within(panel).getByText("Narang RO – Hosur")).toBeInTheDocument();
    // Its own clauses and its type's documents (2026-12-07).
    fireEvent.click(within(panel).getByRole("tab", { name: "Clauses (2)" }));
    expect(within(panel).getByText("Response within 48 hours.")).toBeInTheDocument();
    fireEvent.click(within(panel).getByRole("tab", { name: "Documents (1)" }));
    expect(within(panel).getByRole("link", { name: "Terms" })).toHaveAttribute(
      "href",
      "/media/terms.pdf",
    );
    fireEvent.click(within(panel).getByRole("tab", { name: "History (1)" }));
    expect(within(panel).getByText("Made")).toBeInTheDocument();
  });

  it("cancels from the ⋮ only with a reason", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    const menu = await openMenu("AMC/DLA/26-27/0001");
    expect(within(menu).getByRole("menuitem", { name: "Delete" })).not.toHaveAttribute(
      "aria-disabled",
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

  it("picks the customer, then several assets, the tenure and start, and saves", async () => {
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

    // The organisation's own types (2026-12-07): picking one brings its clauses.
    const typeBox = screen.getByLabelText(/^AMC type/);
    await waitFor(() =>
      expect(within(typeBox).getByRole("option", { name: "Non-Comprehensive" })).toBeInTheDocument(),
    );
    fireEvent.change(typeBox, { target: { value: "t-labour" } });
    expect(screen.getByText("Labour only. Labour only")).toBeInTheDocument();
    expect(screen.getByLabelText("Clause 1")).toHaveValue("Two visits a year.");
    expect(screen.getByLabelText("Clause 2")).toHaveValue("Parts are charged.");
    // Changed for this customer only.
    fireEvent.change(screen.getByLabelText("Clause 2"), {
      target: { value: "Parts at 10% off." },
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
    // The contract only (the split, 2026-12-07): no interval, no items, no visits.
    expect(screen.queryByLabelText("Service interval")).not.toBeInTheDocument();
    expect(screen.queryByText("Each visit does")).not.toBeInTheDocument();
    expect(screen.queryByText("Planned visits")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Save AMC Plan" }));
    await waitFor(() => expect(createAmcPlan).toHaveBeenCalled());
    expect(vi.mocked(createAmcPlan).mock.calls[0]![1]).toEqual({
      customer_id: "c1",
      asset_ids: ["a1", "a2"],
      plan_type_id: "t-labour",
      clauses: ["Two visits a year.", "Parts at 10% off."],
      start_date: "2027-04-01",
      tenure_months: 12,
      notes: "",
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
    expect(screen.getByText("Choose the AMC type.")).toBeInTheDocument();
    expect(createAmcPlan).not.toHaveBeenCalled();
  });

  it("edits one: the customer is fixed and is not sent", async () => {
    renderRoute({ path: `${BASE}/m1/edit`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "Edit AMC/DLA/26-27/0001" });

    expect(screen.getByRole("combobox", { name: /^Customer/ })).toBeDisabled();
    fireEvent.change(screen.getByLabelText("AMC tenure"), { target: { value: "24" } });
    fireEvent.click(screen.getByRole("button", { name: "Save AMC Plan" }));

    await waitFor(() => expect(updateAmcPlan).toHaveBeenCalled());
    const [, planId, input] = vi.mocked(updateAmcPlan).mock.calls[0]!;
    expect(planId).toBe("m1");
    expect(input).not.toHaveProperty("customer_id");
    expect(input).toEqual({
      asset_ids: ["a1", "a2"],
      // Its type and its own clauses, unchanged.
      plan_type_id: "t-comp",
      clauses: ["Two preventive visits a year.", "Response within 48 hours."],
      start_date: "2026-04-01",
      tenure_months: 24,
      notes: "Gate code 4411",
    });
  });
});
