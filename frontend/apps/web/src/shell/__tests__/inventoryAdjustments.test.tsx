/**
 * Inventory -> STOCK ADJUSTMENTS and their REASONS (2026-12-24): a posted adjustment may be
 * edited, showing the stock from before it; reasons are a list with a menu and a form.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as stockApi from "../../products/inventory/api/stock";
import {
  createReason,
  fetchAdjustment,
  fetchReasons,
  fetchStockOnHand,
  updateAdjustment,
  updateReason,
  type Adjustment,
  type AdjustmentReason,
  type StockRow,
} from "../../products/inventory/api/stock";
import InventoryRoutes from "../../products/inventory/routes";
import { renderRoute } from "./harness";
import { appAccess, me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
}));
vi.mock("../../products/inventory/api/stock", async (importOriginal) => ({
  ...(await importOriginal<typeof stockApi>()),
  fetchStockOnHand: vi.fn(),
  fetchAdjustment: vi.fn(),
  fetchReasons: vi.fn(),
  updateAdjustment: vi.fn(),
  createReason: vi.fn(),
  updateReason: vi.fn(),
}));

const DAMAGED: AdjustmentReason = {
  id: "r1",
  name: "Damaged",
  direction: "DECREASE",
  is_active: true,
  sort_order: 1,
};
/** Posted: took 18 of 20 pumps out, so 2 are left. */
const POSTED = {
  id: "a1",
  adjustment_no: "ADJ/26-27/0003",
  adjustment_date: "2026-12-23",
  reason: "r1",
  reason_name: "Damaged",
  reference: "",
  notes: "",
  status: "POSTED",
  lines: [{ id: "l1", item: "i1", item_name: "Pump", quantity: -18 }],
} as unknown as Adjustment;

function open(path: string) {
  const base = ownerMembership();
  vi.mocked(fetchMe).mockResolvedValue(
    me({ memberships: [{ ...base, apps: [...base.apps, appAccess("inventory")] }] }),
  );
  renderRoute({
    path: `/${base.org_slug}/inventory/${path}`,
    children: [{ path: "inventory/*", element: <InventoryRoutes /> }],
  });
}

beforeEach(() => {
  /* jsdom has no `showModal()` on <dialog>. */
  HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
    this.setAttribute("open", "");
  };
  vi.clearAllMocks();
  vi.mocked(fetchReasons).mockResolvedValue([DAMAGED]);
  vi.mocked(fetchStockOnHand).mockResolvedValue({
    total_value: "0",
    items: [
      { item_id: "i1", name: "Pump", item_code: "", unit: "nos", on_hand: 2, cost_price: "5000" },
    ] as StockRow[],
  });
});

describe("Edit a posted adjustment", () => {
  beforeEach(() => {
    vi.mocked(fetchAdjustment).mockResolvedValue(POSTED);
    vi.mocked(updateAdjustment).mockResolvedValue(POSTED);
    open("stock/adjustments/a1/edit");
  });

  it("shows the stock before it and sends the corrected change", async () => {
    await waitFor(() => expect(screen.getByLabelText("New quantity on line 1")).toHaveValue("2"));
    expect(screen.getByText("20 nos")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save as draft" })).not.toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Change on line 1"), { target: { value: "-8" } });
    expect(screen.getByLabelText("New quantity on line 1")).toHaveValue("12");
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(updateAdjustment).toHaveBeenCalled());
    expect(vi.mocked(updateAdjustment).mock.calls[0]![2].lines).toEqual([
      { item_id: "i1", quantity: -8 },
    ]);
  });

  it("refuses one that would take stock below 0", async () => {
    await screen.findByText("20 nos");
    fireEvent.change(screen.getByLabelText("Change on line 1"), { target: { value: "-21" } });
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("below 0");
    expect(updateAdjustment).not.toHaveBeenCalled();
  });
});

describe("Adjustment reasons", () => {
  it("adds one from New Reason", async () => {
    vi.mocked(createReason).mockResolvedValue(DAMAGED);
    open("settings/adjustment-reasons");
    fireEvent.click(await screen.findByRole("button", { name: "New Reason" }));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Give the reason a name");

    fireEvent.change(screen.getByLabelText(/^Name/), { target: { value: "Transit damage" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(createReason).toHaveBeenCalled());
    expect(vi.mocked(createReason).mock.calls[0]![1]).toEqual({
      name: "Transit damage",
      direction: "DECREASE",
    });
  });

  it("edits and switches one off from its menu", async () => {
    vi.mocked(updateReason).mockResolvedValue(DAMAGED);
    open("settings/adjustment-reasons");
    const choose = async (item: string) => {
      fireEvent.keyDown(await screen.findByRole("button", { name: "More actions for Damaged" }), {
        key: "Enter",
      });
      fireEvent.click(await screen.findByRole("menuitem", { name: item }));
    };
    await choose("Mark inactive");
    await waitFor(() => expect(updateReason).toHaveBeenCalled());
    expect(vi.mocked(updateReason).mock.calls[0]![2]).toEqual({ is_active: false });

    await choose("Edit");
    expect(screen.getByLabelText(/^Name/)).toHaveValue("Damaged");
  });
});
