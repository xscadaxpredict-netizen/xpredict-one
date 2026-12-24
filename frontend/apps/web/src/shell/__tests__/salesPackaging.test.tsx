import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as packagesApi from "../../products/inventory/packages/packages";
import { voidPackage } from "../../products/inventory/packages/packages";
import type { PackageRecord } from "../../products/dms/sales/api/types";
import DmsRoutes from "../../products/dms/routes";
import InventoryRoutes from "../../products/inventory/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { me, ownerWithApps } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

function pkg(overrides: Partial<PackageRecord>): PackageRecord {
  return {
    id: "pk1",
    package_no: "PKG/DLM/2627/0001",
    status: "PACKED",
    sales_order_id: "o1",
    order_no: "OC/DLM/26-27/0001",
    order_date: "2026-12-01",
    customer_id: "c1",
    customer_name: "Acme Foods",
    contact_person: "Ravi",
    phone: "9876543210",
    from_company_name: "Delhi Motors",
    from_address: "Mumbai",
    from_phone: "",
    package_date: "2026-12-03",
    shipping_address: "Plot 1, Pune",
    notes: "Handle with care",
    items: [
      {
        id: "pi1",
        order_item_id: "oi1",
        description: "RO Pump",
        hsn_code: "8413",
        unit: "nos",
        quantity: 2,
      },
    ],
    total_quantity: 2,
    packed_at: "2026-12-03T10:00:00Z",
    voided_at: null,
    void_reason: "",
    created_at: "2026-12-03T10:00:00Z",
    updated_at: "2026-12-03T10:00:00Z",
    ...overrides,
  };
}

const PACKAGES: PackageRecord[] = [
  pkg({ id: "pk1", package_no: "PKG/DLM/2627/0001", status: "PACKED" }),
  pkg({
    id: "pk2",
    package_no: "PKG/DLM/2627/0002",
    status: "VOID",
    customer_name: "Old Mill",
    void_reason: "Damaged box",
  }),
];

vi.mock("../../products/inventory/packages/packages", async (importOriginal) => ({
  ...(await importOriginal<typeof packagesApi>()),
  fetchPackages: vi.fn(() => Promise.resolve(PACKAGES)),
  fetchPackage: vi.fn(() => Promise.resolve(PACKAGES[0])),
  fetchPackableOrders: vi.fn(() => Promise.resolve([])),
  createPackage: vi.fn(() => Promise.resolve(PACKAGES[0])),
  voidPackage: vi.fn(() => Promise.resolve(PACKAGES[1])),
}));

const BASE = "/acme-motors/inventory/logistics/packages";
const screens = [{ path: "dms/*", element: <DmsRoutes /> }, { path: "inventory/*", element: <InventoryRoutes /> }];

describe("Sales -> Packaging", () => {
  beforeEach(() => {
    HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
      this.setAttribute("open", "");
    };
    HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
      this.removeAttribute("open");
      this.dispatchEvent(new Event("close"));
    };
    vi.clearAllMocks();
    vi.mocked(fetchMe).mockResolvedValue(me({ memberships: [ownerWithApps("inventory")] }));
    useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
  });

  it("lists packages and filters void via URL", async () => {
    renderRoute({ path: BASE, children: screens });
    const table = await screen.findByRole("table");
    expect(within(table).getByText("PKG/DLM/2627/0001")).toBeInTheDocument();
    expect(within(table).getByText("PKG/DLM/2627/0002")).toBeInTheDocument();
  });

  it("filters to void packages via URL", async () => {
    renderRoute({ path: `${BASE}?status=VOID`, children: screens });
    const table = await screen.findByRole("table");
    expect(within(table).queryByText("PKG/DLM/2627/0001")).not.toBeInTheDocument();
    expect(within(table).getByText("PKG/DLM/2627/0002")).toBeInTheDocument();
  });

  it("opens the side panel, prints slip, and voids with reason", async () => {
    renderRoute({ path: `${BASE}/pk1`, children: screens });
    const panel = await screen.findByRole("complementary", { name: "PKG/DLM/2627/0001" });
    expect(within(panel).getByText("OC/DLM/26-27/0001")).toBeInTheDocument();

    fireEvent.click(within(panel).getByRole("tab", { name: "Items (1)" }));
    expect(within(panel).getByText("RO Pump")).toBeInTheDocument();

    fireEvent.keyDown(
      within(panel).getByRole("button", { name: "More actions for PKG/DLM/2627/0001" }),
      { key: "Enter" },
    );
    fireEvent.click(await screen.findByRole("menuitem", { name: "Void" }));

    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText(/Reason/), { target: { value: "Wrong qty" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Void package" }));

    await waitFor(() => {
      expect(voidPackage).toHaveBeenCalledWith("acme-motors", "pk1", "Wrong qty");
    });
  });
});
