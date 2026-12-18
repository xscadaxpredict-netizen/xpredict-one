/**
 * Which tabs show and which go into the ⋮ (2026-11-30). jsdom lays nothing out,
 * so the rule is tested on numbers: where each tab's right edge falls in one
 * unbroken row, and how wide the row is. The ⋮ needs 40px once anything
 * overflows.
 */

import { describe, expect, it } from "vitest";

import { fitTabs } from "../../../../shared/components/OverflowTabs";

const TABS = ["details", "address", "contacts", "enquiries", "quotations", "orders"].map((id) => ({
  id,
}));
// Each tab 80px wide: right edges 80, 160, ... 480.
const EDGES = [80, 160, 240, 320, 400, 480];

const ids = (tabs: { id: string }[]) => tabs.map((tab) => tab.id);

describe("fitTabs", () => {
  it("shows every tab when nothing is laid out yet", () => {
    expect(fitTabs(TABS, "details", [], 0)).toEqual({ shown: TABS, hidden: [] });
    expect(fitTabs(TABS, "details", [0, 0, 0, 0, 0, 0], 0)).toEqual({ shown: TABS, hidden: [] });
  });

  it("shows every tab, and no menu, when they all fit", () => {
    expect(fitTabs(TABS, "details", EDGES, 480)).toEqual({ shown: TABS, hidden: [] });
  });

  it("puts what does not fit beside the menu into it, in order", () => {
    // 400 wide: 360 left beside the ⋮, so four tabs (edges up to 320).
    const { shown, hidden } = fitTabs(TABS, "details", EDGES, 400);
    expect(ids(shown)).toEqual(["details", "address", "contacts", "enquiries"]);
    expect(ids(hidden)).toEqual(["quotations", "orders"]);
  });

  it("keeps the open tab in view: picked from the menu, it takes the last place", () => {
    const { shown, hidden } = fitTabs(TABS, "orders", EDGES, 400);
    expect(ids(shown)).toEqual(["details", "address", "contacts", "orders"]);
    expect(ids(hidden)).toEqual(["enquiries", "quotations"]);
  });

  it("gives up as many tabs as a wider open tab needs", () => {
    // The last tab is 150px wide: it needs two places, not one.
    const edges = [80, 160, 240, 320, 400, 550];
    const { shown, hidden } = fitTabs(TABS, "orders", edges, 400);
    expect(ids(shown)).toEqual(["details", "address", "orders"]);
    expect(ids(hidden)).toEqual(["contacts", "enquiries", "quotations"]);
  });

  it("always shows at least one tab", () => {
    const { shown } = fitTabs(TABS, "details", EDGES, 60);
    expect(ids(shown)).toEqual(["details"]);
  });
});
