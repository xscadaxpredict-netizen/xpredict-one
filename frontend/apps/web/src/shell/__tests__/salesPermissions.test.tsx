/**
 * Sales on DMS's section tree (`permissions/0029`, 2026-11-28): a page shows
 * when the person holds its `view`, and every button checks its own
 * permission -- greyed, not hidden, when they lack it -- exactly as the server
 * refuses it. Somebody here may LOOK at Enquiries and Quotations, nothing more.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { quotesOf } from "./salesQuotes";
import { fireEvent, screen, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as enquiriesApi from "../../products/dms/sales/api/enquiries";
import type { Enquiry, Quotation } from "../../products/dms/sales/api/types";
import DmsRoutes from "../../products/dms/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { appAccess, CUSTOMER_EXTRAS, me, membership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

const QUOTE = {
  id: "q1",
  title: "STP 10 KLD",
  quote_no: "QT/HO/26-27/0001",
  amount: 150000,
  date: "2026-11-21",
  type: "STANDARD",
  status: "SENT",
  sales_order: null,
  items: [],
  terms: "",
  selected_bank_id: "",
} as unknown as Quotation;

const ENQUIRIES: Enquiry[] = [
  {
    id: "e1",
    enquiry_no: "ENQ/HO/26-27/0001",
    customer_id: "c1",
    customer_name: "Acme Foods",
    customer: {
      id: "c1",
      name: "Acme Foods",
      email: "",
      ...CUSTOMER_EXTRAS,
      billing_address: { attention: "", street1: "", street2: "", city: "", state: "", zip_code: "", country: "", phone: "" },
      shipping_address: { attention: "", street1: "", street2: "", city: "", state: "", zip_code: "", country: "", phone: "" },
      contacts: [],
      created_at: "",
    },
    remarks: "",
    status: "QUOTED",
    confirmed_quote_id: null,
    contact_id: null,
    contact: null,
    oc_number: null,
    sales_order: null,
    followups: [],
    quotes: [QUOTE],
    created_at: "2026-11-20T10:00:00Z",
    updated_at: "2026-11-20T10:00:00Z",
  },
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
const SALES = "/acme-motors/dms/sales";

/** A member whose DMS role may only look at Enquiries and Quotations (and `extra`). */
function lookerOnly(extra: string[] = []) {
  return membership({
    role: "member",
    apps: [
      appAccess("dms", {
        modules: [
          {
            code: "sales",
            sub_modules: [
              { code: "enquiry", tabs: [] },
              { code: "quotation", tabs: [] },
            ],
          },
        ],
        permissions: ["dms.enquiry.view", "dms.quotation.view", ...extra],
      }),
    ],
  });
}

beforeEach(() => {
  vi.mocked(fetchMe).mockResolvedValue(me({ memberships: [lookerOnly()] }));
  window.localStorage.clear();
  useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
});

async function menuOf(name: string) {
  fireEvent.keyDown(screen.getByRole("button", { name: `More actions for ${name}` }), {
    key: "Enter",
  });
  const menu = await screen.findByRole("menu");
  return Object.fromEntries(
    within(menu)
      .getAllByRole("menuitem")
      .map((item) => [item.textContent, item.hasAttribute("data-disabled")]),
  );
}

describe("pages", () => {
  it("shows only the Sales pages the role may see", async () => {
    renderRoute({ path: `${SALES}/enquiries`, children: screens });
    await screen.findByRole("table");

    const sidebar = screen.getByRole("navigation", { name: "DMS navigation" });
    // The accordion opens the module of the page you are on; open it if not.
    const sales = within(sidebar).getByRole("button", { name: "Sales" });
    if (sales.getAttribute("aria-expanded") !== "true") fireEvent.click(sales);
    expect(within(sidebar).getByRole("link", { name: "Enquiries" })).toBeInTheDocument();
    expect(within(sidebar).getByRole("link", { name: "Quotations" })).toBeInTheDocument();
    for (const hidden of ["Customers", "Sales Orders", "Techno-Commercial", "Commissions"]) {
      expect(within(sidebar).queryByRole("link", { name: hidden })).not.toBeInTheDocument();
    }
  });

  it("answers not-found for a page the role may not see", async () => {
    // Techno-commercial: not in this role's tree. (Commissions moved to Accounts on
    // 2026-12-17 and now redirects there, so it is no longer the example.)
    renderRoute({ path: `${SALES}/techno-commercial`, children: screens });

    expect(await screen.findByRole("heading", { name: "Page not found" })).toBeInTheDocument();
  });

  it("opens Sales on the first page the role may see", async () => {
    const { router } = renderRoute({ path: SALES, children: screens });
    await screen.findByRole("table");

    expect(router.state.location.pathname).toBe(`${SALES}/enquiries`);
  });
});

describe("buttons", () => {
  it("greys New Enquiry and every enquiry action", async () => {
    renderRoute({ path: `${SALES}/enquiries`, children: screens });
    await screen.findByRole("table");

    expect(screen.getByRole("button", { name: /New Enquiry/ })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    expect(await menuOf("Acme Foods")).toEqual({
      Edit: true,
      "Add follow-up": true,
      "Create quote": true,
      Delete: true,
    });
  });

  it("greys Create Quote and every quote action but View", async () => {
    renderRoute({ path: `${SALES}/quotations`, children: screens });
    await screen.findByRole("table");

    expect(screen.getByRole("button", { name: /Create Quote/ })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    expect(await menuOf("STP 10 KLD")).toEqual({
      View: false,
      Revise: true,
      "Convert to sales order": true,
      Reject: true,
      Delete: true,
    });
  });

  it("offers each action once its permission is held", async () => {
    const holder = lookerOnly([
      "dms.quotation.update",
      "dms.order.create",
      "dms.quotation.reject",
      "dms.quotation.delete",
    ]);
    vi.mocked(fetchMe).mockResolvedValue(me({ memberships: [holder] }));
    renderRoute({ path: `${SALES}/quotations`, children: screens });
    await screen.findByRole("table");

    expect(await menuOf("STP 10 KLD")).toEqual({
      View: false,
      Revise: false,
      "Convert to sales order": false,
      Reject: false,
      Delete: false,
    });
  });
});
