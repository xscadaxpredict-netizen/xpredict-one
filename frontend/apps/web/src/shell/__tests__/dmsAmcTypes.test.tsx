/**
 * DMS settings -> Masters -> AMC TYPES (the owner, 2026-12-07: "what if users
 * want a new type with defined clauses and documents?"). Second under Masters,
 * the list format (Active by default), Delete greyed while a plan is on a type,
 * the panel with Details, Clauses and Documents (Add document needs a file),
 * and New / Edit AMC Type on their own page with an ordered clauses editor.
 *
 * FILED AT A TERRITORY, THE ORGANISATION'S SHARED OR NOT (R4, 2026-12-19): a
 * Territory column and a "Shared" tag; New's Territory field; "Shared with every
 * territory" on an organisation type only, ticked by default; from a territory
 * a shared type is listed but its ⋮ and documents are greyed.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as typesApi from "../../products/dms/settings/amc-types/amcTypes";
import {
  createAmcType,
  fetchAmcTypePlaces,
  fetchAmcTypes,
  updateAmcType,
  uploadAmcTypeDocument,
  type AmcTypeRecord,
} from "../../products/dms/settings/amc-types/amcTypes";
import DmsSettingsRoutes from "../../products/dms/app-settings/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

function amcType(overrides: Partial<AmcTypeRecord>): AmcTypeRecord {
  return {
    id: "t1",
    territory_id: "root",
    territory_name: "Acme Motors",
    editable: true,
    shared: true,
    name: "Comprehensive",
    description: "Labour and parts are part of the contract.",
    covers_parts: true,
    is_active: true,
    clauses: [
      { id: "c1", text: "Two preventive visits a year." },
      { id: "c2", text: "Response within 48 hours." },
    ],
    documents: [
      { id: "d1", title: "Terms", url: "/media/terms.pdf", created_at: "2026-12-07T10:00:00Z" },
    ],
    plan_count: 1,
    sales_count: 0,
    created_at: "2026-12-07T10:00:00Z",
    updated_at: "2026-12-07T10:00:00Z",
    ...overrides,
  };
}

const TYPES: AmcTypeRecord[] = [
  amcType({}),
  amcType({
    id: "t2",
    name: "Gold",
    description: "",
    clauses: [],
    documents: [],
    plan_count: 0,
    shared: false,
  }),
  amcType({ id: "t3", name: "Old silver", is_active: false, plan_count: 0 }),
  // Shared by the organisation, seen from a territory: offered, not theirs to change.
  amcType({
    id: "t4",
    name: "Shared gold",
    editable: false,
    plan_count: 0,
  }),
];

vi.mock("../../products/dms/settings/amc-types/amcTypes", async (importOriginal) => ({
  ...(await importOriginal<typeof typesApi>()),
  fetchAmcTypes: vi.fn(() => Promise.resolve(TYPES)),
  fetchAmcTypePlaces: vi.fn(() =>
    Promise.resolve([
      { id: "root", name: "Acme Motors", kind: "organisation", depth: 1 },
      { id: "north", name: "North", kind: "dealer", depth: 2 },
    ]),
  ),
  createAmcType: vi.fn(() => Promise.resolve({ ...TYPES[1]!, id: "t9" })),
  updateAmcType: vi.fn(() => Promise.resolve(TYPES[0])),
  uploadAmcTypeDocument: vi.fn(() => Promise.resolve(TYPES[0])),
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

const screens = [
  { path: "dms/settings/*", element: <DmsSettingsRoutes /> },
  { path: "dms/*", element: <p>DMS home</p> },
];
const BASE = "/acme-motors/dms/settings/amc-types";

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

describe("AMC Types under Masters", () => {
  it("comes after Bank Accounts", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");
    const banks = screen.getByRole("link", { name: "Bank Accounts" });
    const types = screen.getByRole("link", { name: "AMC Types" });
    expect(banks.compareDocumentPosition(types) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
});

describe("the AMC Types list", () => {
  it("shows active types by default; inactive ones on their filter", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");
    expect(rows()).toEqual([
      expect.stringContaining("Comprehensive"),
      expect.stringContaining("Gold"),
      expect.stringContaining("Shared gold"),
    ]);
    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "inactive" } });
    expect(rows()).toEqual([expect.stringContaining("Old silver")]);
  });

  it("greys Delete while a plan is on the type; makes one inactive", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    const inUse = await openMenu("Comprehensive");
    expect(within(inUse).getByRole("menuitem", { name: "Delete" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    fireEvent.click(within(inUse).getByRole("menuitem", { name: "Make inactive" }));
    await waitFor(() => expect(updateAmcType).toHaveBeenCalled());
    expect(vi.mocked(updateAmcType).mock.calls[0]!.slice(1)).toEqual([
      "t1",
      { is_active: false },
    ]);

    const unused = await openMenu("Gold");
    expect(within(unused).getByRole("menuitem", { name: "Delete" })).not.toHaveAttribute(
      "aria-disabled",
    );
  });

  it("greys Delete while only a quote or sales order is on the type (2026-12-19)", async () => {
    vi.mocked(fetchAmcTypes).mockResolvedValueOnce([
      amcType({ name: "Sliver", plan_count: 0, sales_count: 2 }),
    ]);
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");
    const menu = await openMenu("Sliver");
    expect(within(menu).getByRole("menuitem", { name: "Delete" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
  });

  it("greys a shared type seen from a territory, and says why (R4)", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");
    const row = screen.getByRole("rowheader", { name: /Shared gold/ }).closest("tr")!;
    expect(within(row).getByText("Shared")).toBeInTheDocument();
    const own = screen.getByRole("rowheader", { name: /^Gold/ });
    expect(within(own).queryByText("Shared")).not.toBeInTheDocument();

    const menu = await openMenu("Shared gold");
    for (const name of ["Edit", "Make inactive", "Delete"]) {
      expect(within(menu).getByRole("menuitem", { name })).toHaveAttribute("aria-disabled", "true");
    }
    expect(
      within(menu).getByText("Shared by the organisation: you can use it, not change it."),
    ).toBeInTheDocument();
  });

  it("keeps the documents of a shared type read only", async () => {
    renderRoute({ path: `${BASE}/t4`, children: screens });
    const panel = await screen.findByRole("complementary", { name: "Shared gold" });
    expect(within(panel).getByText("AMC quotes, sales orders and plans at every territory")).toBeInTheDocument();
    fireEvent.click(within(panel).getByRole("tab", { name: "Documents (1)" }));
    expect(within(panel).getByRole("button", { name: "+ Add document" })).toBeDisabled();
    expect(within(panel).getByRole("button", { name: "Remove Terms" })).toBeDisabled();
  });

  it("opens one beside the list: details, clauses in order, documents", async () => {
    renderRoute({ path: `${BASE}/t1`, children: screens });
    const panel = await screen.findByRole("complementary", { name: "Comprehensive" });
    expect(within(panel).getByText("Labour and parts")).toBeInTheDocument();

    fireEvent.click(within(panel).getByRole("tab", { name: "Clauses (2)" }));
    const clauses = within(panel).getByRole("list", { name: "Clauses" });
    expect(within(clauses).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "Two preventive visits a year.",
      "Response within 48 hours.",
    ]);

    fireEvent.click(within(panel).getByRole("tab", { name: "Documents (1)" }));
    expect(within(panel).getByRole("link", { name: "Terms" })).toHaveAttribute(
      "href",
      "/media/terms.pdf",
    );
    fireEvent.click(within(panel).getByRole("button", { name: "+ Add document" }));
    const dialog = await screen.findByRole("dialog", { name: "Add a document to Comprehensive" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Upload" }));
    expect(await within(dialog).findByText("Choose the file to upload.")).toBeInTheDocument();
    expect(uploadAmcTypeDocument).not.toHaveBeenCalled();

    const file = new File(["%PDF"], "rate-card.pdf", { type: "application/pdf" });
    fireEvent.change(within(dialog).getByLabelText(/^File/), { target: { files: [file] } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Upload" }));
    await waitFor(() => expect(uploadAmcTypeDocument).toHaveBeenCalled());
    expect(vi.mocked(uploadAmcTypeDocument).mock.calls[0]!.slice(1)).toEqual([
      "t1",
      file,
      "",
    ]);
  });
});

describe("New / Edit AMC Type", () => {
  it("names it, says what it covers, and orders its clauses", async () => {
    const { router } = renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New AMC Type" });

    fireEvent.click(screen.getByRole("button", { name: "Save AMC Type" }));
    expect(await screen.findByText("Give the AMC type a name.")).toBeInTheDocument();
    expect(createAmcType).not.toHaveBeenCalled();

    // Where it is filed: the person's own place first (the owner's: the
    // organisation, where it is shared unless unticked); a dealer's is its own.
    const territory = await screen.findByRole("option", { name: "Acme Motors (Organisation)" });
    expect(territory).toHaveProperty("selected", true);
    expect(fetchAmcTypePlaces).toHaveBeenCalled();
    const shared = () => screen.queryByRole("checkbox", { name: "Shared with every territory" });
    expect(shared()).toBeChecked();
    fireEvent.change(screen.getByLabelText(/^Territory/), { target: { value: "north" } });
    expect(shared()).not.toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/^Name/), { target: { value: "Gold" } });
    fireEvent.change(screen.getByLabelText("Covers"), { target: { value: "no" } });
    fireEvent.click(screen.getByRole("button", { name: "+ Add clause" }));
    fireEvent.change(screen.getByLabelText("Clause 1"), { target: { value: "Response in 48 hours." } });
    fireEvent.click(screen.getByRole("button", { name: "+ Add clause" }));
    fireEvent.change(screen.getByLabelText("Clause 2"), { target: { value: "Two visits a year." } });
    fireEvent.click(screen.getByRole("button", { name: "+ Add clause" }));
    // The second moves up; the empty third is dropped on save.
    fireEvent.click(screen.getByRole("button", { name: "Move clause 2 up" }));
    expect(screen.getByLabelText("Clause 1")).toHaveValue("Two visits a year.");

    fireEvent.click(screen.getByRole("button", { name: "Save AMC Type" }));
    await waitFor(() => expect(createAmcType).toHaveBeenCalled());
    expect(vi.mocked(createAmcType).mock.calls[0]![1]).toEqual({
      territory_id: "north",
      name: "Gold",
      description: "",
      covers_parts: false,
      clauses: ["Two visits a year.", "Response in 48 hours."],
    });
    await waitFor(() => expect(router.state.location.pathname).toBe(`${BASE}/t9`));
  });

  it("edits one: its clauses come filled in and a removed one goes", async () => {
    renderRoute({ path: `${BASE}/t1/edit`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "Edit Comprehensive" });
    // The territory is shown, never changed -- and never sent.
    expect(screen.getByLabelText("Territory")).toHaveValue("Acme Motors");
    expect(fetchAmcTypePlaces).not.toHaveBeenCalled();
    expect(screen.getByLabelText("Clause 2")).toHaveValue("Response within 48 hours.");
    fireEvent.click(screen.getByRole("button", { name: "Remove clause 1" }));
    fireEvent.click(screen.getByRole("button", { name: "Save AMC Type" }));
    await waitFor(() => expect(updateAmcType).toHaveBeenCalled());
    const [, typeId, input] = vi.mocked(updateAmcType).mock.calls[0]!;
    expect(typeId).toBe("t1");
    expect(input).toMatchObject({ clauses: ["Response within 48 hours."], covers_parts: true });
    expect(input).not.toHaveProperty("territory_id");
  });

  it("stops sharing an organisation type from its Edit page (R4)", async () => {
    renderRoute({ path: `${BASE}/t1/edit`, children: screens });
    const shared = await screen.findByRole("checkbox", { name: "Shared with every territory" });
    expect(shared).toBeChecked();
    fireEvent.click(shared);
    fireEvent.click(screen.getByRole("button", { name: "Save AMC Type" }));
    await waitFor(() => expect(updateAmcType).toHaveBeenCalled());
    expect(vi.mocked(updateAmcType).mock.calls[0]![2]).toMatchObject({ shared: false });
  });

  it("will not edit a shared type from a territory", async () => {
    renderRoute({ path: `${BASE}/t4/edit`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "Edit Shared gold" });
    expect(
      screen.getByText("Shared by the organisation: you can use it, not change it."),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save AMC Type" })).toBeDisabled();
  });
});
