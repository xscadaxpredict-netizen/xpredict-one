/**
 * Sales -> Techno-Commercial in the shared list format (the owner, 2026-11-26):
 * every document, a filter (on a quotation / on a customer / general), the topbar's
 * search, a ⋮ per row, a document opening beside the list, and Upload / Edit
 * in the white dialog. A document is for a customer, or one of its quotations,
 * or general (2026-12-24).
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as technoApi from "../../products/dms/sales/api/technoCommercial";
import {
  updateTechnoCommercialDocument,
  uploadTechnoCommercialDocument,
  type TechnoCommercialDocument,
} from "../../products/dms/sales/api/technoCommercial";
import DmsRoutes from "../../products/dms/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

function doc(overrides: Partial<TechnoCommercialDocument>): TechnoCommercialDocument {
  return {
    id: "d1",
    title: "STP proposal",
    file_url: "/media/tc/stp.pdf",
    file_name: "stp.pdf",
    file_size: "120 KB",
    mime_type: "application/pdf",
    notes: "",
    customer: "c1",
    customer_name: "Phoenix Mall",
    site: null,
    site_name: "",
    quotation: "q1",
    quote_number: "QT/HO/26-27/0001",
    created_by_user_id: null,
    updated_by_user_id: null,
    created_at: "2026-11-20T10:00:00Z",
    updated_at: "2026-11-21T10:00:00Z",
    ...overrides,
  };
}

const DOCUMENTS: TechnoCommercialDocument[] = [
  doc({}),
  doc({
    id: "d2",
    title: "Company profile",
    file_name: "profile.pdf",
    customer: null,
    customer_name: "",
    quotation: null,
    quote_number: "",
    notes: "For every customer",
  }),
  // From before a document had a customer: a name typed in.
  doc({
    id: "d3",
    title: "Hotel layout",
    customer: null,
    customer_name: "Blue Hotels",
    site_name: "Blue Hotels",
    quotation: null,
    quote_number: "",
  }),
];

const quote = (id: string, quote_no: string, title: string, customer: [string, string]) => ({
  id,
  quote_no,
  title,
  status: "SENT" as const,
  created_at: "2026-11-20T10:00:00Z",
  customer_id: customer[0],
  customer_name: customer[1],
});
const CHOICES: technoApi.TechnoCommercialChoices = {
  customers: [
    { id: "c1", name: "Phoenix Mall", detail: "98400 11111" },
    { id: "c2", name: "Green Villas", detail: "" },
    { id: "c3", name: "New Lead", detail: "" },
  ],
  quotations: [
    quote("q3", "QT/HO/26-27/0003", "Pond", ["c2", "Green Villas"]),
    quote("q2", "QT/HO/26-27/0002", "STP AMC", ["c1", "Phoenix Mall"]),
    quote("q1", "QT/HO/26-27/0001", "STP supply", ["c1", "Phoenix Mall"]),
  ],
};

vi.mock("../../products/dms/sales/api/technoCommercial", async (importOriginal) => ({
  ...(await importOriginal<typeof technoApi>()),
  fetchTechnoCommercialDocuments: vi.fn(() => Promise.resolve(DOCUMENTS)),
  fetchTechnoCommercialChoices: vi.fn(() => Promise.resolve(CHOICES)),
  uploadTechnoCommercialDocument: vi.fn(() => Promise.resolve(DOCUMENTS[0])),
  updateTechnoCommercialDocument: vi.fn(() => Promise.resolve(DOCUMENTS[0])),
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
const BASE = "/acme-motors/dms/sales/techno-commercial";

/*
 * jsdom has no `showModal()` / `close()` on <dialog>. Just enough of them for
 * the upload dialog: `open` and the `close` event.
 */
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
  vi.mocked(uploadTechnoCommercialDocument).mockClear();
  vi.mocked(updateTechnoCommercialDocument).mockClear();
  vi.mocked(fetchMe).mockResolvedValue(me({ memberships: [ownerMembership()] }));
  window.localStorage.clear();
  useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
});

async function menuOf(name: string) {
  fireEvent.keyDown(screen.getByRole("button", { name: `More actions for ${name}` }), { key: "Enter" });
  const menu = await screen.findByRole("menu");
  return within(menu).getAllByRole("menuitem");
}

