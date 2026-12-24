/**
 * Inventory -> PURCHASE RECEIVES (2026-12-23): a sent order waits under To receive;
 * Receive goods starts with everything accepted, moves what is rejected, and refuses more
 * than is still to come or a rejection with no reason before anything is sent.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as movementApi from "../../products/inventory/api/movement";
import {
  createReceive,
  fetchReceivableOrders,
  fetchReceives,
  type GoodsReceive,
  type ReceivableOrder,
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
  fetchReceivableOrders: vi.fn(),
  fetchReceives: vi.fn(),
  createReceive: vi.fn(),
}));

const ORDER: ReceivableOrder = {
  id: "po1",
  po_no: "PO/PUN/2627/0001",
  po_date: "2026-12-20",
  expected_delivery_date: null,
  vendor_name: "Apex Pumps",
  receive_status: "PARTIALLY_RECEIVED",
  lines: [
    {
      purchase_order_item_id: "l1",
      item_id: "i1",
      item_name: "Pump",
      item_code: "P-1",
      unit: "nos",
      tracked: true,
      ordered: 10,
      accepted: 4,
      rejected: 0,
      pending: 6,
    },
  ],
};

function open(path: string) {
  const base = ownerMembership();
  vi.mocked(fetchMe).mockResolvedValue(
    me({ memberships: [{ ...base, apps: [...base.apps, appAccess("inventory")] }] }),
  );
  return renderRoute({
    path: `/${base.org_slug}/inventory/${path}`,
    children: [{ path: "inventory/*", element: <InventoryRoutes /> }],
  });
}

beforeEach(() => {
  vi.mocked(fetchReceivableOrders).mockResolvedValue([ORDER]);
  vi.mocked(fetchReceives).mockResolvedValue([]);
  vi.mocked(createReceive).mockReset();
});

describe("Purchase Receives", () => {
  it("lists what is still to come and opens Receive goods", async () => {
    open("inbound/receives");
    expect(await screen.findByText("PO/PUN/2627/0001")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("link", { name: "Receive goods" }));
    expect(await screen.findByLabelText("Accepted, Pump")).toHaveValue("6");
  });

  it("asks why something was rejected, then sends both quantities", async () => {
    vi.mocked(createReceive).mockResolvedValue({ id: "g1" } as GoodsReceive);
    open("inbound/receives/new?po=po1");
    const rejected = await screen.findByLabelText("Rejected, Pump");
    fireEvent.change(rejected, { target: { value: "1" } });
    expect(screen.getByLabelText("Accepted, Pump")).toHaveValue("5");

    const save = screen.getByRole("button", { name: "Receive goods" });
    fireEvent.click(save);
    expect(await screen.findByRole("alert")).toHaveTextContent("say why 1 were rejected");
    expect(createReceive).not.toHaveBeenCalled();

    fireEvent.change(screen.getByLabelText("Why rejected, Pump"), { target: { value: "Broken" } });
    fireEvent.click(save);
    await waitFor(() => expect(createReceive).toHaveBeenCalled());
    expect(vi.mocked(createReceive).mock.calls[0]![1].lines).toEqual([
      { purchase_order_item_id: "l1", accepted: 5, rejected: 1, reject_reason: "Broken" },
    ]);
  });

  it("refuses more than is still to come", async () => {
    open("inbound/receives/new?po=po1");
    fireEvent.change(await screen.findByLabelText("Accepted, Pump"), { target: { value: "7" } });
    fireEvent.click(screen.getByRole("button", { name: "Receive goods" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("only 6 still to receive");
    expect(createReceive).not.toHaveBeenCalled();
  });
});
