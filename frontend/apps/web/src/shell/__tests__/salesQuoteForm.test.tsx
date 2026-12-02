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
import { fetchEnquiries, fetchProductPresets } from "../../products/dms/sales/api/enquiries";
import DmsRoutes from "../../products/dms/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { contactPerson, CUSTOMER_EXTRAS, me, ownerMembership } from "./factories";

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
    email: "",
    ...CUSTOMER_EXTRAS,
    billing_address: { attention: "", street1: "Rajajinagar", street2: "", city: "", state: "", zip_code: "560010", country: "", phone: "" },
    shipping_address: { attention: "", street1: "", street2: "", city: "", state: "", zip_code: "", country: "", phone: "" },
    contacts: [contactPerson("ct-Ravi", "Ravi", "", "9000000001")],
    created_at: "",
  },
  remarks: "",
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

  it("starts the To block from the customer's email, GSTIN and place of supply", async () => {
    vi.mocked(fetchEnquiries).mockResolvedValueOnce([
      {
        ...ENQUIRY,
        customer: {
          ...ENQUIRY.customer,
          email: "accounts@acme.example",
          gstin: "29AABCU9603R1ZJ",
          place_of_supply: "Karnataka",
        },
      },
    ]);
    renderRoute({
      path: `/acme-motors/dms/sales/quotations/new?enquiry=e1&back=${BACK}`,
      children: screens,
    });
    await screen.findByRole("heading", { level: 1, name: "New Quote" });

    expect(await screen.findByDisplayValue("29AABCU9603R1ZJ")).toBeInTheDocument();
    expect(screen.getByDisplayValue("accounts@acme.example")).toBeInTheDocument();
    expect(screen.getByDisplayValue("Karnataka")).toBeInTheDocument();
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

describe("every quote is for an enquiry; Standard or AMC (the owner, 2026-11-28)", () => {
  const FROM_QUOTATIONS = `/acme-motors/dms/sales/quotations/new?back=${encodeURIComponent(
    "/acme-motors/dms/sales/quotations",
  )}`;

  it("picks the enquiry, and the reference is that enquiry's number", async () => {
    renderRoute({ path: FROM_QUOTATIONS, children: screens });
    const details = await screen.findByRole("region", { name: "Quote details" });

    expect(within(details).queryByRole("combobox", { name: "Reference Type" })).not.toBeInTheDocument();
    const enquiry = within(details).getByRole("combobox", { name: /Enquiry \*/ });
    expect(await within(enquiry).findByRole("option", { name: /ENQ\/HO\/26-27\/0007/ })).toBeInTheDocument();
    fireEvent.change(enquiry, { target: { value: "e1" } });
    expect(await within(details).findByLabelText("Reference")).toHaveValue("ENQ/HO/26-27/0007");
  });

  it("switches the AMC fields on only for an AMC, on the same enquiry", async () => {
    renderRoute({
      path: `/acme-motors/dms/sales/quotations/new?enquiry=e1&back=${BACK}`,
      children: screens,
    });
    const details = await screen.findByRole("region", { name: "Quote details" });
    await waitFor(() => expect(within(details).getByRole("combobox", { name: "Quote Type" })).toBeEnabled());

    expect(within(details).getByLabelText("AMC Type")).toBeDisabled();
    expect(within(details).getByLabelText(/Service Interval/)).toBeDisabled();

    fireEvent.change(within(details).getByRole("combobox", { name: "Quote Type" }), {
      target: { value: "AMC" },
    });
    expect(within(details).getByLabelText("AMC Type")).toBeEnabled();
    expect(within(details).getByLabelText(/Service Interval/)).toBeEnabled();
    // Still for the same enquiry, whatever the type.
    expect(within(details).getByLabelText("Reference")).toHaveValue("ENQ/HO/26-27/0007");
  });

  it("offers Net 15 / 30 / 45 / 90 validity, Net 30 by default, counted from sending", async () => {
    // 2026-11-30: validity is its own field; the default terms no longer say it.
    renderRoute({
      path: `/acme-motors/dms/sales/quotations/new?enquiry=e1&back=${BACK}`,
      children: screens,
    });
    const details = await screen.findByRole("region", { name: "Quote details" });
    await screen.findByDisplayValue("Acme Foods");

    const validity = within(details).getByRole("combobox", { name: "Validity" });
    expect(within(validity).getAllByRole("option").map((o) => o.textContent)).toEqual([
      "Net 15",
      "Net 30",
      "Net 45",
      "Net 90",
    ]);
    expect(validity).toHaveValue("30");
    fireEvent.change(validity, { target: { value: "45" } });
    expect(within(details).getByText("Valid for 45 days from the day it is sent.")).toBeInTheDocument();
    expect(screen.queryByDisplayValue(/Validity: 30 days/)).not.toBeInTheDocument();
  });

  it("saves as a draft or sends", async () => {
    renderRoute({
      path: `/acme-motors/dms/sales/quotations/new?enquiry=e1&back=${BACK}`,
      children: screens,
    });
    expect(await screen.findByRole("button", { name: "Save as Draft" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save and Send" })).toBeInTheDocument();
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
