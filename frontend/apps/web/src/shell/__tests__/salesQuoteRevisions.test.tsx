/**
 * QUOTE REVISIONS on Sales -> Quotations (the owner, 2026-11-30): a sent quote
 * is never edited -- Revise (with a reason) makes a new draft version, "-R1",
 * "-R2", and keeps the old one as Revised. The list shows each quote's latest
 * version; the earlier ones are on the open quote's Revisions tab.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { quotesOf } from "./salesQuotes";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as enquiriesApi from "../../products/dms/sales/api/enquiries";
import type * as salesOrdersApi from "../../products/dms/sales/api/salesOrders";
import { fetchEnquiries, fetchQuotations, reviseQuotation } from "../../products/dms/sales/api/enquiries";
import type { Enquiry, Quotation } from "../../products/dms/sales/api/types";
import { versionsOf } from "../../products/dms/sales/components/salesWords";
import DmsRoutes from "../../products/dms/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { aCustomer, me, ownerMembership } from "./factories";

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
    status: "SENT",
    sales_order: null,
    revised_from_id: null,
    revision_no: 0,
    revision_reason: "",
    items: [],
    terms: "",
    selected_bank_id: "",
    ...overrides,
  } as Quotation;
}

/** The original (revised), its first revision (sent), and another quote. */
const ORIGINAL = quote({ status: "REVISED" });
const R1 = quote({
  id: "q1r1",
  quote_no: "QT/HO/26-27/0001-R1",
  amount: 140000,
  revised_from_id: "q1",
  revision_no: 1,
  revision_reason: "Customer asked for a lower price",
});
const R2_DRAFT = quote({
  id: "q1r2",
  quote_no: "QT/HO/26-27/0001-R2",
  status: "DRAFT",
  revised_from_id: "q1r1",
  revision_no: 2,
  revision_reason: "Added a softener",
});

function enquiryWith(quotes: Quotation[]): Enquiry {
  return {
    id: "e1",
    enquiry_no: "ENQ/HO/26-27/0001",
    customer_id: "c1",
    customer_name: "Acme Foods",
    customer: aCustomer(),
    remarks: "",
    status: "QUOTED",
    confirmed_quote_id: null,
    contact_id: null,
    contact: null,
    oc_number: null,
    sales_order: null,
    followups: [],
    quotes,
    created_at: "2026-11-20T10:00:00Z",
    updated_at: "2026-11-20T10:00:00Z",
  };
}

vi.mock("../../products/dms/sales/api/enquiries", async (importOriginal) => ({
  ...(await importOriginal<typeof enquiriesApi>()),
  fetchEnquiries: vi.fn(),
  // Every quote of those enquiries, as `quotations/` sends them (2026-12-09).
  fetchQuotations: vi.fn(),
  reviseQuotation: vi.fn(),
}));

vi.mock("../../products/dms/sales/api/salesOrders", async (importOriginal) => ({
  ...(await importOriginal<typeof salesOrdersApi>()),
  fetchSalesOrders: vi.fn(() => Promise.resolve([])),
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
const BASE = "/acme-motors/dms/sales/quotations";

beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
    this.removeAttribute("open");
    this.dispatchEvent(new Event("close"));
  };
});

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(fetchMe).mockResolvedValue(me({ memberships: [ownerMembership()] }));
  vi.mocked(fetchEnquiries).mockResolvedValue([enquiryWith([ORIGINAL, R1])]);
  // The quote list follows whatever the enquiries are (as the server would).
  vi.mocked(fetchQuotations).mockImplementation(async (orgSlug) =>
    quotesOf(await vi.mocked(fetchEnquiries)(orgSlug)),
  );
  window.localStorage.clear();
  useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
});

async function menuOf(name: string) {
  fireEvent.keyDown(screen.getAllByRole("button", { name: `More actions for ${name}` })[0]!, {
    key: "Enter",
  });
  const menu = await screen.findByRole("menu");
  return within(menu)
    .getAllByRole("menuitem")
    .map((item) => item.textContent);
}

