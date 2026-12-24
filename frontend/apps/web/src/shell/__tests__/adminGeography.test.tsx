/**
 * The Admin panel -> Security & Controls -> GEOGRAPHY (the owner, 2026-12-22):
 * the organisation's own map, a location's side panel with its Territories
 * tab and + Assign territories, New Location and Edit on their own page,
 * Delete. The server's rules are tested in the backend; these test the screens.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { ApiError } from "@xpredict/api-client";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import {
  assignTerritories,
  createLocation,
  deleteLocation,
  fetchLocations,
  fetchLocationTerritories,
  updateLocation,
  type Location,
} from "../admin/api/geography";
import type * as geographyApi from "../admin/api/geography";
import {
  fetchTerritories,
  type Territory,
} from "../../../../../packages/api-client/src/territories/api";
import type * as territoriesApi from "../../../../../packages/api-client/src/territories/api";
import AdminRoutes from "../admin/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

// The map helpers are real; only the calls are mocked.
vi.mock("../admin/api/geography", async (importOriginal) => ({
  ...(await importOriginal<typeof geographyApi>()),
  fetchLocations: vi.fn(),
  createLocation: vi.fn(),
  updateLocation: vi.fn(),
  deleteLocation: vi.fn(),
  fetchLocationTerritories: vi.fn(),
  assignTerritories: vi.fn(),
}));

// The package's own file: its hooks call it directly, so the mock must be there.
vi.mock("../../../../../packages/api-client/src/territories/api", async (importOriginal) => ({
  ...(await importOriginal<typeof territoriesApi>()),
  fetchTerritories: vi.fn(),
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

const ALL = [
  "admin.geography.view",
  "admin.geography.create",
  "admin.geography.update",
  "admin.geography.delete",
  "admin.geography.assign_territories",
];

function signedInWith(permissions: string[]) {
  const owner = ownerMembership();
  vi.mocked(fetchMe).mockResolvedValue(
    me({
      memberships: [
        {
          ...owner,
          apps: owner.apps.map((app) =>
            app.key === "admin"
              ? {
                  ...app,
                  permissions: [
                    ...app.permissions.filter((code) => !code.startsWith("admin.geography.")),
                    ...permissions,
                  ],
                }
              : app,
          ),
        },
      ],
    }),
  );
}

function place(overrides: Partial<Location>): Location {
  return { id: "x", name: "", parent_id: "top", is_root: false, territory_count: 0, ...overrides };
}

/** In tree order, as the server sends it. */
const MAP: Location[] = [
  place({ id: "top", name: "All locations", parent_id: null, is_root: true }),
  place({ id: "india", name: "India" }),
  place({ id: "karnataka", name: "Karnataka", parent_id: "india" }),
  place({ id: "bangalore", name: "Bangalore", parent_id: "karnataka", territory_count: 1 }),
  place({ id: "delhi", name: "Delhi", parent_id: "india" }),
  place({ id: "goa", name: "Goa", parent_id: "india", territory_count: 1 }),
];

function territory(overrides: Partial<Territory>): Territory {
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
    apps: [],
    location: null,
    ...overrides,
  };
}

const TREE: Territory[] = [
  territory({ id: "root", kind: "organisation", name: "Acme Motors", parent_id: null, is_root: true }),
  territory({ id: "d1", name: "Dealer-1", location: { id: "bangalore", name: "Bangalore" } }),
  territory({ id: "b1", kind: "branch", name: "Branch-1", parent_id: "d1" }),
  territory({
    id: "b2",
    kind: "branch",
    name: "Branch-2",
    parent_id: "d1",
    location: { id: "goa", name: "Goa" },
  }),
];

const screens = [{ path: "admin/*", element: <AdminRoutes /> }];
const PAGE = "/acme-motors/admin/geography";

/* jsdom has no `showModal()` / `close()` on <dialog>: enough for Delete's question. */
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
  window.localStorage.clear();
  useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
  signedInWith(ALL);
  vi.mocked(fetchLocations).mockResolvedValue(MAP);
  vi.mocked(fetchLocationTerritories).mockResolvedValue([]);
  vi.mocked(fetchTerritories).mockResolvedValue(TREE);
});

function boxNamed(name: string) {
  return screen.getByRole("button", { name: new RegExp(`^${name}`) });
}

async function showMap(path = PAGE) {
  const rendered = renderRoute({ path, children: screens });
  await screen.findByRole("button", { name: /^Bangalore/ });
  return rendered;
}

