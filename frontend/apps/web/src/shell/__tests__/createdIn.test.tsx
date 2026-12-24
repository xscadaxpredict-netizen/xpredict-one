/**
 * CREATED IN (the owner, 2026-12-24): a shared record's list says which app it was made in, and can
 * show one app's -- in a company with more than one app that makes them, and, for orders, only in
 * an app that works on everybody's.
 */

import { cleanup, fireEvent, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { fetchMe } from "../api/auth";
import type { AppKey } from "../api/auth";
import type * as authApi from "../api/auth";
import { request } from "../../shared/api/request";
import type * as requestApi from "../../shared/api/request";
import AccountsRoutes from "../../products/accounts/routes";
import DmsRoutes from "../../products/dms/routes";
import ProcurementRoutes from "../../products/procurement/routes";
import { renderRoute } from "./harness";
import { appAccess, me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));
vi.mock("../../shared/api/request", async (importOriginal) => ({
  ...(await importOriginal<typeof requestApi>()),
  request: vi.fn(),
}));

const ADDRESS = { street1: "", street2: "", city: "", state: "", zip_code: "", country: "" };
const customer = (id: string, name: string, source_app: string) => ({
  id,
  name,
  source_app,
  customer_type: "BUSINESS",
  contacts: [],
  billing_address: ADDRESS,
  shipping_address: ADDRESS,
  created_at: "2026-12-24T10:00:00Z",
});
const order = (id: string, po_no: string, source_app: string) => ({
  id,
  po_no,
  source_app,
  vendor_name: "Ganapathi",
  status: "SENT",
  po_date: "2026-12-24",
  total_amount: "100.00",
  items: [],
  history: [],
  attachments: [],
});

const SCREENS = {
  accounts: AccountsRoutes,
  dms: DmsRoutes,
  procurement: ProcurementRoutes,
} as const;

function open(app: keyof typeof SCREENS, path: string, apps: AppKey[], rows: unknown[]) {
  // DMS checks its permissions page by page, so its access is the owner's own, with its sections.
  const owner = ownerMembership();
  const access = apps.map((a) => owner.apps.find((held) => held.key === a) ?? appAccess(a));
  vi.mocked(fetchMe).mockResolvedValue(me({ memberships: [{ ...owner, apps: access }] }));
  vi.mocked(request).mockImplementation((url: string) =>
    Promise.resolve(/\/(directory|purchase-orders)\/$/.test(url) ? rows : []),
  );
  const url = `/acme-motors/${app}/${path}`;
  window.history.pushState({}, "", url);
  const Screens = SCREENS[app];
  renderRoute({ path: url, children: [{ path: `${app}/*`, element: <Screens /> }] });
}

const names = async () =>
  within(await screen.findByRole("table"))
    .getAllByRole("rowheader")
    .map((row) => row.textContent);

beforeEach(() => vi.mocked(request).mockReset());
afterEach(() => {
  cleanup();
  window.history.pushState({}, "", "/");
});

const CUSTOMERS = [customer("c1", "Phoenix Mall", "dms"), customer("c2", "Blue Hotels", "sms")];

describe("customers", () => {
  it("says the app each was made in, and shows one app's", async () => {
    open("accounts", "sales/customers", ["accounts", "dms", "sms"], CUSTOMERS);

    expect(await names()).toEqual(["Phoenix Mall", "Blue Hotels"]);
    const table = screen.getByRole("table");
    expect(within(table).getByRole("columnheader", { name: "Created in" })).toBeInTheDocument();
    expect(within(table).getByRole("cell", { name: "DMS" })).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Created in"), { target: { value: "sms" } });
    expect(await names()).toEqual(["Blue Hotels"]);

    fireEvent.change(screen.getByLabelText("Created in"), { target: { value: "accounts" } });
    expect(screen.getByText("No customers created in that app.")).toBeInTheDocument();
  });

  it("says nothing in a company with one app that makes them", async () => {
    open("accounts", "sales/customers", ["accounts"], [customer("c1", "Phoenix Mall", "accounts")]);

    expect(await names()).toEqual(["Phoenix Mall"]);
    expect(screen.queryByRole("columnheader", { name: "Created in" })).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Created in")).not.toBeInTheDocument();
  });
});

describe("purchase orders", () => {
  const ORDERS = [order("p1", "PO/1", "dms"), order("p2", "PO/2", "procurement")];

  it("in Procurement, which buys for every app, say which made each", async () => {
    open("procurement", "buying/orders", ["procurement", "dms"], ORDERS);

    await screen.findByRole("table");
    fireEvent.change(screen.getByLabelText("Created in"), { target: { value: "dms" } });
    expect(await names()).toEqual([expect.stringContaining("PO/1")]);
  });

  it("in DMS are DMS's own, so the column would say one word", async () => {
    open("dms", "purchase/orders", ["procurement", "dms"], [ORDERS[0]]);

    await screen.findByRole("table");
    expect(screen.queryByRole("columnheader", { name: "Created in" })).not.toBeInTheDocument();
  });
});
