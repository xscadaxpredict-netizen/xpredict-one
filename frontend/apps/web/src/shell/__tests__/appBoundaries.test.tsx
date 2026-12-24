/**
 * EVERY APP STAYS IN ITS OWN APP (the owner, 2026-12-24): somebody may hold Procurement and
 * not Inventory, so a Procurement page never links to an Inventory page and never asks
 * Inventory's endpoints. An action that hands work to another app goes through
 * `pathInApp()`, which offers nothing to somebody who cannot open it.
 *
 * Two nets: the source of every product is read for paths naming another app, and every
 * page of every app beside DMS is opened to see what it asks the server for.
 */

import { act, cleanup, fireEvent, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { fetchMe } from "../api/auth";
import type { AppKey } from "../api/auth";
import type * as authApi from "../api/auth";
import { request } from "../../shared/api/request";
import type * as requestApi from "../../shared/api/request";
import { organisationHas, pathInApp } from "../../shared/otherApp";
import AccountsRoutes from "../../products/accounts/routes";
import EcommerceRoutes from "../../products/ecommerce/routes";
import InventoryRoutes from "../../products/inventory/routes";
import ProcurementRoutes from "../../products/procurement/routes";
import SmsRoutes from "../../products/sms/routes";
import { renderRoute } from "./harness";
import { appAccess, me, membership, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));
vi.mock("../../shared/api/request", async (importOriginal) => ({
  ...(await importOriginal<typeof requestApi>()),
  request: vi.fn(),
}));

const SOURCES = import.meta.glob<string>(
  ["../../{products,shared}/**/*.{ts,tsx}", "!../../**/*.test.{ts,tsx}"],
  { query: "?raw", import: "default", eager: true },
);

describe("the source", () => {
  const NAMES = "dms|sms|accounts|inventory|procurement|ecommerce|crm|hr|administration|mis|rnd";
  const files = Object.entries(SOURCES)
    .filter(([path]) => path.startsWith("../../products/"))
    .map(([path, text]) => {
      const file = path.replace("../../products/", "");
      return { file, owner: file.split("/")[0] ?? "", text };
    });
  /** DMS's old addresses, kept so a bookmark still opens the page where it lives now. */
  const OLD_LINKS = ["dms/routes.tsx", "dms/sales/routes.tsx"];
  /** A file two apps share, which picks the open one. */
  const picks = (text: string) => /\bis(Sms|Accounts|Ecommerce|Inventory|Procurement)Route\(/.test(text);

  it("is all here", () => {
    expect(files.length).toBeGreaterThan(200);
  });

  it("writes no path into another app", () => {
    const path = new RegExp(`\\}/(${NAMES})(?=[/\`])`, "g"); // `${org}/inventory/...`
    const crossing = files
      .filter(({ file, text }) => !OLD_LINKS.includes(file) && !picks(text))
      .flatMap(({ file, owner, text }) =>
        [...text.matchAll(path)].filter((m) => m[1] !== owner).map((m) => `${file} -> ${m[1] ?? ""}`),
      );
    expect(crossing).toEqual([]);
  });

  /**
   * A screen written in DMS and shown by another app too: followed from that app's pages
   * through what they import. A DMS address there is right only as the default of a path
   * the other app passes (`customBasePath ?? ...`).
   */
  it.each(["accounts", "ecommerce", "inventory", "procurement", "sms"])(
    "%s shows no shared screen that names another app",
    (app) => {
      const SHARED_ON_PURPOSE = [
        "products/dms/app-settings/", // Users & Roles: one set of screens for every app
        // DMS's own address helpers, used by the shared screens only where they run in DMS.
        "products/dms/items/itemFormPath.ts",
        "products/dms/sales/quoteFormPath.ts",
      ];
      const crossing = reachedFrom(`../../products/${app}/routes.tsx`)
        .filter((path) => !picks(SOURCES[path] ?? ""))
        .map((path) => ({ path: path.replace("../../", ""), text: SOURCES[path] ?? "" }))
        .filter(({ path }) => !SHARED_ON_PURPOSE.some((known) => path.startsWith(known)))
        .flatMap(({ path, text }) =>
          text
            .split("\n")
            .filter((line) => !/custom\w+ \?\? /.test(line))
            .flatMap((line) => [...line.matchAll(new RegExp(`\\}/(${NAMES})(?=[/\`])`, "g"))])
            .filter((m) => m[1] !== app)
            .map((m) => `${path} -> ${m[1] ?? ""}`),
        );
      expect(crossing).toEqual([]);
    },
  );

  it("only DMS uses DMS's address helpers", () => {
    const users = files.filter(
      ({ owner, text }) => owner !== "dms" && /\/(quoteFormPath|itemFormPath)"/.test(text),
    );
    expect(users.map(({ file }) => file)).toEqual([]);
  });

  it("DMS's screens read no other app's data", () => {
    const from = /from "(?:\.\.\/)+(sms|accounts|inventory|procurement|ecommerce)\/[^"]*(?:api|hooks)\//g;
    const crossing = files
      .filter(({ owner, file }) => owner === "dms" && !OLD_LINKS.includes(file))
      .flatMap(({ file, text }) => [...text.matchAll(from)].map((m) => `${file} -> ${m[1] ?? ""}`));
    // The cache keys of the store's catalog only: an item saved in DMS refreshes it.
    expect(crossing.filter((c) => c !== "dms/items/hooks/useItems.ts -> ecommerce")).toEqual([]);
  });
});

