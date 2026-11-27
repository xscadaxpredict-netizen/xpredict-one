/**
 * The quote form on its own page (the owner, 2026-11-26). Opened from an
 * enquiry it offers both quote types -- Standard Quote or AMC -- and shows
 * what the quote is for as a read-only Reference field: the enquiry number.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as enquiriesApi from "../../products/dms/sales/api/enquiries";
import type * as sitesApi from "../../products/dms/site-services/api/siteServices";
import type { Enquiry } from "../../products/dms/sales/api/types";
import { fetchProductPresets } from "../../products/dms/sales/api/enquiries";
import DmsRoutes from "../../products/dms/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

const ENQUIRY: Enquiry = {
  id: "e1",
  enquiry_no: "ENQ/HO/26-27/0007",
  customer_id: "c1",
  customer_name: "Acme Foods",
  // The customer holds the contact details (2026-11-27).
  customer: {
    id: "c1",
    name: "Acme Foods",
    contact_person: "Ravi",
    phone: "9000000001",
    email: "",
    address: "Rajajinagar",
    pincode: "560010",
    created_at: "",
  },
  remarks: "",
  status: "PENDING",
  confirmed_quote_id: null,
  oc_number: null,
  followups: [],
  quotes: [],
  created_at: "2026-11-20T10:00:00Z",
  updated_at: "2026-11-20T10:00:00Z",
};

vi.mock("../../products/dms/sales/api/enquiries", async (importOriginal) => ({
  ...(await importOriginal<typeof enquiriesApi>()),
  fetchEnquiries: vi.fn(() => Promise.resolve([ENQUIRY])),
  fetchBanks: vi.fn(() => Promise.resolve([])),
  fetchProductPresets: vi.fn(() => Promise.resolve([])),
  fetchDealerProfile: vi.fn(() => Promise.resolve(null)),
}));

vi.mock("../../products/dms/site-services/api/siteServices", async (importOriginal) => ({
  ...(await importOriginal<typeof sitesApi>()),
  listSites: vi.fn(() => Promise.resolve([])),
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
const BACK = encodeURIComponent("/acme-motors/dms/sales/enquiries/e1");

beforeEach(() => {
  vi.mocked(fetchMe).mockResolvedValue(me({ memberships: [ownerMembership()] }));
  window.localStorage.clear();
  useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
});

describe("the quote form, opened from an enquiry", () => {
  it("is a page, offers every quote type, and shows the enquiry number as its Reference", async () => {
    renderRoute({
      path: `/acme-motors/dms/sales/quotations/new?enquiry=e1&back=${BACK}`,
      children: screens,
    });

    expect(await screen.findByRole("heading", { level: 1, name: "New Quote" })).toBeInTheDocument();
    const details = screen.getByRole("region", { name: "Quote details" });

    const type = within(details).getByRole("combobox", { name: "Quote Type" });
    expect(type).toBeEnabled();
    expect(within(type).getAllByRole("option").map((option) => option.textContent)).toEqual([
      "Standard Quote",
      "AMC Quote",
    ]);

    expect(await within(details).findByLabelText("Reference")).toHaveValue("ENQ/HO/26-27/0007");
    // The enquiry is fixed by the page: no picker, and no box above the form any more.
    expect(within(details).queryByText(/Select Enquiry/)).not.toBeInTheDocument();
    expect(screen.queryByText("Quotation for enquiry")).not.toBeInTheDocument();
  });

  it("keeps the same Reference when the type is changed to AMC", async () => {
    renderRoute({
      path: `/acme-motors/dms/sales/quotations/new?enquiry=e1&back=${BACK}`,
      children: screens,
    });

    const details = await screen.findByRole("region", { name: "Quote details" });
    // Once the form has filled itself in from the enquiry (its first render is empty).
    await within(details).findByLabelText("Reference");
    await screen.findByDisplayValue("Acme Foods");
    fireEvent.change(within(details).getByRole("combobox", { name: "Quote Type" }), {
      target: { value: "AMC" },
    });
    expect(within(details).getByLabelText("Reference")).toHaveValue("ENQ/HO/26-27/0007");
    expect(await within(details).findByText("AMC Type")).toBeInTheDocument();
  });

  it("goes back to the enquiry on Cancel", async () => {
    const { router } = renderRoute({
      path: `/acme-motors/dms/sales/quotations/new?enquiry=e1&back=${BACK}`,
      children: screens,
    });

    fireEvent.click(await screen.findByRole("button", { name: "Cancel" }));
    expect(router.state.location.pathname).toBe("/acme-motors/dms/sales/enquiries/e1");
  });
});

describe("Reference Type and Reference (the owner, 2026-11-27)", () => {
  const FROM_QUOTATIONS = `/acme-motors/dms/sales/quotations/new?back=${encodeURIComponent(
    "/acme-motors/dms/sales/quotations",
  )}`;

  it("a standard quote is for an enquiry, picked as its Reference", async () => {
    renderRoute({ path: FROM_QUOTATIONS, children: screens });
    const details = await screen.findByRole("region", { name: "Quote details" });

    const referenceType = within(details).getByRole("combobox", { name: "Reference Type" });
    expect(referenceType).toHaveValue("ENQUIRY");
    expect(referenceType).toBeDisabled();
    const reference = within(details).getByRole("combobox", { name: /Reference \*/ });
    expect(reference).toHaveAttribute("id", "quote-reference-enquiry");
    expect(await within(reference).findByRole("option", { name: /ENQ\/HO\/26-27\/0007/ })).toBeInTheDocument();
  });

  it("an AMC chooses: a confirmed order (the default) or an enquiry", async () => {
    renderRoute({ path: FROM_QUOTATIONS, children: screens });
    const details = await screen.findByRole("region", { name: "Quote details" });
    // Once the form has loaded (it resets itself on load; Q86).
    await within(details).findByRole("option", { name: /ENQ\/HO\/26-27\/0007/ });
    await waitFor(() => expect(within(details).getByRole("combobox", { name: "Quote Type" })).toBeEnabled());

    fireEvent.change(within(details).getByRole("combobox", { name: "Quote Type" }), {
      target: { value: "AMC" },
    });
    const referenceType = within(details).getByRole("combobox", { name: "Reference Type" });
    expect(referenceType).toBeEnabled();
    expect(within(referenceType).getAllByRole("option").map((o) => o.textContent)).toEqual([
      "Order confirmation (OC)",
      "Enquiry",
    ]);
    expect(referenceType).toHaveValue("ORDER_CONFIRMATION");
    expect(within(details).getByRole("combobox", { name: /Reference \*/ })).toHaveAttribute(
      "id",
      "quote-reference-order",
    );

    fireEvent.change(referenceType, { target: { value: "ENQUIRY" } });
    expect(within(details).getByRole("combobox", { name: /Reference \*/ })).toHaveAttribute(
      "id",
      "quote-reference-enquiry",
    );
  });

  it("opened from an enquiry, both are fixed and read only", async () => {
    renderRoute({
      path: `/acme-motors/dms/sales/quotations/new?enquiry=e1&back=${BACK}`,
      children: screens,
    });
    const details = await screen.findByRole("region", { name: "Quote details" });

    const referenceType = within(details).getByRole("combobox", { name: "Reference Type" });
    expect(referenceType).toHaveValue("ENQUIRY");
    expect(referenceType).toBeDisabled();
    expect(await within(details).findByLabelText("Reference")).toHaveValue("ENQ/HO/26-27/0007");
  });
});

