/**
 * DMS settings -> Masters (the owner, 2026-11-25): Load Master Data's tabs,
 * moved behind the gear and drawn in the shared list format.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { fetchTerritories } from "@xpredict/api-client";
import type { Territory } from "@xpredict/api-client";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as enquiriesApi from "../../products/dms/sales/api/enquiries";
import type * as territoriesApi from "../../../../../packages/api-client/src/territories/api";
import { createBank } from "../../products/dms/sales/api/enquiries";
import DmsSettingsRoutes from "../../products/dms/app-settings/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { appAccess, me, membership, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

vi.mock("../../products/dms/sales/api/enquiries", async (importOriginal) => ({
  ...(await importOriginal<typeof enquiriesApi>()),
  createBank: vi.fn(() => Promise.resolve({ id: "b9" })),
  fetchBanks: vi.fn().mockResolvedValue([
    {
      id: "b1",
      unit_id: null,
      is_org_bank: true,
      bank_name: "Head Office Bank",
      account_no: "000111",
      ifsc_code: "HOBK0001",
      branch_name: "Main",
      is_default: true,
      territory_name: "Acme Motors",
    },
    {
      id: "b2",
      unit_id: "dealer-1",
      is_org_bank: false,
      bank_name: "Dealer Bank",
      account_no: "000222",
      ifsc_code: "DLBK0002",
      territory_name: "Delhi Motors",
    },
  ]),
  fetchProductPresets: vi.fn().mockResolvedValue([
    {
      id: "p1",
      unit_id: null,
      is_global: true,
      type: "NORMAL",
      name: "STP Machine",
      description: "Packaged sewage treatment",
      hsn: "842121",
      base_price: 100000,
      margin: 10,
      gst_rate: 18,
      specs: ["10 KLD"],
    },
  ]),
}));

// The owner's Add Bank Account reads the tree (R4), as New Item does.
vi.mock("../../../../../packages/api-client/src/territories/api", async (importOriginal) => ({
  ...(await importOriginal<typeof territoriesApi>()),
  fetchTerritories: vi.fn(() => Promise.resolve([])),
}));

vi.mock("../hooks/useNotifications", () => ({
  useNotifications: () => ({
    notifications: [],
    readIds: new Set<string>(),
    unreadCount: 0,
    markAsRead: vi.fn(),
    markAllAsRead: vi.fn(),
  }),
}));

function withBankPermissions(
  base: ReturnType<typeof membership>,
  permissions = [
    "dms.bank_account.view",
    "dms.bank_account.create",
    "dms.bank_account.update",
    "dms.bank_account.delete",
  ],
) {
  return {
    ...base,
    apps: [
      appAccess("dms", {
        modules: [{ code: "masters", sub_modules: [{ code: "bank_account", tabs: [] }] }],
        permissions,
      }),
      ...base.apps.filter((app) => app.key !== "dms"),
    ],
  };
}

const screens = [
  { path: "dms/settings/*", element: <DmsSettingsRoutes /> },
  { path: "dms/*", element: <p>DMS home</p> },
];

function place(overrides: Partial<Territory>): Territory {
  return {
    id: "x",
    kind: "dealer",
    name: "",
    is_root: false,
    apps: [{ code: "dms", name: "DMS" }],
    ...overrides,
  } as Territory;
}

beforeEach(() => {
  // jsdom has no `showModal()` / `close()` on <dialog>.
  HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
    this.removeAttribute("open");
  };
  vi.mocked(fetchMe).mockResolvedValue(me({ memberships: [ownerMembership()] }));
  window.localStorage.clear();
  useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
});

describe("Masters in the list format", () => {
  it("lists bank accounts in a table, with whose each is (the owner) and a ⋮", async () => {
    renderRoute({ path: "/acme-motors/dms/settings/bank-accounts", children: screens });

    const table = await screen.findByRole("table");
    const head = within(table).getByRole("rowheader", { name: /Head Office Bank/ });
    expect(within(head).getByText("Default")).toBeInTheDocument();
    const rows = within(table).getAllByRole("row");
    expect(within(rows[1]!).getByText("Acme Motors")).toBeInTheDocument();
    expect(within(rows[2]!).getByText("Delhi Motors")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "More actions for Dealer Bank" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Add Bank Account/ })).toBeInTheDocument();
  });

  it("lets the owner choose a new account's territory, among those running DMS (R4)", async () => {
    vi.mocked(fetchTerritories).mockResolvedValue([
      place({ id: "t-root", name: "Acme Motors", is_root: true, kind: "organisation" }),
      place({ id: "t-north", name: "North" }),
      place({ id: "t-south", name: "South", apps: [] }),
    ]);
    vi.mocked(fetchMe).mockResolvedValue(
      me({ memberships: [withBankPermissions(ownerMembership())] }),
    );
    renderRoute({ path: "/acme-motors/dms/settings/bank-accounts", children: screens });
    fireEvent.click(await screen.findByRole("button", { name: /Add Bank Account/ }));

    await screen.findByRole("option", { name: "North (Dealer)" });
    expect(screen.queryByRole("option", { name: /South/ })).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Territory"), { target: { value: "t-north" } });
    fireEvent.submit(screen.getByRole("button", { name: "Save" }).closest("form")!);

    await waitFor(() => expect(createBank).toHaveBeenCalled());
    expect(vi.mocked(createBank).mock.calls[0]![1]).toMatchObject({ territory: "t-north" });
  });

  it("asks nobody else for a territory, and says no territory in their list (R4)", async () => {
    vi.mocked(fetchMe).mockResolvedValue(
      me({ memberships: [withBankPermissions(membership({ role: "member" }))] }),
    );
    renderRoute({ path: "/acme-motors/dms/settings/bank-accounts", children: screens });

    const table = await screen.findByRole("table");
    expect(within(table).queryByRole("columnheader", { name: "Territory" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Add Bank Account/ }));
    expect(await screen.findByRole("heading", { name: "Add Bank Account" })).toBeInTheDocument();
    expect(screen.queryByLabelText("Territory")).not.toBeInTheDocument();
  });

  it("greys Add without its own permission", async () => {
    vi.mocked(fetchMe).mockResolvedValue(
      me({
        memberships: [withBankPermissions(membership({ role: "member" }), ["dms.bank_account.view"])],
      }),
    );
    renderRoute({ path: "/acme-motors/dms/settings/bank-accounts", children: screens });
    const add = await screen.findByRole("button", { name: /Add Bank Account/ });
    expect(add).toHaveAttribute("aria-disabled", "true");
  });

  it("sends Product Catalog's old address to DMS -> Items (2026-11-27)", async () => {
    const { router } = renderRoute({
      path: "/acme-motors/dms/settings/product-catalog/p1",
      children: screens,
    });

    await waitFor(() => expect(router.state.location.pathname).toBe("/acme-motors/dms/items"));
  });
});
