/**
 * DMS -> Services -> Assets (the owner, 2026-12-01): one installed machine per
 * asset. Its own sidebar section after Sales, the list format, the side panel,
 * and New / Edit Asset on their own page -- the item picked from goods items,
 * a customer and / or contact (a contact brings its customer), and the address
 * filled from the customer's shipping address.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as assetsApi from "../../products/dms/services/assets/api/assets";
import type * as requestsApi from "../../products/dms/services/requests/api/requests";
import { fetchRequests } from "../../products/dms/services/requests/api/requests";
import {
  createAsset,
  deleteAsset,
  updateAsset,
  type Asset,
  type CustomerChoice,
  type ContactChoice,
  type ItemChoice,
} from "../../products/dms/services/assets/api/assets";
import { ApiError } from "@xpredict/api-client";
import DmsRoutes from "../../products/dms/routes";
import { useUiStore } from "../../stores/uiStore";
import { createCustomer } from "../../products/dms/sales/api/customers";
import type * as customersApi from "../../products/dms/sales/api/customers";
import { renderRoute } from "./harness";
import { me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

const NO_ADDRESS = { street1: "", street2: "", city: "", state: "", zip_code: "", country: "" };

function asset(overrides: Partial<Asset>): Asset {
  return {
    id: "a1",
    name: "Narang RO – Peenya",
    item: { id: "i1", name: "RO Plant 1000 LPH", item_code: "RO-1000" },
    serial_number: "RO1K-0042",
    customer: { id: "c1", name: "Narang Plastics" },
    contact: { id: "p1", name: "Priya" },
    party_name: "Narang Plastics",
    address: { ...NO_ADDRESS, street1: "Plot 4", city: "Bengaluru", zip_code: "560058" },
    installed_on: "2026-01-12",
    warranty_expires_on: "2027-01-11",
    in_warranty: true,
    amc: {
      plan: { id: "m1", amc_no: "AMC/HO/26-27/0001" },
      state: "ACTIVE",
      plan_type: { id: "t-comp", name: "Comprehensive", covers_parts: true },
      start_date: "2026-04-01",
      end_date: "2027-03-31",
    },
    status: "ACTIVE",
    notes: "Roof-top",
    territory_id: "t1",
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-01T10:00:00Z",
    ...overrides,
  };
}

const ASSETS: Asset[] = [
  asset({}),
  asset({
    id: "a2",
    name: "VRK RO",
    item: { id: "i2", name: "RO Plant 500 LPH", item_code: "" },
    serial_number: null,
    customer: { id: "c2", name: "Walk-in Ravi" },
    contact: { id: "p2", name: "Ravi" },
    party_name: "Walk-in Ravi",
    address: { ...NO_ADDRESS, city: "Hosur" },
    installed_on: "2022-02-01",
    warranty_expires_on: "2023-02-01",
    in_warranty: false,
    amc: null,
    status: "INACTIVE",
    notes: "",
  }),
];

const ITEM_CHOICES: ItemChoice[] = [
  { id: "i1", name: "RO Plant 1000 LPH", item_code: "RO-1000", unit: "nos" },
];
const COMPANY_CHOICES: CustomerChoice[] = [
  {
    id: "c1",
    name: "Narang Plastics",
    shipping_address: { ...NO_ADDRESS, street1: "Plot 4", city: "Bengaluru", zip_code: "560058" },
  },
];
const CONTACT_CHOICES: ContactChoice[] = [
  { id: "p1", name: "Priya", customer: { id: "c1", name: "Narang Plastics" } },
  { id: "p2", name: "Walk-in Ravi", customer: { id: "c2", name: "Walk-in Ravi" } },
];

vi.mock("../../products/dms/services/assets/api/assets", async (importOriginal) => ({
  ...(await importOriginal<typeof assetsApi>()),
  fetchAssets: vi.fn(() => Promise.resolve(ASSETS)),
  fetchItemChoices: vi.fn(() => Promise.resolve(ITEM_CHOICES)),
  fetchCustomerChoices: vi.fn(() => Promise.resolve(COMPANY_CHOICES)),
  fetchContactChoices: vi.fn(() => Promise.resolve(CONTACT_CHOICES)),
  createAsset: vi.fn(() => Promise.resolve({ ...ASSETS[0]!, id: "a9" })),
  updateAsset: vi.fn(() => Promise.resolve(ASSETS[0])),
  deleteAsset: vi.fn(() => Promise.resolve(undefined)),
}));

// The asset panel's Requests tab reads the Requests list, narrowed to the asset.
vi.mock("../../products/dms/services/requests/api/requests", async (importOriginal) => ({
  ...(await importOriginal<typeof requestsApi>()),
  fetchRequests: vi.fn(() =>
    Promise.resolve([
      {
        id: "r1",
        request_no: "REQ/HO/26-27/0001",
        summary: "RO not producing water",
        status: "IN_PROGRESS",
        created_at: "2026-11-18T10:00:00Z",
      },
    ]),
  ),
}));

vi.mock("../../products/dms/sales/api/customers", async (importOriginal) => ({
  ...(await importOriginal<typeof customersApi>()),
  createCustomer: vi.fn(),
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
const BASE = "/acme-motors/dms/services/assets";
const ALL = ["dms.asset.view", "dms.asset.create", "dms.asset.update", "dms.asset.delete"];

/** `hide`: section codes `/me` leaves out of the tree (it sends only what they may see). */
function signedInWith(permissions: string[], hide: string[] = []) {
  const owner = ownerMembership();
  vi.mocked(fetchMe).mockResolvedValue(
    me({
      memberships: [
        {
          ...owner,
          apps: owner.apps.map((app) =>
            app.key === "dms"
              ? {
                  ...app,
                  permissions,
                  modules: app.modules.map((module) => ({
                    ...module,
                    sub_modules: module.sub_modules.filter((sub) => !hide.includes(sub.code)),
                  })),
                }
              : app,
          ),
        },
      ],
    }),
  );
}