describe("the map", () => {
  it("draws All locations on top, not the organisation, and each location under its parent", async () => {
    await showMap();

    expect(screen.getByRole("heading", { name: "Geography", level: 1 })).toBeInTheDocument();
    const map = screen.getByRole("region", { name: "Geography tree" });
    expect(within(map).getByRole("button", { name: /^All locations/ })).toBeInTheDocument();
    expect(within(map).queryByText(/Organisation|Acme Motors/)).not.toBeInTheDocument();
    expect(boxNamed("Bangalore")).toHaveTextContent("1 territory");
    expect(boxNamed("Delhi")).toHaveTextContent("0 territories");
    // Not counting the top: the toolbar's count and the top's own box.
    expect(screen.getAllByText("5 locations")).toHaveLength(2);
  });

  it("greys New Location without its permission", async () => {
    signedInWith(["admin.geography.view"]);
    await showMap();

    expect(screen.getByRole("button", { name: "New Location" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
  });
});

describe("a location's panel", () => {
  it("opens on its Territories tab, listing what is assigned there", async () => {
    vi.mocked(fetchLocationTerritories).mockResolvedValue([
      { id: "b2", name: "Branch-2", kind: "branch", status: "active", parent_name: "Dealer-1" },
    ]);
    await showMap(`${PAGE}/goa`);

    const panel = await screen.findByRole("complementary", { name: "Goa" });
    expect(within(panel).getByText("Under India")).toBeInTheDocument();
    expect(await within(panel).findByText("Branch-2")).toBeInTheDocument();
    expect(within(panel).getByText("Branch · under Dealer-1")).toBeInTheDocument();
    expect(fetchLocationTerritories).toHaveBeenCalledWith("acme-motors", "goa");
  });

  it("assigns territories: one somewhere else says it moves, one already here is locked", async () => {
    vi.mocked(assignTerritories).mockResolvedValue([]);
    await showMap(`${PAGE}/goa`);
    const panel = await screen.findByRole("complementary", { name: "Goa" });

    fireEvent.click(within(panel).getByRole("button", { name: "+ Assign territories" }));
    const dialog = await screen.findByRole("dialog", { name: "Assign territories" });
    await within(dialog).findByText("Dealer-1 (Dealer)");

    expect(within(dialog).getByText("In Bangalore — moves here")).toBeInTheDocument();
    // Branch-1 and the organisation's own box have none yet.
    expect(within(dialog).getAllByText("No location yet")).toHaveLength(2);
    expect(within(dialog).getByRole("checkbox", { name: /Branch-2/ })).toBeDisabled();
    expect(within(dialog).getByRole("checkbox", { name: /Branch-2/ })).toBeChecked();

    fireEvent.click(within(dialog).getByRole("checkbox", { name: /Dealer-1/ }));
    fireEvent.click(within(dialog).getByRole("checkbox", { name: /Branch-1/ }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Assign (2)" }));

    await waitFor(() =>
      expect(assignTerritories).toHaveBeenCalledWith("acme-motors", "goa", ["d1", "b1"]),
    );
  });

  it("greys + Assign territories without its permission", async () => {
    signedInWith(["admin.geography.view"]);
    await showMap(`${PAGE}/goa`);
    const panel = await screen.findByRole("complementary", { name: "Goa" });

    expect(within(panel).getByRole("button", { name: "+ Assign territories" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
  });

  it("greys Delete while territories are assigned, saying what to do", async () => {
    await showMap(`${PAGE}/goa`);
    const panel = await screen.findByRole("complementary", { name: "Goa" });

    fireEvent.keyDown(within(panel).getByRole("button", { name: "More actions for Goa" }), {
      key: "Enter",
    });
    const menu = await screen.findByRole("menu");

    expect(within(menu).getByRole("menuitem", { name: "Delete" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    expect(menu).toHaveTextContent("assign its territories to another location");
  });

  it("deletes an empty location after asking, then goes back to the map", async () => {
    vi.mocked(deleteLocation).mockResolvedValue(undefined);
    const { router } = await showMap(`${PAGE}/delhi`);
    const panel = await screen.findByRole("complementary", { name: "Delhi" });

    fireEvent.keyDown(within(panel).getByRole("button", { name: "More actions for Delhi" }), {
      key: "Enter",
    });
    fireEvent.click(within(await screen.findByRole("menu")).getByRole("menuitem", { name: "Delete" }));
    fireEvent.click(await screen.findByRole("button", { name: "Delete" }));

    await waitFor(() => expect(deleteLocation).toHaveBeenCalledWith("acme-motors", "delhi"));
    await waitFor(() => expect(router.state.location.pathname).toBe(PAGE));
  });
});

describe("New Location and Edit", () => {
  it("adds a location under the one chosen", async () => {
    vi.mocked(createLocation).mockResolvedValue(place({ id: "mumbai", name: "Mumbai" }));
    const { router } = renderRoute({ path: `${PAGE}/new`, children: screens });
    const name = await screen.findByLabelText(/Location name/);

    fireEvent.change(name, { target: { value: " Mumbai " } });
    fireEvent.change(screen.getByLabelText(/^Under/), { target: { value: "india" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() =>
      expect(createLocation).toHaveBeenCalledWith("acme-motors", {
        name: "Mumbai",
        parent_id: "india",
      }),
    );
    await waitFor(() => expect(router.state.location.pathname).toBe(`${PAGE}/mumbai`));
  });

  it("sends null for the top of the map", async () => {
    vi.mocked(createLocation).mockResolvedValue(place({ id: "usa", name: "USA" }));
    renderRoute({ path: `${PAGE}/new`, children: screens });

    fireEvent.change(await screen.findByLabelText(/Location name/), { target: { value: "USA" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() =>
      expect(createLocation).toHaveBeenCalledWith("acme-motors", { name: "USA", parent_id: null }),
    );
  });

  it("never offers moving a location under itself or what is under it", async () => {
    renderRoute({ path: `${PAGE}/india/edit`, children: screens });
    const parent = await screen.findByLabelText(/^Under/);

    expect(within(parent).getAllByRole("option").map((option) => option.textContent)).toEqual([
      "All locations",
    ]);
  });

  it("shows a taken name on its field", async () => {
    vi.mocked(updateLocation).mockRejectedValue(
      new ApiError({
        type: "about:blank",
        title: "Conflict",
        status: 409,
        code: "location_name_taken",
        detail: "Another location already uses that name.",
        trace_id: "t-1",
      }),
    );
    renderRoute({ path: `${PAGE}/goa/edit`, children: screens });

    fireEvent.change(await screen.findByLabelText(/Location name/), { target: { value: "Delhi" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findByText("Another location already uses that name.")).toBeInTheDocument();
  });
});
