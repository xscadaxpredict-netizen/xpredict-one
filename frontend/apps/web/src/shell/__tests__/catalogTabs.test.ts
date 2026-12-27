/**
 * The tabs in the app catalogue (C79): a sub-module's tabs are written once,
 * on its item in `navigation.ts`, and its page draws them from there.
 */

import { describe, expect, it } from "vitest";

import { findApp, tabsOf } from "../navigation";
import { ADMIN_PANEL_TREE, DMS_TREE, SMS_TREE } from "./factories";

describe("tabsOf", () => {
  it("gives Admins and Roles its three tabs, in order, with their sections", () => {
    expect(tabsOf("admin", "admins-and-roles")).toEqual([
      { label: "Admins", path: "", section: "admin" },
      { label: "App Admins", path: "app-admins", section: "app_admin", comingSoon: true },
      { label: "Roles", path: "roles", section: "role" },
    ]);
  });

  it("matches the tabs of the tree `/me` sends, section for section", () => {
    const fromMe = ADMIN_PANEL_TREE.flatMap((module) => module.sub_modules).find(
      (sub) => sub.code === "admins_and_roles",
    )?.tabs;

    expect(tabsOf("admin", "admins-and-roles").map((tab) => tab.section)).toEqual(fromMe);
  });

  it("refuses a page with no tabs rather than drawing an empty row", () => {
    expect(() => tabsOf("admin", "users")).toThrow(/No tabs/);
    expect(() => tabsOf("admin", "no-such-page")).toThrow(/No tabs/);
  });
});

/**
 * A MENU ITEM GATED ON A SECTION ITS APP DOES NOT HAVE IS HIDDEN FROM
 * EVERYBODY, the owner too, and nothing says so. DMS's Installation page
 * borrowed `asset`, and disappeared the day Assets went to SMS (2026-12-24).
 */
describe("the sections the menu asks for", () => {
  it.each([
    ["dms", DMS_TREE],
    ["sms", SMS_TREE],
    ["admin", ADMIN_PANEL_TREE],
  ] as const)("%s has every one of them", (key, tree) => {
    const has = new Set(
      tree.flatMap((module) =>
        module.sub_modules.flatMap((sub) => [sub.code, ...sub.tabs]),
      ),
    );
    const app = findApp(key);
    const asked = [...(app?.nav ?? []), ...(app?.settings ?? [])]
      .flatMap((group) => group.items)
      .flatMap((item) => [item.section, ...(item.tabs ?? []).map((tab) => tab.section)])
      .filter((section) => section !== undefined);

    expect(asked.length).toBeGreaterThan(0);
    expect(asked.filter((section) => !has.has(section))).toEqual([]);
  });
});