beforeEach(() => {
  // jsdom has no `showModal()` / `close()` on <dialog>: enough for Delete's question.
  HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
    this.removeAttribute("open");
    this.dispatchEvent(new Event("close"));
  };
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

async function pick(inputId: string, option: RegExp) {
  const box = document.getElementById(inputId)!;
  fireEvent.focus(box);
  fireEvent.mouseDown(await screen.findByRole("option", { name: option }));
}

describe("Services in the sidebar", () => {
  it("is its own section after Sales, with Assets", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    const sales = screen.getByRole("button", { name: "Sales" });
    const services = screen.getByRole("button", { name: "Services" });
    expect(sales.compareDocumentPosition(services) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.getByRole("link", { name: "Assets" })).toBeInTheDocument();
  });
});

describe("the Assets list", () => {
  it("shows the item, whose it is, installed, warranty and status", async () => {
    renderRoute({ path: BASE, children: screens });

    const table = await screen.findByRole("table");
    expect(within(table).getAllByRole("columnheader").map((th) => th.textContent)).toEqual([
      "Asset",
      "Item",
      "Company / Contact",
      "Installed",
      "Warranty",
      "AMC",
      "Status",
      "Actions",
    ]);
    const narang = within(table).getByRole("rowheader", { name: /Narang RO/ }).closest("tr")!;
    expect(within(narang).getByText("RO1K-0042")).toBeInTheDocument();
    expect(within(narang).getByText("Under warranty")).toBeInTheDocument();
    // Under AMC, of which type, till when and how often (2026-12-04).
    expect(within(narang).getByText("Comprehensive")).toBeInTheDocument();
    // The contract only (the split, 2026-12-07): how often comes with Scheduled Maintenance.
    expect(within(narang).getByText("Till 31 Mar 2027")).toBeInTheDocument();
    const vrk = within(table).getByRole("rowheader", { name: /VRK RO/ }).closest("tr")!;
    expect(within(vrk).getByText("No serial number")).toBeInTheDocument();
    expect(within(vrk).getByText("Walk-in Ravi")).toBeInTheDocument();
    expect(within(vrk).getByText("Warranty ended")).toBeInTheDocument();
    expect(within(vrk).getByText("Inactive")).toBeInTheDocument();
    expect(within(vrk).getByText("No AMC")).toBeInTheDocument();
  });

  it("filters by AMC cover (2026-12-04)", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "under_amc" } });
    expect(rows()).toEqual([expect.stringContaining("Narang RO")]);
    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "no_amc" } });
    expect(rows()).toEqual([expect.stringContaining("VRK RO")]);
  });

  it("filters by status and warranty, and is searched from the topbar", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "warranty_ended" } });
    expect(rows()).toEqual([expect.stringContaining("VRK RO")]);
    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "active" } });
    expect(rows()).toEqual([expect.stringContaining("Narang RO")]);

    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "all" } });
    fireEvent.change(screen.getByPlaceholderText("Search assets"), { target: { value: "hosur" } });
    expect(rows()).toEqual([expect.stringContaining("VRK RO")]);
  });

  it("opens an asset beside the list at its own address", async () => {
    renderRoute({ path: `${BASE}/a1`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "Narang RO – Peenya" });
    expect(within(panel).getByText("RO Plant 1000 LPH (RO-1000)")).toBeInTheDocument();
    expect(within(panel).getByText("Plot 4, Bengaluru 560058")).toBeInTheDocument();
    expect(within(panel).getByText("Roof-top")).toBeInTheDocument();
  });

  it("answers whether it is under AMC, which type and the period", async () => {
    renderRoute({ path: `${BASE}/a1`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "Narang RO – Peenya" });
    const amc = within(panel).getByRole("heading", { name: "AMC" }).closest("section")!;
    const fact = (label: string) =>
      within(amc).getByText(label).closest("div")!.querySelector("dd")!.textContent;
    expect(fact("Under AMC")).toBe("Yes");
    expect(fact("AMC type")).toBe("Comprehensive (labour and parts)");
    expect(fact("Period")).toBe("01 Apr 2026 – 31 Mar 2027");
    expect(within(amc).queryByText("Service interval")).not.toBeInTheDocument();
    expect(within(amc).getByRole("link", { name: "AMC/HO/26-27/0001" })).toHaveAttribute(
      "href",
      "/acme-motors/dms/services/amc-plans/m1",
    );
  });

  it("says when a machine is not under AMC", async () => {
    renderRoute({ path: `${BASE}/a2`, children: screens });
    const panel = await screen.findByRole("complementary", { name: "VRK RO" });
    expect(within(panel).getByText("Not under AMC.")).toBeInTheDocument();
  });

  it("shows the machine's requests in its own tab", async () => {
    signedInWith([...ALL, "dms.request.view"]);
    renderRoute({ path: `${BASE}/a1`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "Narang RO – Peenya" });
    fireEvent.click(await within(panel).findByRole("tab", { name: "Requests (1)" }));

    expect(within(panel).getByRole("link", { name: "REQ/HO/26-27/0001" })).toHaveAttribute(
      "href",
      "/acme-motors/dms/services/requests/r1",
    );
    expect(within(panel).getByText("In Progress")).toBeInTheDocument();
    expect(vi.mocked(fetchRequests).mock.calls[0]![1]).toEqual({ asset_id: "a1" });
  });

  it("says so, and asks nothing, without dms.request.view", async () => {
    signedInWith(ALL, ["request"]);
    renderRoute({ path: `${BASE}/a1`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "Narang RO – Peenya" });
    fireEvent.click(within(panel).getByRole("tab", { name: "Requests" }));

    expect(
      within(panel).getByText("You do not have access to service requests."),
    ).toBeInTheDocument();
    expect(fetchRequests).not.toHaveBeenCalled();
  });

  it("deletes an asset from its ⋮ after asking", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.keyDown(screen.getByRole("button", { name: "More actions for VRK RO" }), {
      key: "Enter",
    });
    const menu = await screen.findByRole("menu");
    fireEvent.click(within(menu).getByRole("menuitem", { name: "Delete" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Delete" }));

    await waitFor(() => expect(deleteAsset).toHaveBeenCalled());
    expect(vi.mocked(deleteAsset).mock.calls[0]![1]).toBe("a2");
  });

  it("greys New Asset without dms.asset.create", async () => {
    signedInWith(["dms.asset.view"]);
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    expect(screen.getByRole("button", { name: /New Asset/ })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
  });

  it("is not there without dms.asset.view", async () => {
    signedInWith(["dms.enquiry.view"]);
    renderRoute({ path: "/acme-motors/dms/sales/enquiries", children: screens });

    await screen.findByRole("link", { name: "Home" });
    expect(screen.queryByRole("link", { name: "Assets" })).not.toBeInTheDocument();
  });
});

describe("New Asset, on its own page", () => {
  it("saves the item, the customer with its shipping address, and the installation date", async () => {
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Asset" });

    fireEvent.change(screen.getByLabelText(/Asset name/), {
      target: { value: "Narang RO – Hosur" },
    });
    await pick("asset-item", /RO Plant 1000 LPH/);
    await pick("asset-customer", /Narang Plastics/);
    // The customer's shipping address fills the empty address.
    expect(screen.getByLabelText("Street 1")).toHaveValue("Plot 4");
    expect(screen.getByLabelText("City")).toHaveValue("Bengaluru");
    fireEvent.change(screen.getByLabelText("City"), { target: { value: "Hosur" } });
    fireEvent.change(screen.getByLabelText("Serial number"), { target: { value: "RO1K-0043" } });
    fireEvent.change(screen.getByLabelText("Installed on"), { target: { value: "2026-12-01" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Asset" }));

    await waitFor(() => expect(createAsset).toHaveBeenCalled());
    expect(vi.mocked(createAsset).mock.calls[0]![1]).toMatchObject({
      name: "Narang RO – Hosur",
      item_id: "i1",
      customer_id: "c1",
      contact_id: null,
      serial_number: "RO1K-0043",
      street1: "Plot 4",
      city: "Hosur",
      installed_on: "2026-12-01",
      status: "ACTIVE",
    });
    expect(vi.mocked(createAsset).mock.calls[0]![1]).not.toHaveProperty("warranty_expires_on");
  });

  it("a contact attached to a customer brings the customer", async () => {
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Asset" });

    await pick("asset-contact", /Priya/);

    expect(document.getElementById("asset-customer")).toHaveValue("Narang Plastics");
  });

  it("asks for a name, an item and a customer before sending", async () => {
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Asset" });

    fireEvent.click(screen.getByRole("button", { name: "Save Asset" }));

    expect(await screen.findByText("An asset needs a name.")).toBeInTheDocument();
    expect(screen.getByText("Pick the item this asset is.")).toBeInTheDocument();
    expect(screen.getByText("Pick the customer it belongs to.")).toBeInTheDocument();
    expect(createAsset).not.toHaveBeenCalled();
  });

  it("has no warranty field (the owner, 2026-12-04)", async () => {
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Asset" });

    expect(screen.getByLabelText("Installed on")).toBeInTheDocument();
    expect(screen.queryByLabelText("Warranty until")).not.toBeInTheDocument();
    expect(screen.queryByText(/warranty/i)).not.toBeInTheDocument();
  });

  it("shows a taken serial number under its field", async () => {
    vi.mocked(createAsset).mockRejectedValueOnce(
      new ApiError({
        type: "about:blank",
        title: "Conflict",
        status: 409,
        detail: "Another asset already has the serial number “RO1K-0042”.",
        code: "asset_serial_taken",
        trace_id: "t-1",
      }),
    );
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Asset" });

    fireEvent.change(screen.getByLabelText(/Asset name/), { target: { value: "Copy" } });
    await pick("asset-item", /RO Plant 1000 LPH/);
    await pick("asset-contact", /Walk-in Ravi/);
    fireEvent.change(screen.getByLabelText("Serial number"), { target: { value: "RO1K-0042" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Asset" }));

    expect(
      await screen.findByText("Another asset already has the serial number “RO1K-0042”."),
    ).toBeInTheDocument();
  });
});

describe("Edit Asset", () => {
  it("opens filled in and sends the change", async () => {
    renderRoute({ path: `${BASE}/a1/edit`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "Edit Asset" });

    expect(document.getElementById("asset-item")).toHaveValue("RO Plant 1000 LPH");
    expect(document.getElementById("asset-contact")).toHaveValue("Priya");
    fireEvent.change(screen.getByLabelText("Status"), { target: { value: "INACTIVE" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Asset" }));

    await waitFor(() => expect(updateAsset).toHaveBeenCalled());
    const [, assetId, input] = vi.mocked(updateAsset).mock.calls[0]!;
    expect(assetId).toBe("a1");
    expect(input).toMatchObject({ status: "INACTIVE", item_id: "i1", customer_id: "c1" });
    // Not sent at all, so the asset keeps its warranty date (2027-01-11).
    expect(input).not.toHaveProperty("warranty_expires_on");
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
    signedInWith([...ALL, "dms.customer.create"]);
    vi.mocked(createCustomer).mockResolvedValue(SRI as never);
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Asset" });

    const box = document.getElementById("asset-customer")!;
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
    expect(screen.getByRole("heading", { level: 1, name: "New Asset" })).toBeInTheDocument();
    expect(screen.getByLabelText("City")).toHaveValue("Hebbal");
  });

  it("is not offered to somebody who may not add customers", async () => {
    signedInWith(ALL);
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Asset" });

    const box = document.getElementById("asset-customer")!;
    fireEvent.focus(box);
    fireEvent.change(box, { target: { value: "Sri Water" } });
    expect(screen.queryByRole("option", { name: /Add new customer/ })).not.toBeInTheDocument();
  });
});
