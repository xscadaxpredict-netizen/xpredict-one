/**
 * Sales -> Contacts (the owner, 2026-11-30: "separate sub-modules, like Zoho"):
 * people as their own records, listed with the company they are attached to;
 * New Contact picks a company or none; Edit re-attaches; Delete asks first.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as contactsApi from "../../products/dms/sales/api/contacts";
import type * as enquiriesApi from "../../products/dms/sales/api/enquiries";
import {
  createContact,
  deleteContact,
  updateContact,
  type ContactRecord,
} from "../../products/dms/sales/api/contacts";
import DmsRoutes from "../../products/dms/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

const RAVI: ContactRecord = {
  id: "ct1",
  name: "Ravi",
  email: "ravi@acme.example",
  phone: "9000000001",
  company: { id: "c1", name: "Acme Foods" },
  enquiry_count: 2,
  created_at: "2026-11-30T10:00:00Z",
  updated_at: "2026-11-30T10:00:00Z",
};
const ASHA: ContactRecord = { ...RAVI, id: "ct2", name: "Asha", email: "", phone: "", company: null };

vi.mock("../../products/dms/sales/api/contacts", async (importOriginal) => ({
  ...(await importOriginal<typeof contactsApi>()),
  fetchContacts: vi.fn(() => Promise.resolve([RAVI, ASHA])),
  createContact: vi.fn(() => Promise.resolve({ ...ASHA, id: "ct9", name: "Meena" })),
  updateContact: vi.fn(() => Promise.resolve(ASHA)),
  deleteContact: vi.fn(() => Promise.resolve(undefined)),
}));

vi.mock("../../products/dms/sales/api/enquiries", async (importOriginal) => ({
  ...(await importOriginal<typeof enquiriesApi>()),
  fetchCustomers: vi.fn(() =>
    Promise.resolve([
      { id: "c1", name: "Acme Foods", email: "", contacts: [], created_at: "" },
      { id: "c2", name: "Blue Hotels", email: "", contacts: [], created_at: "" },
    ]),
  ),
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
const BASE = "/acme-motors/dms/sales/contacts";

beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
    this.removeAttribute("open");
    this.dispatchEvent(new Event("close"));
  };
  vi.clearAllMocks();
  vi.mocked(fetchMe).mockResolvedValue(me({ memberships: [ownerMembership()] }));
  window.localStorage.clear();
  useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
});

describe("Sales -> Contacts", () => {
  it("is its own sub-module beside Companies", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    const sidebar = screen.getByRole("navigation", { name: "DMS navigation" });
    expect(within(sidebar).getByRole("link", { name: "Companies" })).toBeInTheDocument();
    expect(within(sidebar).getByRole("link", { name: "Contacts" })).toBeInTheDocument();
  });

  it("lists each contact with the company it is attached to, or none", async () => {
    renderRoute({ path: BASE, children: screens });

    const table = await screen.findByRole("table");
    const ravi = within(table).getByRole("rowheader", { name: "Ravi" }).closest("tr")!;
    expect(within(ravi).getByText("Acme Foods")).toBeInTheDocument();
    const asha = within(table).getByRole("rowheader", { name: "Asha" }).closest("tr")!;
    expect(within(asha).getAllByText("—").length).toBeGreaterThan(0);
  });

  it("adds a contact attached to a company", async () => {
    const { router } = renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.click(screen.getByRole("button", { name: "New Contact" }));
    const dialog = await screen.findByRole("dialog", { name: "New Contact" });
    fireEvent.change(within(dialog).getByLabelText(/^Name/), { target: { value: "Meena" } });
    const company = within(dialog).getByLabelText("Company");
    await within(company).findByRole("option", { name: "Blue Hotels" });
    fireEvent.change(company, { target: { value: "c2" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Add Contact" }));

    await waitFor(() => expect(createContact).toHaveBeenCalled());
    expect(vi.mocked(createContact).mock.calls[0]![1]).toEqual({
      name: "Meena",
      email: "",
      phone: "",
      company_id: "c2",
    });
    await waitFor(() => expect(router.state.location.pathname).toBe(`${BASE}/ct9`));
  });

  it("attaches a contact on its own to a company with Edit", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.keyDown(screen.getByRole("button", { name: "More actions for Asha" }), { key: "Enter" });
    fireEvent.click(within(await screen.findByRole("menu")).getByRole("menuitem", { name: "Edit" }));
    const dialog = await screen.findByRole("dialog", { name: "Edit Contact" });
    const company = within(dialog).getByLabelText("Company");
    expect(company).toHaveValue("");
    await within(company).findByRole("option", { name: "Acme Foods" });
    fireEvent.change(company, { target: { value: "c1" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));

    await waitFor(() => expect(updateContact).toHaveBeenCalled());
    const [, id, body] = vi.mocked(updateContact).mock.calls[0]!;
    expect(id).toBe("ct2");
    expect(body).toMatchObject({ company_id: "c1" });
  });

  it("asks before deleting a contact", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.keyDown(screen.getByRole("button", { name: "More actions for Ravi" }), { key: "Enter" });
    fireEvent.click(within(await screen.findByRole("menu")).getByRole("menuitem", { name: "Delete" }));
    expect(deleteContact).not.toHaveBeenCalled();
    fireEvent.click(await screen.findByRole("button", { name: "Delete" }));

    await waitFor(() => expect(deleteContact).toHaveBeenCalledWith("acme-motors", "ct1"));
  });

  it("opens a contact beside the list, with a link to its company", async () => {
    renderRoute({ path: `${BASE}/ct1`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "Ravi" });
    expect(within(panel).getByRole("link", { name: "Acme Foods" })).toHaveAttribute(
      "href",
      "/acme-motors/dms/sales/companies/c1",
    );
  });
});
