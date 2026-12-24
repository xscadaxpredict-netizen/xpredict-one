/**
 * DMS -> Services -> Requests (the owner, 2026-12-01): a customer's ask for
 * service, raised by staff. First under Services, the list format (Open by
 * default), the panel with Details and History, the status moves on the ⋮
 * (Cancel asks for a reason), and New / Edit Request on their own page --
 * where picking the customer's machine fills the customer, contact and address.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as requestsApi from "../../products/sms/services/requests/api/requests";
import {
  createRequest,
  deleteRequest,
  fetchRequestAssetChoices,
  setRequestStatus,
  updateRequest,
  type RequestAssetChoice,
  type ServiceRequest,
} from "../../products/sms/services/requests/api/requests";
import SmsRoutes from "../../products/sms/routes";
import { useUiStore } from "../../stores/uiStore";
import { createCustomer } from "../../products/dms/sales/api/customers";
import type * as customersApi from "../../products/dms/sales/api/customers";
import { renderRoute } from "./harness";
import { me, smsAccessWith, smsOwnerMembership as ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

const NO_ADDRESS = { street1: "", street2: "", city: "", state: "", zip_code: "", country: "" };

function req(overrides: Partial<ServiceRequest>): ServiceRequest {
  return {
    id: "r1",
    request_no: "REQ/HO/26-27/0001",
    summary: "RO not producing water",
    description: "Since Monday",
    request_type: "BREAKDOWN",
    priority: "HIGH",
    raised_via: "PHONE",
    customer: { id: "c1", name: "Narang Plastics" },
    contact: { id: "p1", name: "Priya" },
    party_name: "Narang Plastics",
    assets: [{ id: "a1", name: "Narang RO – Peenya", serial_number: "RO1K-0042", item_name: "RO Plant" }],
    address: { ...NO_ADDRESS, street1: "Unit 2", city: "Peenya" },
    due_date: "2026-11-20",
    preferred_date: null,
    preferred_time: "MORNING",
    status: "NEW",
    is_overdue: true,
    completed_at: null,
    cancelled_at: null,
    cancel_reason: "",
    history: [{ at: "2026-11-18T10:00:00Z", by: "u1", by_name: "Meena", to: "NEW" }],
    work_order: null,
    territory_id: "t1",
    created_by_name: "Meena",
    created_at: "2026-11-18T10:00:00Z",
    updated_at: "2026-11-18T10:00:00Z",
    ...overrides,
  };
}

const REQUESTS: ServiceRequest[] = [
  req({}),
  req({
    id: "r2",
    request_no: "REQ/HO/26-27/0002",
    summary: "Install new plant",
    request_type: "INSTALLATION",
    priority: "LOW",
    customer: { id: "c2", name: "Walk-in Ravi" },
    contact: { id: "p2", name: "Ravi" },
    party_name: "Walk-in Ravi",
    assets: [],
    due_date: null,
    status: "IN_PROGRESS",
    is_overdue: false,
  }),
  req({
    id: "r3",
    request_no: "REQ/HO/26-27/0003",
    summary: "Old leak",
    status: "COMPLETED",
    is_overdue: false,
  }),
];

const ASSET_CHOICES: RequestAssetChoice[] = [
  {
    id: "a1",
    name: "Narang RO – Peenya",
    serial_number: "RO1K-0042",
    item_name: "RO Plant",
    customer: { id: "c1", name: "Narang Plastics" },
    contact: { id: "p1", name: "Priya" },
    address: { ...NO_ADDRESS, street1: "Unit 2", city: "Peenya" },
  },
  {
    id: "a2",
    name: "Ravi's RO",
    serial_number: "",
    item_name: "RO Plant",
    customer: { id: "c2", name: "Walk-in Ravi" },
    contact: { id: "p2", name: "Ravi" },
    address: { ...NO_ADDRESS, city: "Hosur" },
  },
];

vi.mock("../../products/sms/services/requests/api/requests", async (importOriginal) => ({
  ...(await importOriginal<typeof requestsApi>()),
  fetchRequests: vi.fn(() => Promise.resolve(REQUESTS)),
  fetchRequestAssetChoices: vi.fn(() => Promise.resolve(ASSET_CHOICES)),
  fetchRequestCustomerChoices: vi.fn(() =>
    Promise.resolve([{ id: "c1", name: "Narang Plastics", shipping_address: NO_ADDRESS }]),
  ),
  fetchRequestContactChoices: vi.fn(() =>
    Promise.resolve([
      { id: "p1", name: "Priya", customer: { id: "c1", name: "Narang Plastics" } },
      { id: "p2", name: "Walk-in Ravi", customer: { id: "c2", name: "Walk-in Ravi" } },
    ]),
  ),
  createRequest: vi.fn(() => Promise.resolve({ ...REQUESTS[0]!, id: "r9" })),
  updateRequest: vi.fn(() => Promise.resolve(REQUESTS[0])),
  deleteRequest: vi.fn(() => Promise.resolve(undefined)),
  setRequestStatus: vi.fn(() => Promise.resolve(REQUESTS[0])),
}));

vi.mock("../../products/dms/sales/api/customers", async (importOriginal) => ({
  ...(await importOriginal<typeof customersApi>()),
  createCustomer: vi.fn(),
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

const screens = [{ path: "sms/*", element: <SmsRoutes /> }];
const BASE = "/acme-motors/sms/services/requests";
const ALL = [
  "sms.request.view",
  "sms.request.create",
  "sms.request.update",
  "sms.request.delete",
  "sms.request.cancel",
];

function signedInWith(permissions: string[]) {
  const owner = ownerMembership();
  vi.mocked(fetchMe).mockResolvedValue(
    me({
      memberships: [
        {
          ...owner,
          apps: owner.apps.map((app) => (app.key === "sms" ? smsAccessWith(...permissions) : app)),
        },
      ],
    }),
  );
}

beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
    this.removeAttribute("open");
    this.dispatchEvent(new Event("close"));
  };
  vi.clearAllMocks();
  signedInWith(ALL);
  window.localStorage.clear();
  useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
});

function rows() {
  return within(screen.getByRole("table"))
    .getAllByRole("rowheader")
    .map((row) => row.textContent);
}

async function openMenu(label: string) {
  fireEvent.keyDown(screen.getByRole("button", { name: `More actions for ${label}` }), {
    key: "Enter",
  });
  return screen.findByRole("menu");
}

describe("Requests in the sidebar", () => {
  it("comes after Assets under Services (Assets, Requests, Work Orders; 2026-12-03)", async () => {
    signedInWith([...ALL, "sms.asset.view"]);
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    const requests = screen.getByRole("link", { name: "Requests" });
    const assets = screen.getByRole("link", { name: "Assets" });
    expect(assets.compareDocumentPosition(requests) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
});

describe("the Requests list", () => {
  it("shows open requests by default, with customer, asset, priority, due and status", async () => {
    renderRoute({ path: BASE, children: screens });

    const table = await screen.findByRole("table");
    expect(rows()).toEqual([
      expect.stringContaining("REQ/HO/26-27/0001"),
      expect.stringContaining("REQ/HO/26-27/0002"),
    ]);
    const first = within(table).getByRole("rowheader", { name: /0001/ }).closest("tr")!;
    expect(within(first).getByText("Narang RO – Peenya")).toBeInTheDocument();
    expect(within(first).getByText("Overdue")).toBeInTheDocument();
    expect(within(first).getByText("High")).toBeInTheDocument();
    const second = within(table).getByRole("rowheader", { name: /0002/ }).closest("tr")!;
    expect(within(second).getByText("Walk-in Ravi")).toBeInTheDocument();
    expect(within(second).getByText("In Progress")).toBeInTheDocument();
  });

  it("filters by status and overdue, and is searched from the topbar", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "COMPLETED" } });
    expect(rows()).toEqual([expect.stringContaining("0003")]);
    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "overdue" } });
    expect(rows()).toEqual([expect.stringContaining("0001")]);

    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "all" } });
    fireEvent.change(screen.getByPlaceholderText("Search requests"), {
      target: { value: "ro1k" },
    });
    expect(rows()).toEqual([expect.stringContaining("0001"), expect.stringContaining("0003")]);
  });

  it("opens a request beside the list with its history", async () => {
    renderRoute({ path: `${BASE}/r1`, children: screens });

    const panel = await screen.findByRole("complementary", { name: "REQ/HO/26-27/0001" });
    expect(within(panel).getByText("Since Monday")).toBeInTheDocument();
    fireEvent.click(within(panel).getByRole("tab", { name: "History (1)" }));
    expect(within(panel).getByText("Raised as New")).toBeInTheDocument();
  });
});

describe("moving a request along", () => {
  it("is never started by hand; a New one is completed straight from the ⋮", async () => {
    // The owner, 2026-12-04: converting it to a work order starts it.
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    const menu = await openMenu("REQ/HO/26-27/0001");
    expect(within(menu).queryByRole("menuitem", { name: "Start work" })).not.toBeInTheDocument();
    fireEvent.click(within(menu).getByRole("menuitem", { name: "Mark completed" }));

    await waitFor(() => expect(setRequestStatus).toHaveBeenCalled());
    expect(vi.mocked(setRequestStatus).mock.calls[0]!.slice(1, 3)).toEqual(["r1", "COMPLETED"]);
  });

  it("asks for a reason before cancelling", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    const menu = await openMenu("REQ/HO/26-27/0002");
    fireEvent.click(within(menu).getByRole("menuitem", { name: "Cancel request" }));
    const dialog = await screen.findByRole("dialog", { name: "Cancel REQ/HO/26-27/0002" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel request" }));
    expect(await within(dialog).findByText("Say why the request is cancelled.")).toBeInTheDocument();
    expect(setRequestStatus).not.toHaveBeenCalled();

    fireEvent.change(within(dialog).getByLabelText(/Reason/), {
      target: { value: "Customer fixed it" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel request" }));

    await waitFor(() => expect(setRequestStatus).toHaveBeenCalled());
    expect(vi.mocked(setRequestStatus).mock.calls[0]!.slice(1)).toEqual([
      "r2",
      "CANCELLED",
      "Customer fixed it",
    ]);
  });

  it("greys Cancel without sms.request.cancel, and Delete once work has started", async () => {
    signedInWith(["sms.request.view", "sms.request.update"]);
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    const menu = await openMenu("REQ/HO/26-27/0002");
    expect(within(menu).getByRole("menuitem", { name: "Cancel request" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    expect(within(menu).getByRole("menuitem", { name: "Delete" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
  });

  it("deletes a new request after asking", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");

    const menu = await openMenu("REQ/HO/26-27/0001");
    fireEvent.click(within(menu).getByRole("menuitem", { name: "Delete" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Delete" }));

    await waitFor(() => expect(deleteRequest).toHaveBeenCalled());
    expect(vi.mocked(deleteRequest).mock.calls[0]![1]).toBe("r1");
  });
});

describe("New Request, on its own page", () => {
  it("picks the customer first, then one of their machines, which sets the address", async () => {
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Request" });

    fireEvent.change(screen.getByLabelText(/Summary/), {
      target: { value: "RO not producing water" },
    });
    // CUSTOMER FIRST (2026-12-03): no machines until the customer is picked.
    expect(document.getElementById("request-asset")).toBeDisabled();
    fireEvent.focus(document.getElementById("request-customer")!);
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Narang Plastics/ }));
    await waitFor(() => expect(document.getElementById("request-asset")).toBeEnabled());

    fireEvent.focus(document.getElementById("request-asset")!);
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Narang RO/ }));
    expect(screen.getByLabelText("City")).toHaveValue("Peenya");
    expect(screen.getByRole("list", { name: "Assets on this request" })).toHaveTextContent(
      "RO1K-0042",
    );

    fireEvent.change(screen.getByLabelText("Raised via"), { target: { value: "WHATSAPP" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Request" }));

    await waitFor(() => expect(createRequest).toHaveBeenCalled());
    expect(vi.mocked(createRequest).mock.calls[0]![1]).toMatchObject({
      summary: "RO not producing water",
      customer_id: "c1",
      asset_ids: ["a1"],
      raised_via: "WHATSAPP",
      city: "Peenya",
    });
  });

  it("offers only the picked customer's machines, asking the server for them", async () => {
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Request" });

    fireEvent.focus(document.getElementById("request-customer")!);
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Narang Plastics/ }));
    await waitFor(() => expect(document.getElementById("request-asset")).toBeEnabled());
    fireEvent.focus(document.getElementById("request-asset")!);

    expect(await screen.findByRole("option", { name: /Narang RO/ })).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: /Ravi's RO/ })).not.toBeInTheDocument();
    expect(fetchRequestAssetChoices).toHaveBeenLastCalledWith("acme-motors", "", "c1");
  });

  it("keeps the preferred date on or before the due date, and neither in the past", async () => {
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Request" });

    fireEvent.change(screen.getByLabelText("Due date"), { target: { value: "2099-01-10" } });
    const preferred = screen.getByLabelText("Preferred date");
    // The date box offers nothing after the due date or before today.
    expect(preferred).toHaveAttribute("max", "2099-01-10");
    expect(preferred).toHaveAttribute("min");
    fireEvent.change(preferred, { target: { value: "2099-01-12" } });
    fireEvent.change(screen.getByLabelText(/Summary/), { target: { value: "Leak" } });
    fireEvent.focus(document.getElementById("request-customer")!);
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Narang Plastics/ }));
    fireEvent.click(screen.getByRole("button", { name: "Save Request" }));

    expect(
      await screen.findByText("The preferred date cannot be after the due date."),
    ).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Due date"), { target: { value: "2020-01-01" } });
    fireEvent.change(preferred, { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Request" }));
    expect(
      await screen.findByText("A due or preferred date cannot be in the past."),
    ).toBeInTheDocument();
    expect(createRequest).not.toHaveBeenCalled();
  });

  it("asks for a summary and a customer before sending", async () => {
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Request" });

    fireEvent.click(screen.getByRole("button", { name: "Save Request" }));

    expect(await screen.findByText("A request needs a summary.")).toBeInTheDocument();
    expect(screen.getByText("Choose the customer first, then their machines.")).toBeInTheDocument();
    expect(createRequest).not.toHaveBeenCalled();
  });
});

describe("Edit Request", () => {
  it("opens filled in and sends the change", async () => {
    renderRoute({ path: `${BASE}/r1/edit`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "Edit REQ/HO/26-27/0001" });

    expect(screen.getByLabelText(/Summary/)).toHaveValue("RO not producing water");
    fireEvent.change(screen.getByLabelText("Priority"), { target: { value: "CRITICAL" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Request" }));

    await waitFor(() => expect(updateRequest).toHaveBeenCalled());
    const [, requestId, input] = vi.mocked(updateRequest).mock.calls[0]!;
    expect(requestId).toBe("r1");
    expect(input).toMatchObject({ priority: "CRITICAL", asset_ids: ["a1"], customer_id: "c1" });
  });

  it("a finished request is read only until it is reopened", async () => {
    renderRoute({ path: `${BASE}/r3/edit`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "Edit REQ/HO/26-27/0003" });

    expect(
      screen.getByText("This request is finished. Reopen or restore it to change it."),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save Request" })).toBeDisabled();
  });
});

describe("+ Add new customer (the owner, 2026-12-03)", () => {
  const SRI = {
    id: "c9",
    name: "Sri Water",
    shipping_address: { ...NO_ADDRESS, city: "Hebbal" },
    contacts: [],
  };

  it("adds a customer in the New Customer dialog and picks them", async () => {
    signedInWith([...ALL, "sms.customer.create"]);
    vi.mocked(createCustomer).mockResolvedValue(SRI as never);
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Request" });

    const box = document.getElementById("request-customer")!;
    fireEvent.focus(box);
    fireEvent.change(box, { target: { value: "Sri Water" } });
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Add new customer “Sri Water”/ }));

    // The same New Customer form as Sales -> Customers, never inside this page's form.
    const dialog = await screen.findByRole("dialog", { name: "New Customer" });
    expect(dialog.parentElement?.closest("form")).toBeNull();
    expect(within(dialog).getByLabelText(/^Display Name/)).toHaveValue("Sri Water");
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));

    await waitFor(() => expect(createCustomer).toHaveBeenCalled());
    // Still on this page, with the new customer picked and their address filled.
    await waitFor(() => expect(box).toHaveValue("Sri Water"));
    expect(screen.getByRole("heading", { level: 1, name: "New Request" })).toBeInTheDocument();
    expect(screen.getByLabelText("City")).toHaveValue("Hebbal");
  });

  it("is not offered to somebody who may not add customers", async () => {
    signedInWith(ALL);
    renderRoute({ path: `${BASE}/new`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "New Request" });

    const box = document.getElementById("request-customer")!;
    fireEvent.focus(box);
    fireEvent.change(box, { target: { value: "Sri Water" } });
    expect(screen.queryByRole("option", { name: /Add new customer/ })).not.toBeInTheDocument();
  });
});
