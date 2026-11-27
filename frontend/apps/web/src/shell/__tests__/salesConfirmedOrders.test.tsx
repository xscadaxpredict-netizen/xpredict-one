/**
 * Sales -> Confirmed Orders (the owner, 2026-11-26): an order is a confirmed
 * quote and takes its type -- machine, spares or AMC -- each with an OC number
 * from one series. A type filter, a ⋮ per row, a side panel; an AMC quote is
 * created from a machine order. The AMC page is gone.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as enquiriesApi from "../../products/dms/sales/api/enquiries";
import type { Enquiry, Quotation } from "../../products/dms/sales/api/types";
import DmsRoutes from "../../products/dms/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

function quote(overrides: Partial<Quotation>): Quotation {
  return {
    id: "q1",
    title: "STP 10 KLD",
    quote_no: "QT/HO/26-27/0001",
    amount: 150000,
    date: "2026-11-21",
    type: "STANDARD",
    status: "CONFIRMED",
    items: [],
    terms: "",
    selected_bank_id: "",
    ...overrides,
  } as Quotation;
}

function enquiry(overrides: Partial<Enquiry>): Enquiry {
  return {
    id: "e1",
    enquiry_no: "ENQ/HO/26-27/0001",
    customer_id: "c1",
    customer_name: "Acme Foods",
    // The customer holds the contact details (2026-11-27).
    customer: {
      id: "c1",
      name: "Acme Foods",
      contact_person: "Ravi",
      phone: "9000000001",
      email: "",
      address: "",
      pincode: "",
      created_at: "",
    },
    remarks: "",
    status: "CONFIRMED",
    confirmed_quote_id: "q1",
    oc_number: "OC/HO/26-27/0001",
    followups: [],
    quotes: [],
    created_at: "2026-11-20T10:00:00Z",
    updated_at: "2026-11-20T10:00:00Z",
    ...overrides,
  };
}

const ENQUIRIES: Enquiry[] = [
  // A machine order with an active AMC contract on it.
  enquiry({
    quotes: [
      quote({ oc_number: "OC/HO/26-27/0001", reference_no: "ENQ/HO/26-27/0001" }),
      quote({
        id: "a1",
        title: "AMC 2026",
        quote_no: "AMC/HO/26-27/0001",
        type: "AMC",
        site_id: "s1",
        reference_no: "OC/HO/26-27/0001",
        oc_number: "OC/HO/26-27/0003",
      }),
    ],
  }),
  // A machine order with no AMC yet.
  enquiry({
    id: "e2",
    enquiry_no: "ENQ/HO/26-27/0002",
    customer_name: "Blue Hotels",
    confirmed_quote_id: "q2",
    oc_number: "OC/HO/26-27/0002",
    quotes: [quote({ id: "q2", title: "STP 20 KLD", oc_number: "OC/HO/26-27/0002" })],
  }),
  // An open enquiry: nothing of it is an order.
  enquiry({
    id: "e3",
    customer_name: "Open Co",
    status: "PENDING",
    confirmed_quote_id: null,
    oc_number: null,
    quotes: [quote({ id: "q3", title: "Not yet", status: "QUOTE_SENT" })],
  }),
];

vi.mock("../../products/dms/sales/api/enquiries", async (importOriginal) => ({
  ...(await importOriginal<typeof enquiriesApi>()),
  fetchEnquiries: vi.fn(() => Promise.resolve(ENQUIRIES)),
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

const screens = [{ path: "dms/*", element: <DmsRoutes /> }];
const BASE = "/acme-motors/dms/sales/orders";

beforeEach(() => {
  vi.mocked(fetchMe).mockResolvedValue(me({ memberships: [ownerMembership()] }));
  window.localStorage.clear();
  useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
});

async function menuOf(name: string) {
  fireEvent.keyDown(screen.getByRole("button", { name: `More actions for ${name}` }), { key: "Enter" });
  const menu = await screen.findByRole("menu");
  return menu;
}

describe("Confirmed Orders", () => {
  it("lists machine orders and AMC contracts, each with its OC number and type", async () => {
    renderRoute({ path: BASE, children: screens });

    const table = await screen.findByRole("table");
    const rows = within(table).getAllByRole("rowheader").map((row) => row.textContent);
    // Newest OC first; the open enquiry is not an order.
    expect(rows).toEqual([
      expect.stringContaining("OC/HO/26-27/0003"),
      expect.stringContaining("OC/HO/26-27/0002"),
      expect.stringContaining("OC/HO/26-27/0001"),
    ]);
    const amc = within(table).getByRole("rowheader", { name: /0003/ }).closest("tr")!;
    expect(within(amc).getByText("AMC")).toBeInTheDocument();
    // An order's reference is the quote it confirmed.
    expect(within(amc).getByText("AMC/HO/26-27/0001")).toBeInTheDocument();
  });

  it("filters by type", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "AMC" } });
    const rows = within(screen.getByRole("table")).getAllByRole("rowheader");
    expect(rows).toHaveLength(1);
    expect(rows[0]).toHaveTextContent("OC/HO/26-27/0003");
  });

  it("opens filtered to AMC from the old AMC page's address", async () => {
    const { router } = renderRoute({ path: "/acme-motors/dms/site-services/amc", children: screens });

    await screen.findByRole("table");
    expect(router.state.location.pathname).toBe(BASE);
    expect(screen.getByLabelText("Show")).toHaveValue("AMC");
    expect(screen.getByText("1 order")).toBeInTheDocument();
  });

  it("creates an AMC quote from a machine order on the quote page, its type fixed to AMC", async () => {
    const { router } = renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    const menu = await menuOf("OC/HO/26-27/0002");
    fireEvent.click(within(menu).getByRole("menuitem", { name: "Create AMC quote" }));

    expect(router.state.location.pathname).toBe("/acme-motors/dms/sales/quotations/new");
    const search = new URLSearchParams(router.state.location.search);
    expect(search.get("enquiry")).toBe("e2");
    expect(search.get("types")).toBe("AMC");
    expect(search.get("back")).toBe(BASE);
  });

  it("offers no new AMC quote while the order has an active AMC", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    const menu = await menuOf("OC/HO/26-27/0001");
    expect(within(menu).getByRole("menuitem", { name: "Create AMC quote" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
  });

  it("unconfirms an AMC as an AMC, with no machine-order actions", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    const menu = await menuOf("OC/HO/26-27/0003");
    expect(within(menu).getAllByRole("menuitem").map((item) => item.textContent)).toEqual([
      "View quote",
      "Unconfirm AMC",
    ]);
  });

  it("offers no Edit order details and no follow-ups on an order", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    const menu = await menuOf("OC/HO/26-27/0002");
    expect(within(menu).getAllByRole("menuitem").map((item) => item.textContent)).toEqual([
      "View quote",
      "Create AMC quote",
      "Unconfirm",
    ]);
  });

  it("shows the confirmed quote's number as the Reference in the panel, and no Follow-ups tab", async () => {
    renderRoute({ path: `${BASE}/q2`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "OC/HO/26-27/0002" });
    expect(within(panel).getAllByRole("tab").map((tab) => tab.textContent)).toEqual(["Details", "AMC"]);
    const reference = within(panel).getByText("Reference").nextElementSibling!;
    expect(within(reference as HTMLElement).getByRole("button", { name: "QT/HO/26-27/0001" })).toBeInTheDocument();
    expect(within(panel).queryByText("Confirmed quote")).not.toBeInTheDocument();
  });

  it("shows a machine order's AMC in its panel", async () => {
    renderRoute({ path: `${BASE}/q1`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "OC/HO/26-27/0001" });
    fireEvent.click(within(panel).getByRole("tab", { name: "AMC" }));
    const tab = within(panel).getByRole("tabpanel");
    expect(within(tab).getByText("AMC 2026")).toBeInTheDocument();
    expect(within(tab).getByText("Active")).toBeInTheDocument();
  });

  it("has no AMC page in the sidebar any more", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    const sidebar = screen.getByRole("navigation", { name: "DMS navigation" });
    expect(within(sidebar).queryByRole("link", { name: "AMC" })).not.toBeInTheDocument();
  });
});
