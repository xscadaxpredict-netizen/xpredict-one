import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";

import { ItemSearch } from "./SearchSelect";

const ITEMS = [
  { id: "p1", name: "Filter cartridge", item_code: "FC-01" },
  { id: "p2", name: "Dosing pump", item_code: "DP-02" },
];

describe("ItemSearch", () => {
  it("searches items by code or name and hands back the one picked", () => {
    const onPick = vi.fn();
    render(<ItemSearch aria-label="Item" items={ITEMS} selectedId={null} onPick={onPick} />);
    const box = screen.getByRole("combobox", { name: "Item" });

    fireEvent.focus(box);
    expect(screen.getAllByRole("option")).toHaveLength(2);
    fireEvent.change(box, { target: { value: "dp-0" } });
    expect(screen.getAllByRole("option").map((o) => o.textContent)).toEqual(["DP-02 · Dosing pump"]);
    fireEvent.keyDown(box, { key: "Enter" });

    expect(onPick).toHaveBeenCalledWith("p2");
  });

  it("shows the picked item and says when nothing matches", () => {
    render(<ItemSearch aria-label="Item" items={ITEMS} selectedId="p1" onPick={vi.fn()} />);
    const box = screen.getByRole("combobox", { name: "Item" });
    expect(box).toHaveValue("FC-01 · Filter cartridge");

    fireEvent.focus(box);
    fireEvent.change(box, { target: { value: "zzz" } });
    expect(screen.getByText("No item matches.")).toBeInTheDocument();
  });
});