describe("Sales -> Techno-Commercial in the list format", () => {
  it("lists every document with its customer and quotation, or General", async () => {
    renderRoute({ path: BASE, children: screens });

    const table = await screen.findByRole("table");
    expect(within(table).getAllByRole("rowheader")).toHaveLength(3);
    expect(screen.getByText("3 documents")).toBeInTheDocument();
    const linked = within(table).getByRole("rowheader", { name: /STP proposal/ }).closest("tr")!;
    expect(within(linked).getByText("Phoenix Mall")).toBeInTheDocument();
    expect(within(linked).getByText("QT/HO/26-27/0001")).toBeInTheDocument();
    const general = within(table).getByRole("rowheader", { name: /Company profile/ }).closest("tr")!;
    expect(within(general).getByText("General")).toBeInTheDocument();
    // Its own search box is gone: the topbar's searches this page.
    expect(screen.getByPlaceholderText("Search documents")).toBeInTheDocument();
  });

  it("filters linked and general documents, and is searched from the topbar", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "general" } });
    expect(
      within(screen.getByRole("table")).getAllByRole("rowheader").map((row) => row.textContent),
    ).toEqual([expect.stringContaining("Company profile")]);

    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "quotation" } });
    expect(
      within(screen.getByRole("table")).getAllByRole("rowheader").map((row) => row.textContent),
    ).toEqual([expect.stringContaining("STP proposal")]);

    // A typed-in customer of an older document counts as one.
    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "customer" } });
    expect(
      within(screen.getByRole("table")).getAllByRole("rowheader").map((row) => row.textContent),
    ).toEqual([expect.stringContaining("Hotel layout")]);

    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "all" } });
    fireEvent.change(screen.getByPlaceholderText("Search documents"), { target: { value: "every customer" } });
    expect(
      within(screen.getByRole("table")).getAllByRole("rowheader").map((row) => row.textContent),
    ).toEqual([expect.stringContaining("Company profile")]);
  });

  it("offers View, Download, Edit and Delete on a row", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    expect((await menuOf("STP proposal")).map((item) => item.textContent)).toEqual([
      "View",
      "Download",
      "Edit",
      "Delete",
    ]);
  });

  it("opens a document beside the list at its own address", async () => {
    renderRoute({ path: `${BASE}/d2`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "Company profile" });
    expect(within(panel).getByRole("tab", { name: "Details" })).toHaveAttribute("aria-selected", "true");
    expect(within(panel).getByText("For every customer")).toBeInTheDocument();
    expect(within(panel).getByRole("button", { name: "View" })).toBeInTheDocument();
    expect(within(panel).getByRole("button", { name: "Download" })).toBeInTheDocument();
  });

  it("opens its customer and quotation from the panel", async () => {
    renderRoute({ path: `${BASE}/d1`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "STP proposal" });
    expect(within(panel).getByRole("link", { name: "Phoenix Mall" })).toHaveAttribute(
      "href",
      "/acme-motors/dms/sales/customers/c1",
    );
    expect(within(panel).getByRole("link", { name: "QT/HO/26-27/0001" })).toHaveAttribute(
      "href",
      "/acme-motors/dms/sales/quotations/q1",
    );
  });

  it("says so when the address names a document that is gone", async () => {
    renderRoute({ path: `${BASE}/missing`, children: screens });

    expect(await screen.findByText(/That document no longer exists/)).toBeInTheDocument();
  });

  it("edits in the white dialog, filled in with the document", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.click((await menuOf("STP proposal")).find((item) => item.textContent === "Edit")!);
    const dialog = await screen.findByRole("dialog", { name: "Edit Document" });
    expect(within(dialog).getByLabelText(/Title/)).toHaveValue("STP proposal");
    expect(within(dialog).getByLabelText("Customer")).toHaveValue("Phoenix Mall");
    expect(within(dialog).getByLabelText("Quotation (optional)")).toHaveValue("QT/HO/26-27/0001");
    expect(within(dialog).getByText("stp.pdf")).toBeInTheDocument();

    fireEvent.change(within(dialog).getByLabelText(/Title/), { target: { value: "STP proposal v2" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));

    await waitFor(() => expect(updateTechnoCommercialDocument).toHaveBeenCalled());
    const [, id, formData] = vi.mocked(updateTechnoCommercialDocument).mock.calls[0]!;
    expect(id).toBe("d1");
    expect(formData.get("title")).toBe("STP proposal v2");
    // Not touched, so not sent: the server keeps them.
    expect(formData.has("customer")).toBe(false);
    expect(formData.has("quotation")).toBe(false);
  });

  it("refuses an upload with no file, inside the dialog", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.click(screen.getByRole("button", { name: "Upload Document" }));
    const dialog = await screen.findByRole("dialog", { name: "Upload Document" });
    fireEvent.change(within(dialog).getByLabelText(/Title/), { target: { value: "Something" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Upload" }));

    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Please choose a file to upload.");
  });

  it("says what is missing under each field, not at the bottom", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.click(screen.getByRole("button", { name: "Upload Document" }));
    const dialog = await screen.findByRole("dialog", { name: "Upload Document" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Upload" }));

    // Both at once, the title's tied to its box (found in the browser: one
    // message at the foot of a scrolling dialog was never seen).
    const alerts = await within(dialog).findAllByRole("alert");
    expect(alerts.map((alert) => alert.textContent)).toEqual([
      "Please choose a file to upload.",
      "Document title is required.",
    ]);
    expect(within(dialog).getByLabelText(/Title/)).toHaveAccessibleDescription("Document title is required.");
  });
});

describe("who a techno-commercial document is for (2026-12-24)", () => {
  async function openUpload() {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");
    fireEvent.click(screen.getByRole("button", { name: "Upload Document" }));
    const dialog = await screen.findByRole("dialog", { name: "Upload Document" });
    await waitFor(() =>
      expect(within(dialog).getByLabelText("Customer")).toHaveAttribute(
        "placeholder",
        "Search and pick a customer",
      ),
    );
    const file = new File(["x"], "stp.pdf", { type: "application/pdf" });
    fireEvent.change(dialog.querySelector('input[type="file"]')!, { target: { files: [file] } });
    return dialog;
  }
  const customerBox = (dialog: HTMLElement) => within(dialog).getByLabelText("Customer");
  const quoteBox = (dialog: HTMLElement) => within(dialog).getByLabelText("Quotation (optional)");
  function pick(dialog: HTMLElement, box: HTMLElement, option: RegExp) {
    fireEvent.focus(box);
    fireEvent.mouseDown(within(dialog).getByRole("option", { name: option }));
    fireEvent.blur(box);
  }
  async function sent(dialog: HTMLElement) {
    fireEvent.click(within(dialog).getByRole("button", { name: "Upload" }));
    await waitFor(() => expect(uploadTechnoCommercialDocument).toHaveBeenCalled());
    const form = vi.mocked(uploadTechnoCommercialDocument).mock.calls[0]![1];
    return [form.get("customer"), form.get("quotation")];
  }

  it("a customer with several quotations: none is guessed, theirs are listed", async () => {
    const dialog = await openUpload();
    pick(dialog, customerBox(dialog), /Phoenix Mall/);

    expect(quoteBox(dialog)).toHaveValue("");
    expect(within(dialog).getByText(/This customer has 2 quotations/)).toBeInTheDocument();
    fireEvent.focus(quoteBox(dialog));
    const list = within(dialog).getByRole("listbox");
    expect(within(list).getAllByRole("option").map((o) => o.textContent)).toEqual([
      expect.stringContaining("QT/HO/26-27/0002"),
      expect.stringContaining("QT/HO/26-27/0001"),
    ]);
    pick(dialog, quoteBox(dialog), /0002/);
    expect(await sent(dialog)).toEqual(["c1", "q2"]);
  });

  it("left without a quotation, it is uploaded to the customer", async () => {
    const dialog = await openUpload();
    pick(dialog, customerBox(dialog), /Phoenix Mall/);

    expect(await sent(dialog)).toEqual(["c1", null]);
  });

  it("a customer's only quotation is filled in, and can be cleared", async () => {
    const dialog = await openUpload();
    pick(dialog, customerBox(dialog), /Green Villas/);
    expect(quoteBox(dialog)).toHaveValue("QT/HO/26-27/0003");

    fireEvent.change(quoteBox(dialog), { target: { value: "" } });
    expect(await sent(dialog)).toEqual(["c2", null]);
  });

  it("a customer with no quotation says so", async () => {
    const dialog = await openUpload();
    pick(dialog, customerBox(dialog), /New Lead/);

    expect(within(dialog).getByText(/This customer has no quotation/)).toBeInTheDocument();
    expect(await sent(dialog)).toEqual(["c3", null]);
  });

  it("a quotation picked first brings its customer", async () => {
    const dialog = await openUpload();
    pick(dialog, quoteBox(dialog), /0003/);

    expect(customerBox(dialog)).toHaveValue("Green Villas");
    expect(await sent(dialog)).toEqual(["c2", "q3"]);
  });

  it("another customer takes the old one's quotation off", async () => {
    const dialog = await openUpload();
    pick(dialog, quoteBox(dialog), /0001/);
    fireEvent.change(customerBox(dialog), { target: { value: "New" } });
    pick(dialog, customerBox(dialog), /New Lead/);

    expect(quoteBox(dialog)).toHaveValue("");
  });

  it("refuses words that were typed and not picked", async () => {
    const dialog = await openUpload();
    fireEvent.change(quoteBox(dialog), { target: { value: "QT/99" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Upload" }));

    expect(within(dialog).getByRole("alert")).toHaveTextContent("Pick a quotation from the list");
    expect(uploadTechnoCommercialDocument).not.toHaveBeenCalled();
  });

  it("taking a saved document off its quotation keeps the customer", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");
    fireEvent.click((await menuOf("STP proposal")).find((item) => item.textContent === "Edit")!);
    const dialog = await screen.findByRole("dialog", { name: "Edit Document" });
    fireEvent.change(quoteBox(dialog), { target: { value: "" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));

    await waitFor(() => expect(updateTechnoCommercialDocument).toHaveBeenCalled());
    const form = vi.mocked(updateTechnoCommercialDocument).mock.calls[0]![2];
    // The customer is not sent, so the server keeps it.
    expect([form.get("customer"), form.get("quotation")]).toEqual([null, ""]);
  });
});