describe("Quote revisions", () => {
  it("lists each quote once: its latest version", async () => {
    renderRoute({ path: BASE, children: screens });

    const table = await screen.findByRole("table");
    expect(within(table).getAllByRole("rowheader")).toHaveLength(1);
    expect(within(table).getByText("QT/HO/26-27/0001-R1")).toBeInTheDocument();
    expect(within(table).queryByText("QT/HO/26-27/0001")).not.toBeInTheDocument();
    expect(screen.getByText("1 quotation")).toBeInTheDocument();
  });

  it("offers Revise, not Edit, on a sent quote", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    const items = await menuOf("STP 10 KLD");
    expect(items).toContain("Revise");
    expect(items).not.toContain("Edit");
  });

  it("asks why, revises, and opens the new draft in the quote form", async () => {
    const newDraft = quote({
      id: "q1r2",
      quote_no: "QT/HO/26-27/0001-R2",
      status: "DRAFT",
      revised_from_id: "q1r1",
      revision_no: 2,
      revision_reason: "Added a softener",
    });
    vi.mocked(reviseQuotation).mockImplementation(() => {
      // The server now holds the new draft, and R1 is revised.
      vi.mocked(fetchEnquiries).mockResolvedValue([
        enquiryWith([ORIGINAL, { ...R1, status: "REVISED" }, newDraft]),
      ]);
      return Promise.resolve(newDraft);
    });
    const { router } = renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    await menuOf("STP 10 KLD");
    fireEvent.click(screen.getByRole("menuitem", { name: "Revise" }));
    const dialog = await screen.findByRole("dialog", { name: /Revise QT\/HO\/26-27\/0001-R1/ });
    // No reason, no revision.
    fireEvent.click(within(dialog).getByRole("button", { name: "Revise" }));
    expect(await within(dialog).findByText("Say why the quote is being revised.")).toBeInTheDocument();
    expect(reviseQuotation).not.toHaveBeenCalled();

    fireEvent.change(within(dialog).getByLabelText(/Reason/), { target: { value: "Added a softener" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Revise" }));

    await waitFor(() =>
      expect(reviseQuotation).toHaveBeenCalledWith("acme-motors", "e1", "q1r1", "Added a softener"),
    );
    await waitFor(() => expect(router.state.location.pathname).toBe(`${BASE}/q1r2/edit`));
    // The form found the new draft: no "no longer exists" on the way.
    expect(screen.queryByText(/no longer exists/)).not.toBeInTheDocument();
  });

  it("shows every version on the Revisions tab, and an earlier one opens read only", async () => {
    vi.mocked(fetchEnquiries).mockResolvedValue([
      enquiryWith([ORIGINAL, { ...R1, status: "REVISED" }, R2_DRAFT]),
    ]);
    const { router } = renderRoute({ path: `${BASE}/q1r2`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "STP 10 KLD" });
    fireEvent.click(within(panel).getByRole("tab", { name: "Revisions (3)" }));
    const tab = within(panel).getByRole("tabpanel");
    const rows = within(tab).getAllByRole("row").slice(1);
    expect(rows.map((row) => within(row).getAllByRole("cell")[0]!.textContent)).toEqual([
      "QT/HO/26-27/0001",
      "QT/HO/26-27/0001-R1Customer asked for a lower price",
      "QT/HO/26-27/0001-R2Added a softener",
    ]);

    fireEvent.click(within(tab).getByRole("link", { name: "QT/HO/26-27/0001" }));
    await waitFor(() => expect(router.state.location.pathname).toBe(`${BASE}/q1`));
    // An earlier version: no Revise, no Edit, no Delete. (The panel's own ⋮:
    // the list's row is the live draft, of the same title.)
    const earlier = await screen.findByRole("complementary", { name: "STP 10 KLD" });
    expect(within(earlier).getByText(/An earlier version, replaced by a revision/)).toBeInTheDocument();
    fireEvent.keyDown(within(earlier).getByRole("button", { name: "More actions for STP 10 KLD" }), {
      key: "Enter",
    });
    const menu = await screen.findByRole("menu");
    expect(within(menu).getAllByRole("menuitem").map((item) => item.textContent)).toEqual(["View"]);
  });

  it("does not open a sent quote in the quote form", async () => {
    renderRoute({ path: `${BASE}/q1r1/edit`, children: screens });

    expect(await screen.findByText(/is sent, so it is not edited/)).toBeInTheDocument();
    expect(screen.getByText(/Revise it from Quotations/)).toBeInTheDocument();
  });
});

describe("versionsOf", () => {
  it("finds the whole line from any version, original first", () => {
    const quotes = [R2_DRAFT, quote({ id: "other", quote_no: "QT/HO/26-27/0009" }), ORIGINAL, R1];
    for (const from of [ORIGINAL, R1, R2_DRAFT]) {
      expect(versionsOf(from, quotes).map((q) => q.id)).toEqual(["q1", "q1r1", "q1r2"]);
    }
  });

  it("is just the quote when it was never revised", () => {
    const solo = quote({ id: "solo" });
    expect(versionsOf(solo, [solo])).toEqual([solo]);
  });
});