describe("quote lines pick DMS items (2026-11-27)", () => {
  it("offers code · name, any sellable item; a picked item fills its unit and sales description", async () => {
    vi.mocked(fetchProductPresets).mockResolvedValue([
      {
        id: "p1",
        name: "RO Membrane 4040",
        item_code: "ITM-0002",
        unit: "set",
        sales_description: "RO element",
        hsn: "842199",
        base_price: 8500,
        gst_rate: 18,
      },
      { id: "p2", name: "AMC plan", unit: "year", sales_description: "", hsn: "", base_price: 1, gst_rate: 18 },
    ]);
    renderRoute({
      path: `/acme-motors/dms/sales/quotations/new?enquiry=e1&back=${BACK}`,
      children: screens,
    });
    await screen.findByDisplayValue("Acme Foods");

    // The first line, which the form starts with.
    const [option] = await screen.findAllByRole("option", { name: "ITM-0002 · RO Membrane 4040" });
    // No categories any more: a standard quote offers every sellable item.
    expect(screen.getAllByRole("option", { name: "AMC plan" }).length).toBeGreaterThan(0);
    fireEvent.change(option!.closest("select")!, { target: { value: "p1" } });

    expect(screen.getByRole("combobox", { name: "Unit of line 1" })).toHaveValue("set");
    expect(screen.getByDisplayValue("RO element")).toBeInTheDocument();
  });
});
