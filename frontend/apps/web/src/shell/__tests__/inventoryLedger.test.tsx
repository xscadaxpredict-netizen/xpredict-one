/**
 * Inventory -> STOCK LEDGER (2026-12-23): it opens on every item's movements -- it used to
 * be empty until an item was chosen -- and an item's name opens that item's passbook.
 */

import { beforeEach, expect, it, vi } from "vitest";
import { fireEvent, screen } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as stockApi from "../../products/inventory/api/stock";
import {
  fetchLedger,
  fetchMovements,
  fetchStockOnHand,
  type ItemMovement,
} from "../../products/inventory/api/stock";
import InventoryRoutes from "../../products/inventory/routes";
import { usePageSearch } from "../../stores/pageSearchStore";
import { renderRoute } from "./harness";
import { appAccess, me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
}));
vi.mock("../../products/inventory/api/stock", async (importOriginal) => ({
  ...(await importOriginal<typeof stockApi>()),
  fetchStockOnHand: vi.fn(),
  fetchMovements: vi.fn(),
  fetchLedger: vi.fn(),
}));

const move = (id: string, item_name: string, quantity: number, balance: number): ItemMovement => ({
  id,
  item: `item-${item_name}`,
  item_name,
  item_code: "",
  movement_date: "2026-12-22",
  kind: "ADJUSTMENT",
  kind_label: "Adjustment",
  quantity,
  rate: "100.00",
  value: String(quantity * 100),
  balance_after: balance,
  balance,
  source_type: "adjustment",
  source_id: id,
  source_number: `ADJ/${id}`,
  note: "Damaged",
  created_at: "2026-12-22T10:00:00Z",
});

beforeEach(() => {
  const base = ownerMembership();
  vi.mocked(fetchMe).mockResolvedValue(
    me({ memberships: [{ ...base, apps: [...base.apps, appAccess("inventory")] }] }),
  );
  vi.mocked(fetchStockOnHand).mockResolvedValue({ total_value: "0", items: [] });
  vi.mocked(fetchMovements).mockResolvedValue({
    rows: [move("2", "Valve", -1, 4), move("1", "Pump", -2, 8)],
    more: false,
  });
  vi.mocked(fetchLedger).mockResolvedValue({
    item_id: "item-Pump",
    name: "Pump",
    unit: "nos",
    cost_price: "100.00",
    opening: 10,
    opening_value: "1000.00",
    closing: 8,
    closing_value: "800.00",
    rows: [move("1", "Pump", -2, 8)],
  });
  renderRoute({
    path: `/${base.org_slug}/inventory/stock/ledger`,
    children: [{ path: "inventory/*", element: <InventoryRoutes /> }],
  });
});

it("opens on every item's movements, then one item's passbook", async () => {
  expect(await screen.findByRole("button", { name: "Valve" })).toBeInTheDocument();
  expect(fetchLedger).not.toHaveBeenCalled();

  fireEvent.click(screen.getByRole("button", { name: "Pump" }));
  expect(await screen.findByText("Opening balance")).toBeInTheDocument();
  expect(vi.mocked(fetchLedger).mock.calls[0]![1]).toBe("item-Pump");
  expect(screen.queryByText("ADJ/2")).not.toBeInTheDocument();
});

it("the topbar search narrows it", async () => {
  await screen.findByRole("button", { name: "Valve" });
  const { setQuery } = usePageSearch.getState();
  setQuery("pump");
  expect(await screen.findByRole("button", { name: "Pump" })).toBeInTheDocument();
  await vi.waitFor(() =>
    expect(screen.queryByRole("button", { name: "Valve" })).not.toBeInTheDocument(),
  );
  setQuery("");
});
