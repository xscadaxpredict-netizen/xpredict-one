/**
 * The Admin panel's Security & Controls -> Territory Management (the owner,
 * 2026-11-24; moved from DMS settings in T2b, 2026-12-14): the organisation's
 * territory tree as a chart, a box's side panel, New Territory and Edit on
 * their own page, Close and Reopen; apps per territory and the People tab per
 * app (T3b, 2026-12-14).
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { ApiError } from "@xpredict/api-client";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import {
  assignPeople,
  createTerritory,
  deleteTerritory,
  fetchDeletePreview,
  fetchTerritories,
  fetchTerritoryPeople,
  removePerson,
  setCanSee,
  setTerritoryStatus,
  switchOffApp,
  switchOnApp,
  updateTerritory,
  fetchTerritoryCandidates,
  type Territory as DmsTerritory,
  type TerritoryPerson,
} from "../../../../../packages/api-client/src/territories/api";
import type * as territoriesApi from "../../../../../packages/api-client/src/territories/api";
import AdminRoutes from "../admin/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import type * as applicationsApi from "../admin/api/applications";
import { fetchRoles } from "../admin/api/roles";
import type * as rolesApi from "../admin/api/roles";
import { me, ownerMembership, roleCatalogue } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

// The rules (kinds, what may sit under what) are real; only the calls are mocked.
// The package's own file: its hooks call it directly, so the mock must be there.
vi.mock("../../../../../packages/api-client/src/territories/api", async (importOriginal) => ({
  ...(await importOriginal<typeof territoriesApi>()),
  fetchTerritories: vi.fn(),
  createTerritory: vi.fn(),
  updateTerritory: vi.fn(),
  setTerritoryStatus: vi.fn(),
  fetchTerritoryPeople: vi.fn(),
  assignPeople: vi.fn(),
  removePerson: vi.fn(),
  setCanSee: vi.fn(),
  fetchDeletePreview: vi.fn(),
  deleteTerritory: vi.fn(),
  // Assign users lists the app's holders not placed here yet.
  fetchTerritoryCandidates: vi.fn(),
  switchOnApp: vi.fn(),
  switchOffApp: vi.fn(),
}));

// Assign users gives apps (2026-12-22): its roles and positions.
vi.mock("../admin/api/roles", async (importOriginal) => ({
  ...(await importOriginal<typeof rolesApi>()),
  fetchRoles: vi.fn(),
}));
vi.mock("../admin/api/applications", async (importOriginal) => ({
  ...(await importOriginal<typeof applicationsApi>()),
  fetchApplicationPositions: vi.fn(() =>
    Promise.resolve([{ id: "p-tech", name: "Technician", reports_to: "Owner" }]),
  ),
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

const mockFetchMe = vi.mocked(fetchMe);
const mockFetchRoles = vi.mocked(fetchRoles);
const mockFetchTerritories = vi.mocked(fetchTerritories);
const mockCreateTerritory = vi.mocked(createTerritory);
const mockUpdateTerritory = vi.mocked(updateTerritory);
const mockSetTerritoryStatus = vi.mocked(setTerritoryStatus);
const mockFetchPeople = vi.mocked(fetchTerritoryPeople);
const mockAssignPeople = vi.mocked(assignPeople);
const mockRemovePerson = vi.mocked(removePerson);
const mockSetCanSee = vi.mocked(setCanSee);
const mockFetchCandidates = vi.mocked(fetchTerritoryCandidates);
const mockSwitchOn = vi.mocked(switchOnApp);
const mockSwitchOff = vi.mocked(switchOffApp);
const mockFetchDeletePreview = vi.mocked(fetchDeletePreview);
const mockDeleteTerritory = vi.mocked(deleteTerritory);

const GSTIN = "27AAPFU0939F1ZV";
const GSTIN_PAN = "AAPFU0939F";

/** The owner as `/me` really sends them: every DMS permission by rule (C72). */
function realOwner() {
  const owner = ownerMembership();
  return {
    ...owner,
    apps: owner.apps.map((app) =>
      app.key === "admin"
        ? {
            ...app,
            permissions: [
              ...app.permissions,
              "admin.territory.view",
              "admin.territory.create",
              "admin.territory.update",
              "admin.territory.set_status",
              "admin.territory.delete",
              "admin.territory.assign_people",
            ],
          }
        : app.key === "dms"
          ? { ...app, permissions: [...app.permissions, "dms.user.view", "dms.user.update"] }
          : app,
    ),
  };
}

function box(overrides: Partial<DmsTerritory>): DmsTerritory {
  return {
    id: "x",
    kind: "dealer",
    name: "",
    parent_id: "root",
    is_root: false,
    status: "active",
    code: null,
    gstin: "",
    pan: "",
    contact_person: "",
    email: "",
    phone: "",
    city: "",
    state: "",
    postal_code: "",
    people_count: 0,
    apps: [{ code: "dms", name: "DMS" }],
    // Every territory here is on the map (the geography tree, 2026-12-22).
    location: { id: "loc-1", name: "Test Location" },
    ...overrides,
  };
}

/** The same tree with one box's apps changed (T3). */
function treeWith(id: string, apps: DmsTerritory["apps"]): DmsTerritory[] {
  return TREE.map((territory) => (territory.id === id ? { ...territory, apps } : territory));
}

/**
 * In tree order, as the server sends it. No regions since 2026-12-22: North
 * and South are dealers, Delhi and Jaipur their branches, Noida a warehouse.
 */
const TREE: DmsTerritory[] = [
  box({
    id: "root",
    kind: "organisation",
    name: "Acme Motors",
    parent_id: null,
    is_root: true,
    // The organisation runs every app it subscribes to (T3), and the Admin
    // panel (TB1), which its territories may switch on.
    apps: [
      { code: "admin", name: "Admin panel" },
      { code: "crm", name: "CRM" },
      { code: "dms", name: "DMS" },
    ],
  }),
  box({ id: "north", name: "North", people_count: 1 }),
  box({
    id: "delhi",
    kind: "branch",
    name: "Delhi Motors",
    parent_id: "north",
    code: "DLM",
    gstin: GSTIN,
    pan: GSTIN_PAN,
    city: "New Delhi",
    people_count: 3,
  }),
  box({ id: "noida", kind: "warehouse", name: "Noida", parent_id: "delhi", people_count: 2 }),
  box({
    id: "jaipur",
    kind: "branch",
    name: "Jaipur Motors",
    parent_id: "north",
    status: "disabled",
  }),
  box({ id: "south", name: "South" }),
];

const screens = [{ path: "admin/*", element: <AdminRoutes /> }];
const PAGE = "/acme-motors/admin/territories";

beforeEach(() => {
  mockFetchMe.mockReset();
  mockFetchTerritories.mockReset();
  mockCreateTerritory.mockReset();
  mockUpdateTerritory.mockReset();
  mockSetTerritoryStatus.mockReset();
  window.localStorage.clear();
  useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
  mockFetchMe.mockResolvedValue(me({ memberships: [realOwner()] }));
  mockFetchTerritories.mockResolvedValue(TREE);
  mockFetchRoles.mockResolvedValue(roleCatalogue());
  mockFetchPeople.mockReset();
  mockAssignPeople.mockReset();
  mockRemovePerson.mockReset();
  mockFetchCandidates.mockReset();
  mockSwitchOn.mockReset();
  mockSwitchOff.mockReset();
});

/** A box: its accessible name starts with its kind, which the fold button's does not. */
function boxPattern(name: string) {
  return new RegExp(`^(Organisation|Dealer|Branch|Warehouse) ${name}`);
}