describe("pathInApp", () => {
  const holder = (apps: ReturnType<typeof appAccess>[]) => membership({ apps });

  it("is a page of the other app, for somebody who can open it", () => {
    expect(pathInApp(holder([appAccess("inventory")]), "inventory", "inbound/receives")).toBe(
      "/acme-motors/inventory/inbound/receives",
    );
  });

  it("is nothing without the app: not given to them, or not bought", () => {
    const notGiven = holder([appAccess("inventory", { accessible: false })]);
    const notBought = holder([appAccess("inventory", { subscribed: false, accessible: false })]);
    for (const person of [notGiven, notBought, holder([])])
      expect(pathInApp(person, "inventory", "inbound/receives")).toBeUndefined();
    expect(organisationHas(notGiven, "inventory")).toBe(true);
    expect(organisationHas(notBought, "inventory")).toBe(false);
  });
});

describe.each([
  ["accounts", AccountsRoutes],
  ["ecommerce", EcommerceRoutes],
  ["inventory", InventoryRoutes],
  ["procurement", ProcurementRoutes],
  ["sms", SmsRoutes],
] as [AppKey, () => React.JSX.Element][])("every page of %s, for somebody with only that app", (app, Screens) => {
  // The pages as the app itself lists them, so a new one is opened here by itself.
  const paths = [...(SOURCES[`../../products/${app}/routes.tsx`] ?? "").matchAll(/path: "([^"]+)"/g)]
    .map((m) => (m[1] ?? "").replace("/*", ""))
    .filter((path) => path !== "settings"); // Users & Roles: one set of screens for every app

  beforeEach(() => {
    vi.mocked(request).mockReset().mockResolvedValue([]);
    vi.mocked(fetchMe).mockResolvedValue(
      me({ memberships: [{ ...ownerMembership(), apps: [appAccess(app)] }] }),
    );
    // An empty answer is not every page's shape; what it ASKED for is the test.
    vi.spyOn(console, "error").mockImplementation(() => undefined);
  });

  it("has pages", () => {
    expect(paths.length).toBeGreaterThan(4);
  });

  it.each(paths)("%s", async (path) => {
    const url = `/acme-motors/${app}/${path.replace(/:\w+/g, "11111111-1111-4111-8111-111111111111")}`;
    window.history.pushState({}, "", url); // the shared screens read the open app from it
    renderRoute({ path: url, children: [{ path: `${app}/*`, element: <Screens /> }] });
    await quiet();

    const asked = vi.mocked(request).mock.calls.map(([address]) => address);
    expect(asked.filter((a) => !a.startsWith(`/api/v1/orgs/acme-motors/${app}/`))).toEqual([]);
    const links = [...document.querySelectorAll("a[href]")].map((a) => a.getAttribute("href") ?? "");
    expect(
      links.filter((l) => /^\/acme-motors\/./.test(l) && !/^\/acme-motors\/admin(\/|$)/.test(l))
        .filter((l) => !l.startsWith(`/acme-motors/${app}`)),
    ).toEqual([]);
    cleanup();
  });
});

describe("Accounts' forms go back inside Accounts, not to DMS's quotations", () => {
  it.each([
    ["sales/invoices/new", "sales/orders", "Sales Orders"],
    ["sales/payments/new", "sales/invoices", "Invoices"],
    ["sales/invoices/new", null, "Invoices"],
  ])("%s, opened from %s", async (form, from, heading) => {
    vi.mocked(request).mockReset().mockResolvedValue([]);
    vi.mocked(fetchMe).mockResolvedValue(
      me({ memberships: [{ ...ownerMembership(), apps: [appAccess("accounts")] }] }),
    );
    const base = "/acme-motors/accounts";
    window.history.pushState({}, "", `${base}/${form}`);
    renderRoute({
      path: `${base}/${form}${from ? `?back=${encodeURIComponent(`${base}/${from}`)}` : ""}`,
      children: [{ path: "accounts/*", element: <AccountsRoutes /> }],
    });

    fireEvent.click(await screen.findByRole("button", { name: "Back" }));
    expect(await screen.findByRole("heading", { level: 1, name: heading })).toBeInTheDocument();
  });
});

/** Every source file `start` brings in, through its imports (types aside: they do nothing). */
function reachedFrom(start: string): string[] {
  const seen = new Set([start]);
  for (const path of seen) {
    const text = (SOURCES[path] ?? "").replace(/import type [^;]*;/g, "");
    for (const [, from] of text.matchAll(/(?:from|import\()\s*"(\.[^"]+)"/g)) {
      const parts = path.split("/").slice(0, -1);
      for (const step of (from ?? "").split("/")) {
        if (step === "..") parts.pop();
        else if (step !== ".") parts.push(step);
      }
      const base = parts.join("/");
      const found = [`${base}.tsx`, `${base}.ts`, `${base}/index.ts`, `${base}/index.tsx`].find(
        (candidate) => candidate in SOURCES,
      );
      if (found) seen.add(found);
    }
  }
  return [...seen];
}

/** Until the page has asked for everything: no new request for three short waits. */
async function quiet() {
  let still = 0;
  for (let turn = 0; turn < 40 && still < 3; turn += 1) {
    const before = vi.mocked(request).mock.calls.length;
    await act(() => new Promise((done) => setTimeout(done, 10)));
    const loaded = document.querySelector("main") !== null;
    still = loaded && vi.mocked(request).mock.calls.length === before ? still + 1 : 0;
  }
}
