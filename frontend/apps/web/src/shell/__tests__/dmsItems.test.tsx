/**
 * DMS -> Items (the owner, 2026-11-27): its own sidebar section after Home,
 * the list format, and New / Edit Item on their own page -- laid out as
 * Zoho's: the item, then Sales information and Purchase information, each
 * switched on or off. The item code is optional; no category, no specs, no
 * per-item sharing.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as itemsApi from "../../products/dms/items/api/items";
import {
  createItem,
  fetchItems,
  setItemActive,
  type Item,
} from "../../products/dms/items/api/items";
import { ApiError } from "@xpredict/api-client";
import {
  fetchTerritories,
  type Territory,
} from "../../../../../packages/api-client/src/territories/api";
import type * as territoriesApi from "../../../../../packages/api-client/src/territories/api";
import DmsRoutes from "../../products/dms/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

function item(overrides: Partial<Item>): Item {
  return {
    id: "i1",
    name: "RO Membrane 4040",
    item_code: "ITM-0002",
    item_type: "GOODS",
    unit: "nos",
    hsn: "842199",
    image: "",
    is_active: true,
    is_sellable: true,
    base_price: 8500,
    gst_rate: 18,
    sales_description: "Brackish-water RO element",
    is_purchasable: true,
    cost_price: 6100,
    purchase_description: "From the OEM, 2-week lead time",
    track_inventory: false,
    opening_stock: null,
    reorder_point: null,
    stock_on_hand: null,
    quote_count: 4,
    territory_name: "Acme Motors",
    shared: false,
    editable: true,
    created_at: "2026-11-20T10:00:00Z",
    updated_at: "2026-11-20T10:00:00Z",
    ...overrides,
  };
}

const ITEMS: Item[] = [
  // Stock tracked, at or below its reorder point.
  item({
    track_inventory: true,
    opening_stock: "3.00",
    reorder_point: "5.00",
    stock_on_hand: "3.00",
  }),
  item({
    id: "i2",
    name: "AMC Comprehensive",
    item_code: null,
    item_type: "SERVICE",
    unit: "year",
    base_price: 30000,
    hsn: "998719",
    is_purchasable: false,
    cost_price: null,
    purchase_description: "",
    quote_count: 0,
  }),
  item({
    id: "i3",
    name: "Raw membrane sheet",
    item_code: "RAW-01",
    is_sellable: false,
    unit: "metre",
  }),
  item({
    id: "i4",
    name: "STP Skid 5 KLD (old)",
    item_code: "ITM-0004",
    is_active: false,
    is_purchasable: false,
    purchase_description: "",
  }),
];

vi.mock("../../products/dms/items/api/items", async (importOriginal) => ({
  ...(await importOriginal<typeof itemsApi>()),
  fetchItems: vi.fn(() => Promise.resolve(ITEMS)),
  createItem: vi.fn(() => Promise.resolve({ ...ITEMS[0]!, id: "i9" })),
  updateItem: vi.fn(() => Promise.resolve(ITEMS[0])),
  setItemActive: vi.fn(() =>
    Promise.resolve({ ...ITEMS[0]!, is_active: false }),
  ),
}));

// The owner's New Item reads the tree (R3); the package's own file, as its hooks call it.
vi.mock("../../../../../packages/api-client/src/territories/api", async (importOriginal) => ({
  ...(await importOriginal<typeof territoriesApi>()),
  fetchTerritories: vi.fn(() => Promise.resolve([])),
}));

function territory(overrides: Partial<Territory>): Territory {
  return {
    id: "x",
    kind: "dealer",
    name: "",
    parent_id: "t-root",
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
    location: { id: "loc-1", name: "Test Location" },
    ...overrides,
  };
}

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
const BASE = "/acme-motors/dms/items";
const ALL = [
  "dms.item.view",
  "dms.item.create",
  "dms.item.update",
  "dms.item.deactivate",
];

function signedInWith(permissions: string[]) {
  const owner = ownerMembership();
  vi.mocked(fetchMe).mockResolvedValue(
    me({
      memberships: [
        {
          ...owner,
          apps: owner.apps.map((app) =>
            app.key === "dms" ? { ...app, permissions } : app,
          ),
        },
      ],
    }),
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  signedInWith(ALL);
  window.localStorage.clear();
  useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
});

function rows() {
  return within(screen.getByRole("table"))
    .getAllByRole("rowheader")
    .map((row) => row.textContent);
}

describe("Items in the sidebar", () => {
  it("is its own section, right after Home", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    const home = screen.getByRole("link", { name: "Home" });
    const items = screen.getByRole("link", { name: "Items" });
    const sales = screen.getByRole("button", { name: "Sales" });
    expect(
      home.compareDocumentPosition(items) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(
      items.compareDocumentPosition(sales) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
  });

  it("is not there without dms.item.view", async () => {
    signedInWith(["dms.enquiry.create"]);
    renderRoute({
      path: "/acme-motors/dms/sales/enquiries",
      children: screens,
    });

    await screen.findByRole("link", { name: "Home" });
    expect(
      screen.queryByRole("link", { name: "Items" }),
    ).not.toBeInTheDocument();
  });
});

describe("the Items list", () => {
  it("shows type, unit, selling and cost price, status -- no category", async () => {
    renderRoute({ path: BASE, children: screens });

    const table = await screen.findByRole("table");
    expect(
      within(table)
        .getAllByRole("columnheader")
        .map((th) => th.textContent),
    ).toEqual([
      "Item",
      // The owner sees whose each item is (R3).
      "Territory",
      "Type",
      "Unit",
      "Selling price",
      "Cost price",
      "Status",
      "Actions",
    ]);
    const membrane = within(table)
      .getByRole("rowheader", { name: /RO Membrane/ })
      .closest("tr")!;
    expect(within(membrane).getByText("₹ 8,500")).toBeInTheDocument();
    expect(within(membrane).getByText("₹ 6,100")).toBeInTheDocument();
    // The code is optional; a purchase-only item has no selling price.
    const amc = within(table)
      .getByRole("rowheader", { name: /AMC Comprehensive/ })
      .closest("tr")!;
    expect(within(amc).getByText("No code")).toBeInTheDocument();
    const raw = within(table)
      .getByRole("rowheader", { name: /Raw membrane/ })
      .closest("tr")!;
    // Territory (the owner's column, R3), Type, Unit, then the selling price.
    expect(within(raw).getAllByRole("cell")[3]).toHaveTextContent("—");
  });

  it("filters by sellable, purchasable and active, and is searched from the topbar", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.change(screen.getByLabelText("Show"), {
      target: { value: "purchasable" },
    });
    expect(rows()).toEqual([
      expect.stringContaining("RO Membrane"),
      expect.stringContaining("Raw membrane"),
    ]);
    fireEvent.change(screen.getByLabelText("Show"), {
      target: { value: "sellable" },
    });
    expect(rows()).not.toContainEqual(expect.stringContaining("Raw membrane"));
    fireEvent.change(screen.getByLabelText("Show"), {
      target: { value: "inactive" },
    });
    expect(rows()).toEqual([expect.stringContaining("STP Skid 5 KLD")]);

    fireEvent.change(screen.getByLabelText("Show"), {
      target: { value: "all" },
    });
    fireEvent.change(screen.getByPlaceholderText("Search items"), {
      target: { value: "lead time" },
    });
    expect(rows()).toEqual([
      expect.stringContaining("RO Membrane"),
      expect.stringContaining("Raw membrane"),
    ]);
  });

  it("shows no stock: no column, no stock filters (stock left DMS, 2026-12-18)", async () => {
    renderRoute({ path: BASE, children: screens });
    const table = await screen.findByRole("table");

    expect(within(table).queryByRole("columnheader", { name: /Stock/ })).not.toBeInTheDocument();
    expect(within(table).queryByText("Low stock")).not.toBeInTheDocument();
    const show = screen.getByLabelText("Show");
    expect(within(show).queryByRole("option", { name: "Stock tracked" })).not.toBeInTheDocument();
    expect(within(show).queryByRole("option", { name: "Low stock" })).not.toBeInTheDocument();
  });

  it("has no Inventory section in the panel, even for an item tracked before", async () => {
    renderRoute({ path: `${BASE}/i1`, children: screens });

    const panel = await screen.findByRole("complementary", {
      name: "RO Membrane 4040",
    });
    expect(within(panel).queryByRole("region", { name: "Inventory" })).not.toBeInTheDocument();
  });

  it("opens an item beside the list with sales and purchase information", async () => {
    renderRoute({ path: `${BASE}/i1`, children: screens });

    const panel = await screen.findByRole("complementary", {
      name: "RO Membrane 4040",
    });
    expect(within(panel).getByText("4 quotes")).toBeInTheDocument();
    const sales = within(panel).getByRole("region", {
      name: "Sales information",
    });
    expect(
      within(sales).getByText("Brackish-water RO element"),
    ).toBeInTheDocument();
    const purchase = within(panel).getByRole("region", {
      name: "Purchase information",
    });
    expect(within(purchase).getByText("₹ 6,100")).toBeInTheDocument();
    expect(
      within(purchase).getByText("From the OEM, 2-week lead time"),
    ).toBeInTheDocument();
  });

  it("says when an item is not sold", async () => {
    renderRoute({ path: `${BASE}/i3`, children: screens });

    const panel = await screen.findByRole("complementary", {
      name: "Raw membrane sheet",
    });
    expect(
      within(panel).getByText("Not sold: never offered on quotes."),
    ).toBeInTheDocument();
  });

  it("marks an item inactive from its ⋮", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.keyDown(
      screen.getByRole("button", { name: "More actions for RO Membrane 4040" }),
      {
        key: "Enter",
      },
    );
    const menu = await screen.findByRole("menu");
    fireEvent.click(
      within(menu).getByRole("menuitem", { name: "Mark inactive" }),
    );

    await waitFor(() => expect(setItemActive).toHaveBeenCalled());
    expect(vi.mocked(setItemActive).mock.calls[0]!.slice(1)).toEqual([
      "i1",
      false,
    ]);
  });
});

describe("New Item, on its own page", () => {
  it("has the item, then sales and purchase information; no category or specs", async () => {
    renderRoute({ path: `${BASE}/new`, children: screens });

    expect(
      await screen.findByRole("heading", { level: 1, name: "New Item" }),
    ).toBeInTheDocument();
    expect(screen.queryByLabelText(/Category/)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/Specs/)).not.toBeInTheDocument();
    expect(
      screen.getByRole("checkbox", { name: "Sales information" }),
    ).toBeChecked();
    expect(
      screen.getByRole("checkbox", { name: "Purchase information" }),
    ).not.toBeChecked();
    // A section's fields appear only while it is ticked, and go when unticked.
    expect(screen.queryByLabelText(/Cost price/)).not.toBeInTheDocument();
    expect(
      screen.queryByLabelText("Purchase description"),
    ).not.toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("checkbox", { name: "Purchase information" }),
    );
    expect(screen.getByLabelText(/Cost price/)).toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("checkbox", { name: "Sales information" }),
    );
    expect(screen.queryByLabelText(/Selling price/)).not.toBeInTheDocument();
  });

  it("saves both sections and opens the item", async () => {
    const { router } = renderRoute({
      path: `${BASE}/new?back=${encodeURIComponent(BASE)}`,
      children: screens,
    });
    await screen.findByRole("heading", { level: 1, name: "New Item" });

    fireEvent.change(screen.getByLabelText(/^Name/), {
      target: { value: "Dosing Pump" },
    });
    fireEvent.change(screen.getByLabelText(/Selling price/), {
      target: { value: "14200" },
    });
    fireEvent.change(screen.getByLabelText("Sales description"), {
      target: { value: "For chlorine" },
    });
    fireEvent.click(
      screen.getByRole("checkbox", { name: "Purchase information" }),
    );
    fireEvent.change(screen.getByLabelText(/Cost price/), {
      target: { value: "9000" },
    });
    fireEvent.change(screen.getByLabelText("Purchase description"), {
      target: { value: "From Prominent" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save Item" }));

    await waitFor(() => expect(createItem).toHaveBeenCalled());
    expect(vi.mocked(createItem).mock.calls[0]![1]).toMatchObject({
      name: "Dosing Pump",
      is_sellable: true,
      base_price: "14200",
      gst_rate: "18",
      sales_description: "For chlorine",
      is_purchasable: true,
      cost_price: "9000",
      purchase_description: "From Prominent",
    });
    await waitFor(() =>
      expect(router.state.location.pathname).toBe(`${BASE}/i9`),
    );
  });

  it("needs at least one section, and a price for each that is on", async () => {
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Item" });

    fireEvent.change(screen.getByLabelText(/^Name/), {
      target: { value: "Nothing" },
    });
    fireEvent.click(
      screen.getByRole("checkbox", { name: "Sales information" }),
    );
    fireEvent.click(screen.getByRole("button", { name: "Save Item" }));
    expect(
      await screen.findByText(
        "Tick Sales information, Purchase information, or both.",
      ),
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("checkbox", { name: "Purchase information" }),
    );
    fireEvent.click(screen.getByRole("button", { name: "Save Item" }));
    expect(
      await screen.findByText("Give the cost price, 0 or more."),
    ).toBeInTheDocument();
    expect(createItem).not.toHaveBeenCalled();
  });

  it("needs a unit for goods; a service may have none", async () => {
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Item" });

    fireEvent.change(screen.getByLabelText(/^Name/), {
      target: { value: "Site visit" },
    });
    fireEvent.change(screen.getByLabelText(/Selling price/), {
      target: { value: "1500" },
    });
    fireEvent.click(screen.getByRole("radio", { name: "Service" }));
    fireEvent.change(screen.getByLabelText(/^Unit/), { target: { value: "" } });
    // Back to goods with no unit: refused before sending.
    fireEvent.click(screen.getByRole("radio", { name: "Goods" }));
    fireEvent.click(screen.getByRole("button", { name: "Save Item" }));
    expect(await screen.findByText("Goods need a unit.")).toBeInTheDocument();
    expect(createItem).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("radio", { name: "Service" }));
    fireEvent.click(screen.getByRole("button", { name: "Save Item" }));
    await waitFor(() => expect(createItem).toHaveBeenCalled());
    expect(vi.mocked(createItem).mock.calls[0]![1]).toMatchObject({
      item_type: "SERVICE",
      unit: "",
    });
  });

  it("asks nothing about stock and sends no stock figures (stock left DMS)", async () => {
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Item" });

    expect(
      screen.queryByRole("checkbox", { name: "Track inventory for this item" }),
    ).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/Opening stock/)).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/^Name/), {
      target: { value: "Filter cartridge" },
    });
    fireEvent.change(screen.getByLabelText(/Selling price/), {
      target: { value: "450" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save Item" }));

    await waitFor(() => expect(createItem).toHaveBeenCalled());
    const sent = vi.mocked(createItem).mock.calls[0]![1];
    expect(sent).not.toHaveProperty("track_inventory");
    expect(sent).not.toHaveProperty("opening_stock");
    expect(sent).not.toHaveProperty("reorder_point");
  });

  it("shows a taken code on the code field", async () => {
    vi.mocked(createItem).mockRejectedValueOnce(
      new ApiError({
        type: "about:blank",
        title: "Conflict",
        status: 409,
        detail: "Another item already has the code “ITM-0002”.",
        code: "item_code_taken",
        trace_id: "",
      }),
    );
    renderRoute({ path: `${BASE}/new`, children: screens });

    fireEvent.change(await screen.findByLabelText(/^Name/), {
      target: { value: "Copy" },
    });
    fireEvent.change(screen.getByLabelText("Item code (SKU)"), {
      target: { value: "itm-0002" },
    });
    fireEvent.change(screen.getByLabelText(/Selling price/), {
      target: { value: "1" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save Item" }));

    const code = screen.getByLabelText("Item code (SKU)");
    await waitFor(() => expect(code).toHaveAttribute("aria-invalid", "true"));
  });

  it("opens Edit filled in, both sections", async () => {
    renderRoute({ path: `${BASE}/i1/edit`, children: screens });

    expect(
      await screen.findByRole("heading", { level: 1, name: "Edit Item" }),
    ).toBeInTheDocument();
    expect(screen.getByLabelText(/^Name/)).toHaveValue("RO Membrane 4040");
    expect(screen.getByLabelText(/Selling price/)).toHaveValue("8500");
    expect(
      screen.getByRole("checkbox", { name: "Purchase information" }),
    ).toBeChecked();
    expect(screen.getByLabelText(/Cost price/)).toHaveValue("6100");
  });

  it("keeps an item tracked before as goods, and sends no stock on Edit", async () => {
    const { updateItem } = await import("../../products/dms/items/api/items");
    renderRoute({ path: `${BASE}/i1/edit`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "Edit Item" });

    expect(screen.queryByLabelText(/Reorder point/)).not.toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Service" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Save Item" }));

    await waitFor(() => expect(updateItem).toHaveBeenCalled());
    const sent = vi.mocked(updateItem).mock.calls[0]![2];
    expect(sent).not.toHaveProperty("track_inventory");
    expect(sent).not.toHaveProperty("opening_stock");
    expect(sent).not.toHaveProperty("reorder_point");
  });
});

describe("items belong to a territory (R3)", () => {
  it("tags a shared item, and greys changing it when it is read-only here", async () => {
    vi.mocked(fetchItems).mockResolvedValue([
      item({ id: "i9", name: "Shared membrane", shared: true, editable: false }),
    ]);
    renderRoute({ path: BASE, children: screens });
    const table = await screen.findByRole("table");

    const row = within(table).getByRole("rowheader", { name: /Shared membrane/ }).closest("tr")!;
    expect(within(row).getByText("Shared")).toBeInTheDocument();
    fireEvent.keyDown(
      screen.getByRole("button", { name: "More actions for Shared membrane" }),
      { key: "Enter" },
    );
    const menu = await screen.findByRole("menu");
    expect(within(menu).getByRole("menuitem", { name: "Edit" })).toHaveAttribute(
      "data-disabled",
    );
  });

  it("lets the owner file a new item at a territory, never shared there", async () => {
    vi.mocked(fetchTerritories).mockResolvedValue([
      territory({ id: "t-root", name: "Acme Motors", is_root: true, kind: "organisation" }),
      territory({ id: "t-north", name: "North", kind: "dealer" }),
    ]);
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("option", { name: "North (Dealer)" });

    expect(screen.getByRole("checkbox", { name: "Shared with every territory" })).toBeChecked();
    fireEvent.change(screen.getByLabelText("Territory"), { target: { value: "t-north" } });
    expect(
      screen.queryByRole("checkbox", { name: "Shared with every territory" }),
    ).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/^Name/), { target: { value: "North visit" } });
    fireEvent.change(screen.getByLabelText(/Selling price/), { target: { value: "50" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Item" }));

    await waitFor(() => expect(createItem).toHaveBeenCalled());
    const sent = vi.mocked(createItem).mock.calls[0]![1];
    expect(sent).toMatchObject({ territory: "t-north" });
    expect(sent.shared).toBeUndefined();
  });

  it("shares an organisation item by default, and says why a name is taken", async () => {
    vi.mocked(fetchTerritories).mockResolvedValue([
      territory({ id: "t-root", name: "Acme Motors", is_root: true, kind: "organisation" }),
    ]);
    vi.mocked(createItem).mockRejectedValueOnce(
      new ApiError({
        type: "about:blank",
        title: "Conflict",
        status: 409,
        detail: "Another item here is already named Pump.",
        code: "item_name_taken",
        trace_id: "",
      }),
    );
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("checkbox", { name: "Shared with every territory" });

    fireEvent.change(screen.getByLabelText(/^Name/), { target: { value: "Pump" } });
    fireEvent.change(screen.getByLabelText(/Selling price/), { target: { value: "50" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Item" }));

    await waitFor(() => expect(createItem).toHaveBeenCalled());
    expect(vi.mocked(createItem).mock.calls[0]![1]).toMatchObject({ shared: true });
    const name = screen.getByLabelText(/^Name/);
    await waitFor(() => expect(name).toHaveAttribute("aria-invalid", "true"));
  });
});