function boxNamed(name: string) {
  return screen.getByRole("button", { name: boxPattern(name) });
}

async function showTree(path = PAGE) {
  const rendered = renderRoute({ path, children: screens });
  await screen.findByRole("button", { name: boxPattern("Delhi Motors") });
  return rendered;
}

describe("the tree", () => {
  it("draws the organisation at the top and every box with its kind and counts", async () => {
    await showTree();

    expect(screen.getByRole("heading", { name: "Territory Management" })).toBeInTheDocument();
    expect(boxNamed("Acme Motors")).toHaveTextContent("Organisation");
    expect(boxNamed("Acme Motors")).toHaveTextContent("5 below · 6 people");
    expect(boxNamed("North")).toHaveTextContent("Dealer");
    expect(boxNamed("North")).toHaveTextContent("3 below · 6 people");
    expect(boxNamed("Delhi Motors")).toHaveTextContent("1 below · 5 people");
    expect(boxNamed("Noida")).toHaveTextContent("2 people");
    // Not counting the organisation itself.
    expect(screen.getByText("5 territories")).toBeInTheDocument();
  });

  it("shows a closed territory as closed", async () => {
    await showTree();

    expect(boxNamed("Jaipur Motors")).toHaveTextContent("Closed");
    expect(boxNamed("Jaipur Motors")).toHaveAttribute("data-closed");
    expect(boxNamed("Delhi Motors")).not.toHaveAttribute("data-closed");
  });

  it("folds and unfolds what is under a box", async () => {
    await showTree();

    fireEvent.click(screen.getByRole("button", { name: "Fold North" }));
    expect(screen.queryByRole("button", { name: boxPattern("Delhi Motors") })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Unfold North" })).toHaveAttribute(
      "aria-expanded",
      "false",
    );

    fireEvent.click(screen.getByRole("button", { name: "Unfold North" }));
    expect(boxNamed("Delhi Motors")).toBeInTheDocument();
  });

  it("collapses to the first level, and expands everything again", async () => {
    await showTree();

    fireEvent.click(screen.getByRole("button", { name: "Collapse all" }));
    expect(boxNamed("North")).toBeInTheDocument();
    expect(boxNamed("South")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: boxPattern("Delhi Motors") })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Expand all" }));
    expect(boxNamed("Noida")).toBeInTheDocument();
  });

  it("is searched from the topbar, opening whatever hides a match", async () => {
    await showTree();
    fireEvent.click(screen.getByRole("button", { name: "Collapse all" }));

    fireEvent.change(screen.getByPlaceholderText("Search territories"), {
      target: { value: "noida" },
    });

    expect(boxNamed("Noida")).toHaveAttribute("data-match");
    expect(boxNamed("Delhi Motors")).not.toHaveAttribute("data-match");
    expect(screen.getByText("1 match")).toBeInTheDocument();
  });
});

