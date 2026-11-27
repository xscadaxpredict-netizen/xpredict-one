/**
 * Sales -> Techno-Commercial in the shared list format (the owner, 2026-11-26):
 * every document, a filter (all / linked to a site / general), the topbar's
 * search, a ⋮ per row, a document opening beside the list, and Upload / Edit
 * in the white dialog.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as technoApi from "../../products/dms/sales/api/technoCommercial";
import {
  updateTechnoCommercialDocument,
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
    site: "s1",
    site_name: "Phoenix Mall",
    quotation: null,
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
    site: null,
    site_name: "",
    quote_number: "",
    notes: "For every customer",
  }),
  doc({ id: "d3", title: "Hotel layout", site: null, site_name: "Blue Hotels", quote_number: "" }),
];

vi.mock("../../products/dms/sales/api/technoCommercial", async (importOriginal) => ({
  ...(await importOriginal<typeof technoApi>()),
  fetchTechnoCommercialDocuments: vi.fn(() => Promise.resolve(DOCUMENTS)),
  updateTechnoCommercialDocument: vi.fn(() => Promise.resolve(DOCUMENTS[0])),
}));

vi.mock("../../products/dms/site-services/api/siteServices", async (importOriginal) => ({
  ...(await importOriginal<object>()),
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
  it("lists every document with its site and quote, or General", async () => {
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

    // A typed-in customer counts as linked, like a picked site.
    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "site" } });
    expect(within(screen.getByRole("table")).getAllByRole("rowheader")).toHaveLength(2);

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
    expect(within(dialog).getByLabelText("Quote reference")).toHaveValue("QT/HO/26-27/0001");
    expect(within(dialog).getByText("stp.pdf")).toBeInTheDocument();

    fireEvent.change(within(dialog).getByLabelText(/Title/), { target: { value: "STP proposal v2" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));

    await waitFor(() => expect(updateTechnoCommercialDocument).toHaveBeenCalled());
    const [, id, formData] = vi.mocked(updateTechnoCommercialDocument).mock.calls[0]!;
    expect(id).toBe("d1");
    expect(formData.get("title")).toBe("STP proposal v2");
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
