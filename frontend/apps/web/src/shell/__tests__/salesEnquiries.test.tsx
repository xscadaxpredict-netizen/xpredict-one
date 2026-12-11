/**
 * Sales -> Enquiries in the shared list format (the owner, 2026-11-26): a list
 * with a status filter and a ⋮ per row, the topbar's box searching it, and an
 * enquiry opening beside the list at its own address with Details, Follow-ups
 * and Quotations.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { quotesOf } from "./salesQuotes";
import { fireEvent, screen, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as enquiriesApi from "../../products/dms/sales/api/enquiries";
import type { Enquiry } from "../../products/dms/sales/api/types";
import DmsRoutes from "../../products/dms/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { contactPerson, CUSTOMER_EXTRAS, me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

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
      email: "",
      ...CUSTOMER_EXTRAS,
      billing_address: { attention: "", street1: "Rajajinagar", street2: "", city: "", state: "", zip_code: "560010", country: "", phone: "" },
      shipping_address: { attention: "", street1: "", street2: "", city: "", state: "", zip_code: "", country: "", phone: "" },
      contacts: [contactPerson("ct-Ravi", "Ravi", "", "9000000001")],
      created_at: "",
    },
    remarks: "Wants a 10 KLD plant",
    status: "OPEN",
    confirmed_quote_id: null,
    contact_id: null,
    contact: null,
    oc_number: null,
    sales_order: null,
    followups: [],
    quotes: [],
    created_at: "2026-11-20T10:00:00Z",
    updated_at: "2026-11-20T10:00:00Z",
    ...overrides,
  };
}

const ENQUIRIES: Enquiry[] = [
  enquiry({
    followups: [
      { id: "f2", remarks: "Call back after budget", next_followup_date: "2026-12-01", entered_date: "2026-11-22T09:00:00Z" },
      { id: "f1", remarks: "First visit", next_followup_date: "2026-11-25", entered_date: "2026-11-21T09:00:00Z" },
    ],
  }),
  enquiry({
    id: "e2",
    enquiry_no: "ENQ/HO/26-27/0002",
    customer_id: "c2",
    customer_name: "Blue Hotels",
    customer: {
      id: "c2",
      name: "Blue Hotels",
      email: "",
      ...CUSTOMER_EXTRAS,
      billing_address: { attention: "", street1: "", street2: "", city: "", state: "", zip_code: "", country: "", phone: "" },
      shipping_address: { attention: "", street1: "", street2: "", city: "", state: "", zip_code: "", country: "", phone: "" },
      contacts: [contactPerson("ct-Meena", "Meena", "", "")],
      created_at: "",
    },
    status: "CLOSED",
    confirmed_quote_id: "q1",
    contact_id: null,
    contact: null,
    oc_number: "OC/HO/26-27/0001",
    sales_order: { id: "o1", order_no: "OC/HO/26-27/0001", status: "CONFIRMED" },
    quotes: [
      {
        id: "q1",
        title: "STP 20 KLD",
        quote_no: "QT/HO/26-27/0001",
        amount: 250000,
        date: "2026-11-21",
        type: "STANDARD",
        status: "CONFIRMED",
        sales_order: { id: "o1", order_no: "OC/HO/26-27/0001", status: "CONFIRMED" },
      } as Enquiry["quotes"][number],
    ],
  }),
];

vi.mock("../../products/dms/sales/api/enquiries", async (importOriginal) => ({
  ...(await importOriginal<typeof enquiriesApi>()),
  fetchEnquiries: vi.fn(() => Promise.resolve(ENQUIRIES)),
  // Every quote of those enquiries, as `quotations/` sends them (2026-12-09).
  fetchQuotations: vi.fn(() => Promise.resolve(quotesOf(ENQUIRIES))),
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

beforeEach(() => {
  vi.mocked(fetchMe).mockResolvedValue(me({ memberships: [ownerMembership()] }));
  window.localStorage.clear();
  useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
});

describe("Sales -> Enquiries in the list format", () => {
  it("lists enquiries with status, a ⋮ per row, and no tab bar repeating the sidebar", async () => {
    renderRoute({ path: "/acme-motors/dms/sales/enquiries", children: screens });

    const table = await screen.findByRole("table");
    expect(within(table).getByRole("rowheader", { name: /Acme Foods/ })).toBeInTheDocument();
    expect(within(table).getByRole("rowheader", { name: /Blue Hotels/ })).toBeInTheDocument();
    expect(within(table).getByText("Open")).toBeInTheDocument();
    expect(within(table).getByRole("button", { name: "More actions for Acme Foods" })).toBeInTheDocument();
    expect(screen.getByText("2 enquiries")).toBeInTheDocument();
    // The old Sales tab bar repeated the sidebar: each Sales page is linked once, from the sidebar.
    expect(screen.getAllByRole("link", { name: "Techno-Commercial" })).toHaveLength(1);
  });

  it("filters by status", async () => {
    renderRoute({ path: "/acme-motors/dms/sales/enquiries", children: screens });

    await screen.findByRole("table");
    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "CLOSED" } });

    const table = screen.getByRole("table");
    expect(within(table).getByRole("rowheader", { name: /Blue Hotels/ })).toBeInTheDocument();
    expect(within(table).queryByRole("rowheader", { name: /Acme Foods/ })).not.toBeInTheDocument();
    expect(screen.getByText("1 enquiry")).toBeInTheDocument();
  });

  it("is searched from the topbar, by customer, number, contact or phone", async () => {
    renderRoute({ path: "/acme-motors/dms/sales/enquiries", children: screens });

    await screen.findByRole("table");
    fireEvent.change(screen.getByPlaceholderText("Search enquiries"), { target: { value: "0002" } });

    const table = screen.getByRole("table");
    expect(within(table).getByRole("rowheader", { name: /Blue Hotels/ })).toBeInTheDocument();
    expect(within(table).queryByRole("rowheader", { name: /Acme Foods/ })).not.toBeInTheDocument();
  });

  it("opens an enquiry beside the list at its own address, with Details, Follow-ups and Quotations", async () => {
    const { router } = renderRoute({ path: "/acme-motors/dms/sales/enquiries", children: screens });

    fireEvent.click(await screen.findByRole("link", { name: "Acme Foods" }));
    expect(router.state.location.pathname).toBe("/acme-motors/dms/sales/enquiries/e1");

    const panel = screen.getByRole("complementary", { name: "Acme Foods" });
    expect(within(panel).getByText("Wants a 10 KLD plant")).toBeInTheDocument();

    fireEvent.click(within(panel).getByRole("tab", { name: "Follow-ups (2)" }));
    const items = within(within(panel).getByRole("tabpanel")).getAllByRole("listitem");
    expect(items).toHaveLength(2);
    // Newest first, marked as the latest.
    expect(within(items[0]!).getByText("Latest")).toBeInTheDocument();
    expect(within(items[0]!).getByText("Call back after budget")).toBeInTheDocument();
  });

  it("shows a closed enquiry's confirmed quote and its order, and offers no new quote", async () => {
    renderRoute({ path: "/acme-motors/dms/sales/enquiries/e2", children: screens });

    const panel = await screen.findByRole("complementary", { name: "Blue Hotels" });
    fireEvent.click(within(panel).getByRole("tab", { name: "Quotations (1)" }));
    const tab = within(panel).getByRole("tabpanel");
    expect(within(tab).getByText("Confirmed")).toBeInTheDocument();
    expect(within(tab).getByText(/OC\/HO\/26-27\/0001/)).toBeInTheDocument();
    expect(within(tab).getByRole("button", { name: "Create quote" })).toHaveAttribute("aria-disabled", "true");

    fireEvent.keyDown(within(tab).getByRole("button", { name: "More actions for STP 20 KLD" }), {
      key: "Enter",
    });
    const menu = await screen.findByRole("menu");
    expect(within(menu).getAllByRole("menuitem").map((item) => item.textContent)).toEqual([
      "View",
      "Delete",
    ]);
  });

  it("says so when the address names an enquiry that no longer exists", async () => {
    renderRoute({ path: "/acme-motors/dms/sales/enquiries/gone", children: screens });

    expect(await screen.findByText(/That enquiry no longer exists/)).toBeInTheDocument();
  });
});