describe("a box's panel", () => {
  it("opens beside the tree at the box's own address, with its Basic Info", async () => {
    const { router } = await showTree();

    fireEvent.click(boxNamed("Delhi Motors"));

    await waitFor(() => expect(router.state.location.pathname).toBe(`${PAGE}/delhi`));
    const panel = await screen.findByRole("complementary", { name: "Delhi Motors" });
    expect(within(panel).getByText("Branch · in North")).toBeInTheDocument();
    expect(within(panel).getByText(GSTIN)).toBeInTheDocument();
    expect(within(panel).getByText("DLM")).toBeInTheDocument();
    expect(within(panel).getByText("New Delhi")).toBeInTheDocument();
    expect(within(panel).getByText("2 more in the territory under it.")).toBeInTheDocument();
    expect(boxNamed("Delhi Motors")).toHaveAttribute("aria-current", "true");
  });

  it("offers only its code on the organisation itself", async () => {
    await showTree(`${PAGE}/root`);

    fireEvent.keyDown(screen.getByRole("button", { name: "More actions for Acme Motors" }), {
      key: "Enter",
    });
    const menu = await screen.findByRole("menu");

    // Its code is all that changes (2026-11-26): numbers filed there carry it.
    expect(within(menu).getByRole("menuitem", { name: "Edit code" })).not.toHaveAttribute(
      "aria-disabled",
    );
    expect(within(menu).queryByRole("menuitem", { name: "Edit" })).not.toBeInTheDocument();
    expect(within(menu).getByRole("menuitem", { name: "Close" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
  });

  it("closes a territory after asking", async () => {
    mockSetTerritoryStatus.mockResolvedValue({ ...TREE[1]!, status: "disabled" });
    await showTree(`${PAGE}/north`);

    fireEvent.keyDown(screen.getByRole("button", { name: "More actions for North" }), {
      key: "Enter",
    });
    fireEvent.click(
      within(await screen.findByRole("menu")).getByRole("menuitem", { name: "Close" }),
    );
    const dialog = await screen.findByRole("dialog", { name: "Close North?" });
    expect(mockSetTerritoryStatus).not.toHaveBeenCalled();

    fireEvent.click(within(dialog).getByRole("button", { name: "Close" }));

    await waitFor(() =>
      expect(mockSetTerritoryStatus).toHaveBeenCalledWith("acme-motors", "north", "close"),
    );
  });

  it("reopens a closed territory straight away", async () => {
    mockSetTerritoryStatus.mockResolvedValue({ ...TREE[4]!, status: "active" });
    await showTree(`${PAGE}/jaipur`);

    fireEvent.keyDown(screen.getByRole("button", { name: "More actions for Jaipur Motors" }), {
      key: "Enter",
    });
    fireEvent.click(
      within(await screen.findByRole("menu")).getByRole("menuitem", { name: "Reopen" }),
    );

    await waitFor(() =>
      expect(mockSetTerritoryStatus).toHaveBeenCalledWith("acme-motors", "jaipur", "reopen"),
    );
  });

  it("goes to the Edit page from the ⋮", async () => {
    const { router } = await showTree(`${PAGE}/delhi`);

    fireEvent.keyDown(screen.getByRole("button", { name: "More actions for Delhi Motors" }), {
      key: "Enter",
    });
    fireEvent.click(within(await screen.findByRole("menu")).getByRole("menuitem", { name: "Edit" }));

    await waitFor(() => expect(router.state.location.pathname).toBe(`${PAGE}/delhi/edit`));
    expect(await screen.findByRole("heading", { name: "Edit territory" })).toBeInTheDocument();
  });
});

describe("New Territory", () => {
  async function openNew() {
    const rendered = renderRoute({ path: `${PAGE}/new`, children: screens });
    await screen.findByRole("heading", { name: "New Territory" });
    await screen.findByRole("option", { name: /Acme Motors/ });
    return rendered;
  }

  function parentOptions() {
    return within(screen.getByLabelText(/Parent territory/))
      .getAllByRole("option")
      .map((option) => option.textContent);
  }

  it("offers only the places the kind may sit", async () => {
    await openNew();

    // A dealer: the organisation only (no regions since 2026-12-22).
    expect(parentOptions()).toEqual(["Acme Motors (Organisation)"]);

    fireEvent.change(screen.getByLabelText(/Kind/), { target: { value: "branch" } });

    // A branch: inside a dealer only.
    expect(parentOptions()).toEqual(["North (Dealer)", "South (Dealer)"]);

    fireEvent.change(screen.getByLabelText(/Kind/), { target: { value: "warehouse" } });

    // A warehouse: the organisation, a dealer or a branch -- the closed one says so.
    expect(parentOptions()).toEqual([
      "Acme Motors (Organisation)",
      "North (Dealer)",
      "Delhi Motors (Branch)",
      "Jaipur Motors (Branch, closed)",
      "South (Dealer)",
    ]);
  });

  it("takes the PAN from the GSTIN", async () => {
    await openNew();

    fireEvent.change(screen.getByLabelText(/GSTIN/), { target: { value: GSTIN.toLowerCase() } });

    expect(screen.getByLabelText(/PAN/)).toHaveValue(GSTIN_PAN);
  });

  it("will not send a dealer with no GSTIN", async () => {
    await openNew();
    fireEvent.change(screen.getByLabelText(/Name/), { target: { value: "Chandigarh Auto" } });

    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findByText("A dealer needs its GSTIN.", { selector: "p[id]" })).toBeInTheDocument();
    expect(mockCreateTerritory).not.toHaveBeenCalled();
  });

  it("saves and opens the new box beside the tree", async () => {
    mockCreateTerritory.mockResolvedValue(
      box({ id: "chd", kind: "dealer", name: "Chandigarh Auto", parent_id: "root" }),
    );
    const { router } = await openNew();

    fireEvent.change(screen.getByLabelText(/Name/), { target: { value: " Chandigarh Auto " } });
    fireEvent.change(screen.getByLabelText(/Parent territory/), { target: { value: "root" } });
    fireEvent.change(screen.getByLabelText(/Code/), { target: { value: "CHA" } });
    fireEvent.change(screen.getByLabelText(/GSTIN/), { target: { value: GSTIN } });
    fireEvent.change(screen.getByLabelText("City"), { target: { value: "Chandigarh" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() =>
      expect(mockCreateTerritory).toHaveBeenCalledWith("acme-motors", {
        kind: "dealer",
        parent_id: "root",
        name: "Chandigarh Auto",
        code: "CHA",
        gstin: GSTIN,
        pan: GSTIN_PAN,
        contact_person: "",
        email: "",
        phone: "",
        city: "Chandigarh",
        state: "",
        postal_code: "",
        apps: [],
      }),
    );
    await waitFor(() => expect(router.state.location.pathname).toBe(`${PAGE}/chd`));
  });

  it("takes no apps: a new territory has no location yet (2026-12-22)", async () => {
    mockCreateTerritory.mockResolvedValue(box({ id: "east", name: "East", location: null }));
    await openNew();
    fireEvent.change(screen.getByLabelText(/Kind/), { target: { value: "warehouse" } });
    fireEvent.change(screen.getByLabelText(/Name/), { target: { value: "East" } });
    fireEvent.change(screen.getByLabelText(/^Code/), { target: { value: "EST" } });

    // No app ticks; it says where apps are switched on instead.
    expect(screen.queryByRole("checkbox", { name: "DMS" })).not.toBeInTheDocument();
    expect(screen.getByText(/assign it to one\s+in Geography after saving/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() =>
      expect(mockCreateTerritory).toHaveBeenCalledWith(
        "acme-motors",
        expect.objectContaining({ apps: [] }),
      ),
    );
  });

  it("needs a code, since every number filed there carries it", async () => {
    await openNew();
    fireEvent.change(screen.getByLabelText(/Kind/), { target: { value: "warehouse" } });
    fireEvent.change(screen.getByLabelText(/Name/), { target: { value: "East" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    expect(
      await screen.findByText("Enter a code: it appears in every number filed here."),
    ).toBeInTheDocument();
    expect(mockCreateTerritory).not.toHaveBeenCalled();
  });

  it("shows the server's refusal on the field it names", async () => {
    mockCreateTerritory.mockRejectedValue(
      new ApiError({
        type: "about:blank",
        title: "Unprocessable",
        status: 422,
        detail: "The submitted data is not valid.",
        code: "validation_failed",
        trace_id: "t-1",
        errors: [{ field: "email", code: "invalid", detail: "Enter a valid email address." }],
      }),
    );
    await openNew();
    fireEvent.change(screen.getByLabelText(/Kind/), { target: { value: "warehouse" } });
    fireEvent.change(screen.getByLabelText(/Name/), { target: { value: "East" } });
    fireEvent.change(screen.getByLabelText(/^Code/), { target: { value: "EST" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findByText("Enter a valid email address.")).toBeInTheDocument();
  });

  it("says a name already in use above the form", async () => {
    mockCreateTerritory.mockRejectedValue(
      new ApiError({
        type: "about:blank",
        title: "Conflict",
        status: 409,
        detail: "Another territory already uses that name.",
        code: "territory_name_taken",
        trace_id: "t-1",
      }),
    );
    await openNew();
    fireEvent.change(screen.getByLabelText(/Kind/), { target: { value: "warehouse" } });
    fireEvent.change(screen.getByLabelText(/Name/), { target: { value: "North" } });
    fireEvent.change(screen.getByLabelText(/^Code/), { target: { value: "NTH" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findByText("Another territory already uses that name.")).toBeInTheDocument();
  });
});

describe("Edit territory", () => {
  it("fills the form, shows the kind without changing it, and saves the details", async () => {
    mockUpdateTerritory.mockResolvedValue({ ...TREE[2]!, name: "Delhi Motors Ltd" });
    const { router } = renderRoute({ path: `${PAGE}/delhi/edit`, children: screens });

    const name = await screen.findByLabelText(/Name/);
    expect(name).toHaveValue("Delhi Motors");
    expect(screen.getByLabelText(/GSTIN/)).toHaveValue(GSTIN);
    // The kind is shown, not offered: the only box is the parent territory.
    expect(screen.getAllByRole("combobox")).toHaveLength(1);
    expect(screen.getByLabelText(/Parent territory/)).toHaveValue("north");

    fireEvent.change(name, { target: { value: "Delhi Motors Ltd" } });
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }));

    await waitFor(() =>
      expect(mockUpdateTerritory).toHaveBeenCalledWith("acme-motors", "delhi", {
        name: "Delhi Motors Ltd",
        code: "DLM",
        gstin: GSTIN,
        pan: GSTIN_PAN,
        contact_person: "",
        email: "",
        phone: "",
        city: "New Delhi",
        state: "",
        postal_code: "",
        parent_id: "north",
      }),
    );
    await waitFor(() => expect(router.state.location.pathname).toBe(`${PAGE}/delhi`));
  });

  it("moves it by choosing another parent territory, never itself or below it", async () => {
    mockUpdateTerritory.mockResolvedValue({ ...TREE[2]!, parent_id: "root" });
    renderRoute({ path: `${PAGE}/delhi/edit`, children: screens });
    const parent = await screen.findByLabelText(/Parent territory/);

    // A branch's parent: a dealer -- never Delhi itself or what is under it.
    expect(
      within(parent)
        .getAllByRole("option")
        .map((option) => option.textContent),
    ).toEqual(["North (Dealer)", "South (Dealer)"]);
    expect(screen.getByText(/Changing it moves Delhi Motors and everything under it/)).toBeInTheDocument();

    fireEvent.change(parent, { target: { value: "south" } });
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }));

    await waitFor(() =>
      expect(mockUpdateTerritory).toHaveBeenCalledWith(
        "acme-motors",
        "delhi",
        expect.objectContaining({ parent_id: "south" }),
      ),
    );
  });

  it("greys a parent that does not run all of its apps, saying which", async () => {
    mockFetchTerritories.mockResolvedValue(treeWith("south", []));
    renderRoute({ path: `${PAGE}/delhi/edit`, children: screens });
    const parent = await screen.findByLabelText(/Parent territory/);

    expect(
      within(parent).getByRole("option", { name: "South (Dealer) — doesn't run DMS" }),
    ).toBeDisabled();
    expect(within(parent).getByRole("option", { name: "North (Dealer)" })).toBeEnabled();
  });

  it("does not edit the organisation itself", async () => {
    renderRoute({ path: `${PAGE}/root/edit`, children: screens });

    expect(
      await screen.findByText(/This is the organisation itself/),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save changes" })).not.toBeInTheDocument();
  });
});

// --- A territory's People tab (2026-11-24; per app since T3) -------------------------

function personAt(overrides: Partial<TerritoryPerson>): TerritoryPerson {
  return {
    id: "p",
    first_name: "",
    last_name: "",
    email: "p@acme.test",
    role: { code: "dms.manager", name: "Manager" },
    other_places: [],
    access_status: "active",
    can_see: [],
    places: [],
    apps_not_run_here: [],
    apps: ["DMS"],
    held_apps: [],
    why_not: null,
    ...overrides,
  };
}

const AT_DELHI: TerritoryPerson[] = [
  personAt({ id: "ravi", first_name: "Ravi", last_name: "Sharma", email: "ravi@acme.test" }),
  personAt({
    id: "priya",
    first_name: "Priya",
    last_name: "Mehta",
    email: "priya@acme.test",
    role: { code: "dms.sales_representative", name: "Sales representative" },
    other_places: ["Jaipur Motors"],
  }),
];

/** Who Assign users may seat and give apps to: the server's own list (2026-12-22). */
const CANDIDATES: TerritoryPerson[] = [
  personAt({ id: "arjun", first_name: "Arjun", last_name: "Kumar", role: null, apps: [] }),
  personAt({
    id: "meera",
    first_name: "Meera",
    last_name: "Iyer",
    role: null,
    apps: ["DMS"],
    held_apps: ["dms"],
    other_places: ["Jaipur Motors"],
    places: [{ id: "jaipur", name: "Jaipur Motors" }],
  }),
];

async function openTab(id: string, name: string, tab: RegExp) {
  const rendered = await showTree(`${PAGE}/${id}`);
  const panel = await screen.findByRole("complementary", { name });
  fireEvent.click(within(panel).getByRole("tab", { name: tab }));
  return { ...rendered, panel };
}

async function openPeople() {
  mockFetchPeople.mockResolvedValue(AT_DELHI);
  const opened = await openTab("delhi", "Delhi Motors", /People/);
  await within(opened.panel).findByText("Ravi Sharma");
  return opened;
}

async function rowAction(person: string, action: string) {
  fireEvent.keyDown(screen.getByRole("button", { name: `More actions for ${person}` }), {
    key: "Enter",
  });
  fireEvent.click(within(await screen.findByRole("menu")).getByRole("menuitem", { name: action }));
}

describe("a territory's People tab", () => {
  it("lists who works here in one app, with their role and where else", async () => {
    const { panel } = await openPeople();

    expect(within(panel).getByRole("tab", { name: "People (3)" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    // An App dropdown of the apps running here; DMS first.
    expect(within(panel).getByLabelText("App")).toHaveValue("dms");
    expect(mockFetchPeople).toHaveBeenCalledWith("acme-motors", "delhi", "dms");
    const list = within(panel).getByRole("list", { name: "People at Delhi Motors in DMS" });
    expect(within(list).getByText("Sales representative")).toBeInTheDocument();
    expect(within(list).getByText(/also at Jaipur Motors/)).toBeInTheDocument();
    expect(
      within(panel).getByText(
        "Placed at Delhi Motors in DMS. They see its records, and the territories ticked for them under it.",
      ),
    ).toBeInTheDocument();
  });

  it("says what somebody in SMS sees too: its records follow this place (2026-12-24)", async () => {
    mockFetchTerritories.mockResolvedValue(
      TREE.map((t) => (t.id === "delhi" ? { ...t, apps: [{ code: "sms", name: "SMS" }] } : t)),
    );
    const { panel } = await openPeople();

    expect(
      within(panel).getByText(
        "Placed at Delhi Motors in SMS. They see its records, and the territories ticked for them under it.",
      ),
    ).toBeInTheDocument();
  });

  it("switches between the apps that run here", async () => {
    mockFetchPeople.mockResolvedValue([]);
    const { panel } = await openTab("root", "Acme Motors", /People/);

    fireEvent.change(await within(panel).findByLabelText("App"), { target: { value: "crm" } });

    await waitFor(() => expect(mockFetchPeople).toHaveBeenCalledWith("acme-motors", "root", "crm"));
    expect(await within(panel).findByText("Nobody works at Acme Motors in CRM yet.")).toBeInTheDocument();
  });

  it("shows the Admin panel's people at the organisation, read only", async () => {
    mockFetchPeople.mockResolvedValue([]);
    const { panel } = await openTab("root", "Acme Motors", /People/);

    fireEvent.change(await within(panel).findByLabelText("App"), { target: { value: "admin" } });

    await waitFor(() =>
      expect(mockFetchPeople).toHaveBeenCalledWith("acme-motors", "root", "admin"),
    );
    expect(within(panel).getByRole("button", { name: "+ Assign users" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
  });

  it("says nobody can be placed where no app runs", async () => {
    mockFetchTerritories.mockResolvedValue(treeWith("south", []));
    const { panel } = await openTab("south", "South", /People/);

    expect(within(panel).getByText(/No app runs at South yet/)).toBeInTheDocument();
    expect(mockFetchPeople).not.toHaveBeenCalled();
  });

  it("never offers yourself: somebody else gives you apps (2026-12-23)", async () => {
    mockFetchCandidates.mockResolvedValue([{ ...CANDIDATES[0]!, email: me().email }]);
    const { panel } = await openPeople();

    fireEvent.click(within(panel).getByRole("button", { name: "+ Assign users" }));
    const dialog = await screen.findByRole("dialog", { name: "Assign users" });

    expect(await within(dialog).findByRole("checkbox", { name: /Arjun Kumar/ })).toBeDisabled();
    expect(
      within(dialog).getByText("This is you — somebody else gives you apps"),
    ).toBeInTheDocument();
  });

  it("seats people and gives them apps, from the server's own list (2026-12-22)", async () => {
    mockFetchCandidates.mockResolvedValue(CANDIDATES);
    mockAssignPeople.mockResolvedValue(AT_DELHI);
    const { panel } = await openPeople();

    fireEvent.click(within(panel).getByRole("button", { name: "+ Assign users" }));
    const dialog = await screen.findByRole("dialog", { name: "Assign users" });
    await within(dialog).findByText("Arjun Kumar");

    // Not one app's holders any more: everybody who has joined.
    expect(mockFetchCandidates).toHaveBeenCalledWith("acme-motors", "delhi");
    expect(within(dialog).getByText("No apps yet")).toBeInTheDocument();
    // One territory per person (2026-12-15): somebody working elsewhere is
    // greyed, saying where -- removed there first.
    expect(
      within(dialog).getByText(/Works at Jaipur Motors — remove them there first/),
    ).toBeInTheDocument();
    expect(within(dialog).getByRole("checkbox", { name: /Meera Iyer/ })).toBeDisabled();

    fireEvent.click(within(dialog).getByRole("checkbox", { name: /Arjun Kumar/ }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Next" }));

    // Step 2: Delhi's apps -- never the Admin panel. Ticking opens the role
    // and position; Done brings the list back with the app ticked.
    const apps = within(dialog).getByRole("list", { name: "Apps of Delhi Motors" });
    expect(within(apps).getAllByRole("checkbox").map((box) => box.closest("label")?.textContent))
      .toEqual(["DMDMSNot chosen"]);
    fireEvent.click(within(apps).getByRole("checkbox", { name: /DMS/ }));
    fireEvent.change(await within(dialog).findByRole("combobox", { name: /role/i }), {
      target: { value: "dms.technician" },
    });
    fireEvent.change(await within(dialog).findByRole("combobox", { name: /position/i }), {
      target: { value: "p-tech" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Done" }));
    expect(
      within(within(dialog).getByRole("list", { name: "Apps of Delhi Motors" })).getByRole(
        "checkbox",
        { name: /DMS/ },
      ),
    ).toBeChecked();
    fireEvent.click(within(dialog).getByRole("button", { name: "Next" }));

    // Step 3 (T4b): what they can see in DMS -- Delhi, their new place,
    // locked, and only what is under it (2026-12-15).
    const list = within(dialog).getByRole("group", { name: "Can see DMS records of" });
    expect(within(list).getByRole("checkbox", { name: /Delhi Motors \(Branch\)/ })).toBeDisabled();
    expect(within(list).getByRole("checkbox", { name: /Delhi Motors \(Branch\)/ })).toBeChecked();
    expect(
      within(within(list).getByRole("list", { name: "Territories in Test Location" }))
        .getAllByRole("checkbox")
        .map((box) => box.closest("label")?.textContent),
    ).toEqual(["Delhi Motors (Branch)Their place", "Noida (Warehouse)"]);
    fireEvent.click(within(list).getByRole("checkbox", { name: /^Noida/ }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Assign (1)" }));

    await waitFor(() =>
      expect(mockAssignPeople).toHaveBeenCalledWith("acme-motors", "delhi", "dms", ["arjun"], [
        { app: "dms", role: "dms.technician", position: "p-tech", can_see: ["noida"] },
      ]),
    );
  });

  it("greys an app somebody chosen already holds, and adds the rest", async () => {
    mockFetchCandidates.mockResolvedValue([
      personAt({
        id: "ravi",
        first_name: "Ravi",
        last_name: "Sharma",
        apps: ["DMS"],
        held_apps: ["dms"],
        places: [{ id: "root", name: "Acme Motors" }],
      }),
    ]);
    mockFetchPeople.mockResolvedValue([]);
    const { panel } = await openTab("root", "Acme Motors", /People/);

    fireEvent.click(await within(panel).findByRole("button", { name: "+ Assign users" }));
    const dialog = await screen.findByRole("dialog", { name: "Assign users" });
    expect(await within(dialog).findByText("Works here · holds DMS")).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("checkbox", { name: /Ravi Sharma/ }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Next" }));

    const apps = within(dialog).getByRole("list", { name: "Apps of Acme Motors" });
    // The organisation's apps, never the Admin panel (Assign Admin's).
    expect(within(apps).queryByRole("checkbox", { name: /Admin panel/ })).not.toBeInTheDocument();
    expect(within(apps).getByRole("checkbox", { name: /DMS/ })).toBeDisabled();
    expect(within(apps).getByText("Ravi Sharma already holds it")).toBeInTheDocument();
    expect(within(apps).getByRole("checkbox", { name: /CRM/ })).toBeEnabled();
    // Nothing chosen yet: nothing to send.
    expect(within(dialog).getByRole("button", { name: "Assign (1)" })).toBeDisabled();
  });

  it("seats somebody who holds apps but works nowhere with what they hold", async () => {
    mockFetchCandidates.mockResolvedValue([
      personAt({ id: "asha", first_name: "Asha", last_name: "Nair", held_apps: ["dms"] }),
    ]);
    mockAssignPeople.mockResolvedValue(AT_DELHI);
    const { panel } = await openPeople();

    fireEvent.click(within(panel).getByRole("button", { name: "+ Assign users" }));
    const dialog = await screen.findByRole("dialog", { name: "Assign users" });
    expect(await within(dialog).findByText("Holds DMS · not placed yet")).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("checkbox", { name: /Asha Nair/ }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Next" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Assign (1)" }));

    await waitFor(() =>
      expect(mockAssignPeople).toHaveBeenCalledWith("acme-motors", "delhi", "dms", ["asha"], []),
    );
  });

  it("is greyed without admin.user.assign_app: placing gives apps", async () => {
    const owner = realOwner();
    mockFetchMe.mockResolvedValue(
      me({
        memberships: [
          {
            ...owner,
            apps: owner.apps.map((app) =>
              app.key === "admin"
                ? {
                    ...app,
                    permissions: app.permissions.filter((code) => code !== "admin.user.assign_app"),
                  }
                : app,
            ),
          },
        ],
      }),
    );
    const { panel } = await openPeople();

    expect(within(panel).getByRole("button", { name: "+ Assign users" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
  });

  it("edits what somebody can see: only their own territory's branch, their place locked", async () => {
    mockSetCanSee.mockResolvedValue({ can_see: [] });
    mockFetchPeople.mockResolvedValue([
      personAt({
        id: "priya",
        first_name: "Priya",
        last_name: "Mehta",
        email: "priya@acme.test",
        places: [{ id: "delhi", name: "Delhi Motors" }],
        can_see: [{ id: "noida", name: "Noida" }],
      }),
    ]);
    const { panel } = await openTab("delhi", "Delhi Motors", /People/);
    // The row says what they see beside their place.
    expect(await within(panel).findByText(/sees Noida/)).toBeInTheDocument();

    await rowAction("Priya Mehta", "Edit what they can see");
    const dialog = await screen.findByRole("dialog", { name: "What Priya Mehta can see" });
    const list = within(dialog).getByRole("group", { name: "Priya Mehta can see records of" });

    // Never beside their territory (Jaipur, South) nor above it (North, Acme).
    expect(
      within(within(list).getByRole("list", { name: "Territories in Test Location" }))
        .getAllByRole("checkbox")
        .map((box) => box.closest("label")?.textContent),
    ).toEqual(["Delhi Motors (Branch)Their place", "Noida (Warehouse)"]);
    expect(within(list).getByRole("checkbox", { name: /Delhi Motors \(Branch\)/ })).toBeDisabled();
    expect(within(list).getByRole("checkbox", { name: /^Noida/ })).toBeChecked();

    // "and everything under it" on their own place ticks what is under it now.
    fireEvent.click(within(list).getByRole("checkbox", { name: /^Noida/ }));
    fireEvent.click(
      within(list).getByRole("button", {
        name: "Tick Delhi Motors (Branch) and everything under it",
      }),
    );
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));

    await waitFor(() =>
      expect(mockSetCanSee).toHaveBeenCalledWith("acme-motors", "priya", "dms", ["noida"]),
    );
  });

  it("offers somebody at a region everything under it, greyed where the app does not run", async () => {
    mockFetchTerritories.mockResolvedValue(treeWith("jaipur", []));
    mockFetchPeople.mockResolvedValue([
      personAt({
        id: "priya",
        first_name: "Priya",
        last_name: "Mehta",
        places: [{ id: "north", name: "North" }],
      }),
    ]);
    const { panel } = await openTab("north", "North", /People/);
    await within(panel).findByText("Priya Mehta");

    await rowAction("Priya Mehta", "Edit what they can see");
    const dialog = await screen.findByRole("dialog", { name: "What Priya Mehta can see" });
    const list = within(dialog).getByRole("group", { name: "Priya Mehta can see records of" });

    expect(
      within(within(list).getByRole("list", { name: "Territories in Test Location" }))
        .getAllByRole("checkbox")
        .map((box) => box.closest("label")?.textContent),
    ).toEqual([
      "North (Dealer)Their place",
      "Delhi Motors (Branch)",
      "Noida (Warehouse)",
      "Jaipur Motors (Branch, closed)— doesn't run DMS",
    ]);
    expect(within(list).getByRole("checkbox", { name: /^Jaipur/ })).toBeDisabled();
  });

  it("sections the territories by location, and ticks a whole location at once (2026-12-22)", async () => {
    mockSetCanSee.mockResolvedValue({ can_see: [] });
    // Tree order under North: North (Test Location), Delhi (none), Noida and
    // Jaipur (Goa; Jaipur does not run DMS).
    mockFetchTerritories.mockResolvedValue(
      TREE.map((t) =>
        t.id === "delhi"
          ? { ...t, location: null }
          : t.id === "noida"
            ? { ...t, location: { id: "goa", name: "Goa" } }
            : t.id === "jaipur"
              ? { ...t, location: { id: "goa", name: "Goa" }, apps: [] }
              : t,
      ),
    );
    mockFetchPeople.mockResolvedValue([
      personAt({
        id: "priya",
        first_name: "Priya",
        last_name: "Mehta",
        places: [{ id: "north", name: "North" }],
      }),
    ]);
    const { panel } = await openTab("north", "North", /People/);
    await within(panel).findByText("Priya Mehta");

    await rowAction("Priya Mehta", "Edit what they can see");
    const dialog = await screen.findByRole("dialog", { name: "What Priya Mehta can see" });
    const list = within(dialog).getByRole("group", { name: "Priya Mehta can see records of" });

    // In the order the rows first meet each location -- but no location LAST,
    // though Delhi comes before Noida in the tree.
    expect(
      within(list)
        .getAllByRole("region")
        .map((section) => section.getAttribute("aria-label")),
    ).toEqual(["Test Location", "Goa", "No location"]);

    // Test Location holds only their place: nothing to tick.
    expect(
      within(list).getByRole("checkbox", { name: "Tick everything in Test Location" }),
    ).toBeDisabled();

    // Goa: Noida may be ticked, Jaipur may not -- ticking Goa leaves Jaipur alone.
    const goa = within(list).getByRole("checkbox", { name: "Tick everything in Goa" });
    expect(within(within(list).getByRole("region", { name: "Goa" })).getByText("0 of 1"))
      .toBeInTheDocument();
    fireEvent.click(goa);
    expect(within(list).getByRole("checkbox", { name: /^Noida/ })).toBeChecked();
    expect(within(list).getByRole("checkbox", { name: /^Jaipur/ })).not.toBeChecked();
    expect(goa).toBeChecked();
    // Ticked again, the whole location comes off.
    fireEvent.click(goa);
    expect(within(list).getByRole("checkbox", { name: /^Noida/ })).not.toBeChecked();

    fireEvent.click(within(list).getByRole("checkbox", { name: "Tick everything in No location" }));
    expect(within(list).getByRole("checkbox", { name: /^Delhi Motors/ })).toBeChecked();

    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() =>
      expect(mockSetCanSee).toHaveBeenCalledWith("acme-motors", "priya", "dms", ["delhi"]),
    );
  });

  it("lets go of a tick from before the rule when saving (beside their territory)", async () => {
    mockSetCanSee.mockResolvedValue({ can_see: [] });
    mockFetchPeople.mockResolvedValue([
      personAt({
        id: "priya",
        first_name: "Priya",
        last_name: "Mehta",
        places: [{ id: "delhi", name: "Delhi Motors" }],
        can_see: [
          { id: "noida", name: "Noida" },
          { id: "jaipur", name: "Jaipur Motors" },
        ],
      }),
    ]);
    const { panel } = await openTab("delhi", "Delhi Motors", /People/);
    await within(panel).findByText("Priya Mehta");

    await rowAction("Priya Mehta", "Edit what they can see");
    const dialog = await screen.findByRole("dialog", { name: "What Priya Mehta can see" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));

    await waitFor(() =>
      expect(mockSetCanSee).toHaveBeenCalledWith("acme-motors", "priya", "dms", ["noida"]),
    );
  });

  it("says somebody placed nowhere has nothing to tick", async () => {
    mockFetchPeople.mockResolvedValue([
      personAt({ id: "priya", first_name: "Priya", last_name: "Mehta", places: [] }),
    ]);
    const { panel } = await openTab("delhi", "Delhi Motors", /People/);
    await within(panel).findByText("Priya Mehta");

    await rowAction("Priya Mehta", "Edit what they can see");
    const dialog = await screen.findByRole("dialog", { name: "What Priya Mehta can see" });

    expect(within(dialog).queryByRole("list", { name: /can see records of/ })).not.toBeInTheDocument();
    expect(within(dialog).getByText("Place them at a territory first.")).toBeInTheDocument();
  });

  it("is greyed without the Admin panel's assign_people", async () => {
    const owner = realOwner();
    mockFetchMe.mockResolvedValue(
      me({
        memberships: [
          {
            ...owner,
            apps: owner.apps.map((app) =>
              app.key === "admin"
                ? {
                    ...app,
                    permissions: app.permissions.filter(
                      (code) => code !== "admin.territory.assign_people",
                    ),
                  }
                : app,
            ),
          },
        ],
      }),
    );
    const { panel } = await openPeople();

    expect(within(panel).getByRole("button", { name: "+ Assign users" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
  });

  it("removes somebody from their only place after saying what that means", async () => {
    mockRemovePerson.mockResolvedValue(undefined);
    await openPeople();

    await rowAction("Ravi Sharma", "Remove from territory");
    const dialog = await screen.findByRole("dialog", {
      name: "Remove Ravi Sharma from Delhi Motors?",
    });
    // R2 (the owner, 2026-12-18): removing takes every app, role and position.
    expect(dialog).toHaveTextContent("with its role and position");
    expect(dialog).toHaveTextContent("They stay in the organisation, holding no app.");
    // No Move (2026-12-15): elsewhere is remove, give again, then assign.
    expect(
      within(dialog).getByText(
        "To put them at another territory, remove them here, then assign them there, choosing their apps, roles and positions again.",
      ),
    ).toBeInTheDocument();

    fireEvent.click(within(dialog).getByRole("button", { name: "Remove" }));

    await waitFor(() =>
      expect(mockRemovePerson).toHaveBeenCalledWith("acme-motors", "delhi", "dms", "ravi"),
    );
  });

  it("greys somebody holding an app this territory does not run, naming it", async () => {
    mockFetchCandidates.mockResolvedValue([
      personAt({
        id: "kiran",
        first_name: "Kiran",
        last_name: "Rao",
        apps: ["DMS", "Inventory"],
        apps_not_run_here: ["Inventory"],
      }),
    ]);
    const { panel } = await openPeople();

    fireEvent.click(within(panel).getByRole("button", { name: "+ Assign users" }));
    const dialog = await screen.findByRole("dialog", { name: "Assign users" });
    await within(dialog).findByText("Kiran Rao");

    // One territory per person, holding only apps it runs (2026-12-16).
    expect(within(dialog).getByText(/Holds Inventory, which doesn't run here/)).toBeInTheDocument();
    expect(within(dialog).getByRole("checkbox", { name: /Kiran Rao/ })).toBeDisabled();
  });

  it("says removing takes every app they hold, with its role and position", async () => {
    mockFetchPeople.mockResolvedValue([
      personAt({
        id: "ravi",
        first_name: "Ravi",
        last_name: "Sharma",
        email: "ravi@acme.test",
        apps: ["DMS", "CRM"],
      }),
    ]);
    const { panel } = await openTab("delhi", "Delhi Motors", /People/);
    await within(panel).findByText("Ravi Sharma");

    await rowAction("Ravi Sharma", "Remove from territory");
    const dialog = await screen.findByRole("dialog", {
      name: "Remove Ravi Sharma from Delhi Motors?",
    });

    expect(dialog).toHaveTextContent(
      "loses every app they hold — DMS and CRM (DMS: Manager) — with their roles and positions.",
    );
  });

  it("greys Remove for somebody holding an Admin panel role at the organisation", async () => {
    mockFetchPeople.mockResolvedValue([
      personAt({
        id: "lakshmi",
        first_name: "Lakshmi",
        last_name: "N",
        apps: ["Admin panel", "DMS"],
      }),
    ]);
    const { panel } = await openTab("root", "Acme Motors", /People/);
    await within(panel).findByText("Lakshmi N");

    fireEvent.keyDown(screen.getByRole("button", { name: "More actions for Lakshmi N" }), {
      key: "Enter",
    });
    const menu = await screen.findByRole("menu");

    expect(within(menu).getByRole("menuitem", { name: "Remove from territory" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    expect(
      within(menu).getByText(/Admin panel role at the organisation.*unassign it/),
    ).toBeInTheDocument();
  });

  it.each([
    ["not_below", "You cannot remove them. Their role is not below your role."],
    ["more_than_you", "You cannot remove them. Their role is more than you hold."],
    ["self", "You cannot remove yourself. Ask somebody above you."],
  ] as const)("greys Remove for somebody not under you, with why: %s", async (why_not, words) => {
    mockFetchPeople.mockResolvedValue([
      personAt({ id: "ravi", first_name: "Ravi", last_name: "Sharma", why_not }),
    ]);
    const { panel } = await openTab("delhi", "Delhi Motors", /People/);
    await within(panel).findByText("Ravi Sharma");

    fireEvent.keyDown(screen.getByRole("button", { name: "More actions for Ravi Sharma" }), {
      key: "Enter",
    });
    const menu = await screen.findByRole("menu");

    expect(within(menu).getByRole("menuitem", { name: "Remove from territory" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    expect(within(menu).getByText(words)).toBeInTheDocument();
  });

  it("has no Move: one territory per person", async () => {
    await openPeople();

    fireEvent.keyDown(screen.getByRole("button", { name: "More actions for Priya Mehta" }), {
      key: "Enter",
    });
    const menu = await screen.findByRole("menu");

    expect(
      within(menu)
        .getAllByRole("menuitem")
        .map((item) => item.textContent),
    ).toEqual(["Edit what they can see", "Remove from territory"]);
  });
});

// --- Apps per territory (T3) -------------------------------------------------------

describe("a territory's Apps tab", () => {
  it("lists what the organisation subscribes to, with nothing to switch", async () => {
    const { panel } = await openTab("root", "Acme Motors", /Apps/);

    const list = within(panel).getByRole("list", { name: "Apps at Acme Motors" });
    expect(within(list).getByText("CRM")).toBeInTheDocument();
    expect(within(list).getByText("DMS")).toBeInTheDocument();
    expect(within(panel).queryByRole("button", { name: "+ Assign app" })).not.toBeInTheDocument();
  });

  it("assigns one of the parent's apps that is not on yet", async () => {
    mockSwitchOn.mockResolvedValue(TREE[1]!);
    const { panel } = await openTab("north", "North", /Apps \(1\)/);

    fireEvent.click(within(panel).getByRole("button", { name: "+ Assign app" }));
    const dialog = await screen.findByRole("dialog", { name: "Assign an app to North" });
    // Only the organisation's apps that North does not run yet -- the Admin
    // panel among them, for territory admins (TB2).
    expect(
      within(within(dialog).getByLabelText("App"))
        .getAllByRole("option")
        .map((option) => option.textContent),
    ).toEqual(["Admin panel", "CRM"]);
    fireEvent.change(within(dialog).getByLabelText("App"), { target: { value: "crm" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Assign" }));

    await waitFor(() => expect(mockSwitchOn).toHaveBeenCalledWith("acme-motors", "north", "crm"));
  });

  it("greys Assign app when every app the parent runs already runs here", async () => {
    const { panel } = await openTab("delhi", "Delhi Motors", /Apps/);

    const button = within(panel).getByRole("button", { name: "+ Assign app" });
    expect(button).toHaveAttribute("aria-disabled", "true");
    expect(button).toHaveAttribute("title", "Every app North runs already runs here");
  });

  it("greys Assign app and Assign users at a territory with no location (2026-12-22)", async () => {
    mockFetchTerritories.mockResolvedValue(
      TREE.map((t) => (t.id === "delhi" ? { ...t, location: null } : t)),
    );
    mockFetchPeople.mockResolvedValue([]);
    const { panel } = await openTab("delhi", "Delhi Motors", /Apps/);
    const why = "Delhi Motors has no location yet. Assign it to one in Geography first";

    const assignApp = within(panel).getByRole("button", { name: "+ Assign app" });
    expect(assignApp).toHaveAttribute("aria-disabled", "true");
    expect(assignApp).toHaveAttribute("title", why);

    fireEvent.click(within(panel).getByRole("tab", { name: /People/ }));
    const assignUsers = await within(panel).findByRole("button", { name: "+ Assign users" });
    expect(assignUsers).toHaveAttribute("aria-disabled", "true");
    expect(assignUsers).toHaveAttribute("title", why);
  });

  it("names its location in Basic Info", async () => {
    const { panel } = await openTab("delhi", "Delhi Motors", /Basic Info/);
    expect(within(panel).getByText("Test Location")).toBeInTheDocument();
  });

  it("says what is held up while it has no location", async () => {
    mockFetchTerritories.mockResolvedValue(
      TREE.map((t) => (t.id === "delhi" ? { ...t, location: null } : t)),
    );
    const { panel } = await openTab("delhi", "Delhi Motors", /Basic Info/);
    expect(
      within(panel).getByText(/no app is switched on and nobody is placed here/),
    ).toBeInTheDocument();
  });

  it("asks before removing an app, and shows the server's refusal", async () => {
    mockSwitchOff.mockRejectedValue(
      new ApiError({
        type: "about:blank",
        title: "Conflict",
        status: 409,
        detail: "DMS is still in use at Delhi Motors: 3 people placed here in it and 0 records filed here. Move them first.",
        code: "app_in_use_here",
        trace_id: "t-1",
      }),
    );
    await openTab("delhi", "Delhi Motors", /Apps/);

    await rowAction("DMS", "Remove app");
    const dialog = await screen.findByRole("dialog", {
      name: "Remove DMS from Delhi Motors?",
    });
    expect(mockSwitchOff).not.toHaveBeenCalled();
    fireEvent.click(within(dialog).getByRole("button", { name: "Remove" }));

    await waitFor(() =>
      expect(mockSwitchOff).toHaveBeenCalledWith("acme-motors", "delhi", "dms"),
    );
    expect(await within(dialog).findByText(/3 people placed here in it/)).toBeInTheDocument();
  });
});

describe("Delete territory", () => {
  it("is greyed while territories sit under it, and says why", async () => {
    await showTree(`${PAGE}/north`);

    fireEvent.keyDown(screen.getByRole("button", { name: "More actions for North" }), {
      key: "Enter",
    });
    const menu = await screen.findByRole("menu");

    expect(within(menu).getByRole("menuitem", { name: "Delete" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    expect(within(menu).getByText(/first move or delete the territories under it/)).toBeInTheDocument();
  });

  it("transfers its records and people to the chosen territory, then goes back to the tree", async () => {
    mockFetchTerritories.mockResolvedValue(treeWith("south", []));
    mockFetchDeletePreview.mockResolvedValue({ records: 12, people: 2, children: 0, apps: ["dms"] });
    mockDeleteTerritory.mockResolvedValue(undefined);
    const { router } = await showTree(`${PAGE}/noida`);

    fireEvent.keyDown(screen.getByRole("button", { name: "More actions for Noida" }), {
      key: "Enter",
    });
    fireEvent.click(
      within(await screen.findByRole("menu")).getByRole("menuitem", { name: "Delete" }),
    );
    const dialog = await screen.findByRole("dialog", { name: "Delete Noida?" });

    expect(
      await within(dialog).findByText(/12 DMS records and 2 people work at Noida/),
    ).toBeInTheDocument();
    // Nothing chosen yet: nothing to confirm.
    expect(within(dialog).getByRole("button", { name: "Delete" })).toBeDisabled();
    // Anywhere but itself; no dashes -- greyed where its people's and records' apps do not run.
    expect(within(dialog).getByRole("option", { name: "Delhi Motors (Branch)" })).toBeEnabled();
    expect(
      within(dialog).getByRole("option", { name: "South (Dealer) — doesn't run DMS" }),
    ).toBeDisabled();
    expect(within(dialog).queryByRole("option", { name: /^Noida/ })).not.toBeInTheDocument();

    fireEvent.change(within(dialog).getByLabelText("Transfer to"), { target: { value: "delhi" } });
    expect(within(dialog).getByText(/This cannot be undone/)).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("button", { name: "Delete" }));

    await waitFor(() =>
      expect(mockDeleteTerritory).toHaveBeenCalledWith("acme-motors", "noida", "delhi"),
    );
    await waitFor(() => expect(router.state.location.pathname).toBe(PAGE));
  });
});

// --- Territory admins on screen (TB2, 2026-12-16) -------------------------------------

/** Ravi: a territory admin at North -- the server sends him North and what is ticked. */
function ravi() {
  return { ...realOwner(), role: "member" as const, territory_admin: true, territory: { id: "north", name: "North" } };
}

const RAVIS_TREE = TREE.filter((t) => ["north", "delhi", "noida"].includes(t.id));

describe("a territory admin's Territory Management (TB2)", () => {
  beforeEach(() => {
    mockFetchMe.mockResolvedValue(me({ memberships: [ravi()] }));
    mockFetchTerritories.mockResolvedValue(RAVIS_TREE);
  });

  it("starts the chart at their own territory", async () => {
    await showTree();

    expect(boxNamed("North")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: boxPattern("Acme Motors") })).toBeNull();
  });

  it("greys every change to their own territory, saying why", async () => {
    await showTree(`${PAGE}/north`);
    await screen.findByRole("complementary", { name: "North" });

    fireEvent.keyDown(screen.getByRole("button", { name: "More actions for North" }), {
      key: "Enter",
    });
    const menu = await screen.findByRole("menu");

    for (const action of ["Edit", "Close", "Delete"]) {
      expect(within(menu).getByRole("menuitem", { name: action })).toHaveAttribute(
        "aria-disabled",
        "true",
      );
    }
    expect(within(menu).getByText("Your own territory is changed by somebody above you.")).toBeInTheDocument();
  });

  it("greys Assign app on their own territory", async () => {
    const { panel } = await openTab("north", "North", /Apps/);

    expect(within(panel).getByRole("button", { name: "+ Assign app" })).toHaveAttribute(
      "title",
      "Your own territory is changed by somebody above you",
    );
  });

  it("leaves what is ticked for them theirs to change", async () => {
    await showTree(`${PAGE}/delhi`);
    await screen.findByRole("complementary", { name: "Delhi Motors" });

    fireEvent.keyDown(screen.getByRole("button", { name: "More actions for Delhi Motors" }), {
      key: "Enter",
    });
    const menu = await screen.findByRole("menu");

    expect(within(menu).getByRole("menuitem", { name: "Edit" })).not.toHaveAttribute(
      "aria-disabled",
    );
  });
});

describe("the Admin panel's people on a territory (TB2)", () => {
  const ADMIN_AT_NORTH = treeWith("north", [
    { code: "admin", name: "Admin panel" },
    { code: "dms", name: "DMS" },
  ]);
  const admin = (overrides: Partial<TerritoryPerson>) =>
    personAt({
      apps: ["Admin panel", "DMS"],
      places: [{ id: "north", name: "North" }],
      role: { code: "admin.custom_t", name: "Territory admin" },
      ...overrides,
    });

  async function adminRow(name: string, people: TerritoryPerson[]) {
    mockFetchPeople.mockResolvedValue(people);
    const { panel } = await openTab("north", "North", /People/);
    fireEvent.change(await within(panel).findByLabelText("App"), { target: { value: "admin" } });
    await within(panel).findByText(name);
    fireEvent.keyDown(screen.getByRole("button", { name: `More actions for ${name}` }), {
      key: "Enter",
    });
    return screen.findByRole("menu");
  }

  it("edits whose people a territory admin manages -- Can manage people of", async () => {
    mockFetchTerritories.mockResolvedValue(ADMIN_AT_NORTH);
    const menu = await adminRow("Ravi Sharma", [
      admin({ id: "ravi", first_name: "Ravi", last_name: "Sharma" }),
    ]);

    fireEvent.click(within(menu).getByRole("menuitem", { name: "Edit whose people they manage" }));
    const dialog = await screen.findByRole("dialog", { name: "Whose people Ravi Sharma manages" });
    const list = within(dialog).getByRole("group", { name: "Ravi Sharma can manage people of" });

    // People, not records: Delhi does not run the Admin panel and is still tickable.
    expect(within(list).getByRole("checkbox", { name: /Delhi Motors/ })).toBeEnabled();
  });

  it("greys a territory admin's own ticks: set from above", async () => {
    mockFetchMe.mockResolvedValue(me({ memberships: [ravi()] }));
    mockFetchTerritories.mockResolvedValue(
      ADMIN_AT_NORTH.filter((t) => ["north", "delhi", "noida"].includes(t.id)),
    );
    const menu = await adminRow("Anita Fernandes", [
      admin({ id: "self", first_name: "Anita", last_name: "Fernandes", email: "anita.f@acmemotors.in" }),
    ]);

    expect(
      within(menu).getByRole("menuitem", { name: "Edit whose people they manage" }),
    ).toHaveAttribute("aria-disabled", "true");
    expect(within(menu).getByText("Set by somebody above you.")).toBeInTheDocument();
  });

  it("greys another admin at their own territory: a peer", async () => {
    mockFetchMe.mockResolvedValue(me({ memberships: [ravi()] }));
    mockFetchTerritories.mockResolvedValue(
      ADMIN_AT_NORTH.filter((t) => ["north", "delhi", "noida"].includes(t.id)),
    );
    const menu = await adminRow("Meena Iyer", [
      admin({ id: "meena", first_name: "Meena", last_name: "Iyer", email: "meena@acme.test" }),
    ]);

    expect(
      within(menu).getByText("Only somebody above you can change another admin at your territory."),
    ).toBeInTheDocument();
  });
});
