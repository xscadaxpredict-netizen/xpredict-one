/**
 * Inventory -> SHIPMENTS & DELIVERY (2026-12-23): shipping a package issues its delivery
 * challan; the paper carries what GST Rule 55 asks, in three marked copies; transport
 * details may still be filled in on the road.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as movementApi from "../../products/inventory/api/movement";
import {
  fetchShipments,
  shipPackage,
  updateTransport,
  type Challan,
  type Shipment,
  type ShippablePackage,
} from "../../products/inventory/api/movement";
import InventoryRoutes from "../../products/inventory/routes";
import { renderRoute } from "./harness";
import { appAccess, me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
}));
vi.mock("../../products/inventory/api/movement", async (importOriginal) => ({
  ...(await importOriginal<typeof movementApi>()),
  fetchShipments: vi.fn(),
  shipPackage: vi.fn(),
  updateTransport: vi.fn(),
}));

const CHALLAN: Challan = {
  consignor: {
    name: "Sirish Motors",
    address: "Bengaluru",
    state: "Karnataka",
    state_code: "29",
    gstin: "29AAACH7409R1ZX",
    pan: "AAACH7409R",
    phone: "",
    email: "",
  },
  consignee: {
    name: "Xpredict labs",
    gstin: "29AACCM6536A1ZN",
    billing_address: "Hesarghatta",
    shipping_address: "Hesarghatta",
    contact_person: "",
    phone: "",
  },
  place_of_supply: "Karnataka",
  place_of_supply_code: "29",
  is_supply: true,
  tax_mode: "INTRA",
  order_no: "OC/1",
  order_date: "2026-12-03",
  customer_reference: "",
  invoice_no: "",
  invoice_date: null,
  lines: [
    {
      description: "STP machine",
      hsn: "8421",
      quantity: 1,
      unit: "nos",
      rate: "600000.00",
      taxable: "600000.00",
      gst_rate: "18.00",
      cgst: "54000.00",
      sgst: "54000.00",
      igst: "0.00",
      total: "708000.00",
    },
  ],
  subtotal: "600000.00",
  cgst: "54000.00",
  sgst: "54000.00",
  igst: "0.00",
  round_off: "0.00",
  total: "708000.00",
};

const SHIPMENT = {
  id: "s1",
  status: "SHIPPED",
  shipped_on: "2026-12-23",
  challan_no: "DC/SIM/2627/0001",
  challan: CHALLAN,
  reason_label: "Supply",
  mode: "ROAD",
  mode_label: "Road",
  transporter: "VRL",
  transporter_id: "",
  vehicle_no: "",
  lr_no: "",
  lr_date: null,
  eway_bill_no: "",
  eway_bill_needed: true,
  boxes: null,
  weight: "",
  notes: "",
  delivered_on: null,
  received_by: "",
} as unknown as Shipment;

const pkg = (id: string, shipment: Shipment | null) =>
  ({
    id,
    package_no: `PKG/${id}`,
    order_no: "OC/1",
    customer_name: "Xpredict labs",
    items: [],
    shipment,
    cancelled_challans: [],
  }) as unknown as ShippablePackage;

function open() {
  const base = ownerMembership();
  vi.mocked(fetchMe).mockResolvedValue(
    me({ memberships: [{ ...base, apps: [...base.apps, appAccess("inventory")] }] }),
  );
  return renderRoute({
    path: `/${base.org_slug}/inventory/logistics/shipments`,
    children: [{ path: "inventory/*", element: <InventoryRoutes /> }],
  });
}

beforeEach(() => {
  /* jsdom has no `showModal()` / `close()` on <dialog>. */
  HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
    this.removeAttribute("open");
  };
  vi.clearAllMocks();
  vi.mocked(fetchShipments).mockResolvedValue([pkg("1", SHIPMENT), pkg("2", null)]);
  vi.mocked(shipPackage).mockResolvedValue(SHIPMENT);
  vi.mocked(updateTransport).mockResolvedValue(SHIPMENT);
});

const choose = async (row: string, item: string) => {
  fireEvent.keyDown(await screen.findByRole("button", { name: `More actions for ${row}` }), {
    key: "Enter",
  });
  fireEvent.click(await screen.findByRole("menuitem", { name: item }));
};

describe("Shipments", () => {
  it("prints the challan in three marked copies with both GSTINs, HSN and tax", async () => {
    open();
    fireEvent.click(await screen.findByRole("button", { name: "DC/SIM/2627/0001" }));
    const paper = await screen.findByRole("dialog");
    const copies = within(paper).getAllByRole("article");
    expect(copies).toHaveLength(3);
    for (const text of [
      "ORIGINAL FOR CONSIGNEE",
      "DELIVERY CHALLAN",
      "GSTIN: 29AAACH7409R1ZX",
      "GSTIN: 29AACCM6536A1ZN",
      "Karnataka (29)",
      "8421",
      "54,000.00",
      "7,08,000.00",
      "To be issued after delivery",
    ])
      expect(copies[0]).toHaveTextContent(text);
    expect(copies[2]).toHaveTextContent("TRIPLICATE FOR CONSIGNER");
  });

  it("ships a package with why and how it moves", async () => {
    open();
    await choose("PKG/2", "Ship");
    fireEvent.change(screen.getByLabelText("Reason for transport"), {
      target: { value: "JOB_WORK" },
    });
    fireEvent.change(screen.getByLabelText("Vehicle number"), { target: { value: "KA03" } });
    fireEvent.click(screen.getByRole("button", { name: "Ship and issue challan" }));
    await waitFor(() => expect(shipPackage).toHaveBeenCalled());
    expect(vi.mocked(shipPackage).mock.calls[0]![1]).toBe("2");
    expect(vi.mocked(shipPackage).mock.calls[0]![2]).toMatchObject({
      reason: "JOB_WORK",
      vehicle_no: "KA03",
      lr_date: null,
      boxes: null,
    });
  });

  it("asks for the e-way bill over the limit, and takes it on the road", async () => {
    open();
    expect(await screen.findByText(/E-way bill needed/)).toBeInTheDocument();
    await choose("PKG/1", "Edit transport details");
    expect(screen.queryByLabelText("Reason for transport")).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("E-way bill number"), {
      target: { value: "123456789012" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(updateTransport).toHaveBeenCalled());
    expect(vi.mocked(updateTransport).mock.calls[0]![2]).toMatchObject({
      eway_bill_no: "123456789012",
      transporter: "VRL",
    });
  });
});
