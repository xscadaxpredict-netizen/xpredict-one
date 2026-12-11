/**
 * DMS -> Services -> SERVICE REPORTS (the owner, 2026-12-08; after Zoho FSM):
 * the signed record of one visit. Fifth under Services; the list (Drafts by
 * default); the panel (Details, Services & parts, Findings, Photos,
 * Signatures, History) whose photos and signatures are fetched through the
 * checked download, never an address of their own; the ⋮ -- Edit, the
 * technician signs FIRST, then the customer (here, or by a sign link), Reopen
 * with a reason; the edit page (findings, lines added and removed, photos);
 * and on the APPOINTMENT: "Write service report" for a visit in progress
 * instead of "Mark completed".
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import type * as reportsApi from "../../products/dms/services/service-reports/api/serviceReports";
import {
  createServiceReport,
  fetchServiceReportPdf,
  fetchServiceReports,
  makeSignLink,
  reopenServiceReport,
  signServiceReport,
  updateServiceReport,
  type ServiceReport,
} from "../../products/dms/services/service-reports/api/serviceReports";
import type * as appointmentsApi from "../../products/dms/services/appointments/api/appointments";
import type { Appointment } from "../../products/dms/services/appointments/api/appointments";
import { requestBlob } from "../../products/dms/shared/api/request";
import { saveBlob } from "../../products/dms/services/service-reports/reportPdf";
import { ApiError } from "@xpredict/api-client";
import type * as requestApi from "../../products/dms/shared/api/request";
import DmsRoutes from "../../products/dms/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

// A canvas cannot be drawn on in jsdom: the pad is a button that "signs".
vi.mock("../../products/dms/site-services/components/SignaturePad", () => ({
  SignaturePad: ({ label, onChange }: { label: string; onChange: (v: string) => void }) => (
    <button type="button" onClick={() => onChange("data:image/png;base64,c2ln")}>
      {`Draw ${label}`}
    </button>
  ),
}));

// The Owner picker's choices (2026-12-09); anything else is the real request().
const OWNER_CHOICES = [
  { id: "u7", name: "Ravi" },
  { id: "u8", name: "Meena" },
];

vi.mock("../../products/dms/shared/api/request", async (importOriginal) => {
  const real = await importOriginal<typeof requestApi>();
  return {
  ...real,
  request: vi.fn((url: string, init?: RequestInit) =>
    url.includes("/owner-choices/") ? Promise.resolve(OWNER_CHOICES) : real.request(url, init),
  ),
  requestBlob: vi.fn(() => Promise.resolve(new Blob(["png"], { type: "image/png" }))),
  };
});

const NO_ADDRESS = { street1: "", street2: "", city: "Peenya", state: "", zip_code: "", country: "" };
const FILES = "/api/v1/orgs/acme-motors/dms/site-services/appointment-reports/r1/files";

function report(overrides: Partial<ServiceReport>): ServiceReport {
  return {
    id: "r1",
    sr_no: "SR/DLA/26-27/0001",
    status: "DRAFT",
    appointment: {
      id: "s1",
      sa_no: "SA/DLA/26-27/0001",
      status: "IN_PROGRESS",
      scheduled_date: "2026-12-08",
      start_time: "09:00",
      end_time: "11:00",
      started_at: "2026-12-08T09:05:00Z",
      completed_at: null,
    },
    work_order: { id: "w1", wo_no: "WO/DLA/26-27/0001", summary: "Quarterly service", status: "IN_PROGRESS" },
    customer: { id: "c1", name: "Narang Plastics" },
    assets: [{ id: "a1", name: "Narang RO – Peenya", serial_number: "RO1K-0042", item_name: "RO Plant" }],
    address: NO_ADDRESS,
    technician: { id: "u7", name: "Ravi" },
    findings: "Membrane fouled",
    remarks: "",
    items: [
      {
        id: "i1",
        product_id: "p1",
        item_name: "Membrane cleaning",
        line_type: "SERVICE",
        quantity: 1,
        description: "",
      },
      {
        id: "i2",
        product_id: "p2",
        item_name: "Filter cartridge",
        line_type: "PART",
        quantity: 2,
        description: "",
      },
    ],
    photos: [{ id: "ph1", caption: "Before", url: `${FILES}/photo/ph1/`, created_at: "2026-12-08T09:30:00Z" }],
    technician_signature: null,
    customer_name: "",
    customer_signature: null,
    customer_signed_via: "",
    sign_link: null,
    you: { sign: true, send_sign_link: true },
    history: [{ at: "2026-12-08T09:10:00Z", by: "u7", by_name: "Ravi", to: "DRAFT" }],
    territory_id: "t1",
    created_by_name: "Ravi",
    created_at: "2026-12-08T09:10:00Z",
    updated_at: "2026-12-08T09:10:00Z",
    ...overrides,
  };
}

const TECH_SIGNED = {
  url: `${FILES}/technician-signature/`,
  signed_at: "2026-12-08T10:00:00Z",
  signed_by_name: "Ravi",
};

const REPORTS: ServiceReport[] = [
  report({}),
  report({
    id: "r2",
    sr_no: "SR/DLA/26-27/0002",
    status: "SIGNED",
    technician_signature: TECH_SIGNED,
    customer_name: "Priya",
    customer_signature: { url: `${FILES}/customer-signature/`, signed_at: "2026-12-08T10:05:00Z" },
    customer_signed_via: "DEVICE",
  }),
  report({ id: "r3", sr_no: "SR/DLA/26-27/0003", technician_signature: TECH_SIGNED }),
];

vi.mock(
  "../../products/dms/services/service-reports/api/serviceReports",
  async (importOriginal) => ({
    ...(await importOriginal<typeof reportsApi>()),
    fetchServiceReports: vi.fn(() => Promise.resolve(REPORTS)),
    fetchReportItemChoices: vi.fn(() =>
      Promise.resolve([
        { id: "p3", name: "Membrane", item_type: "GOODS", hsn: "", unit: "nos" },
      ]),
    ),
    createServiceReport: vi.fn(() => Promise.resolve(REPORTS[0])),
    updateServiceReport: vi.fn(() => Promise.resolve(REPORTS[0])),
    signServiceReport: vi.fn(() => Promise.resolve(REPORTS[0])),
    makeSignLink: vi.fn(() =>
      Promise.resolve({
        ...REPORTS[2]!,
        sign_link: {
          url: "https://app.example.com/sign/acme-motors/tok-1",
          expires_at: "2026-12-15T10:00:00Z",
        },
      }),
    ),
    reopenServiceReport: vi.fn(() => Promise.resolve(REPORTS[1])),
    fetchServiceReportPdf: vi.fn(() => Promise.resolve(new Blob(["%PDF-1.4"], { type: "application/pdf" }))),
  }),
);

// pdf.js needs a real canvas: the pages are stood in for, and saving is watched.
vi.mock("../../products/dms/services/service-reports/reportPdf", () => ({
  renderPdfPages: vi.fn(() => Promise.resolve(["data:image/png;base64,cDE=", "data:image/png;base64,cDI="])),
  saveBlob: vi.fn(),
}));

function appointment(overrides: Partial<Appointment>): Appointment {
  return {
    id: "s1",
    sa_no: "SA/DLA/26-27/0001",
    work_order: { id: "w1", wo_no: "WO/DLA/26-27/0001", summary: "Quarterly service", status: "IN_PROGRESS" },
    customer: { id: "c1", name: "Narang Plastics" },
    assets: [],
    address: NO_ADDRESS,
    scheduled_date: "2026-12-08",
    start_time: "09:00",
    end_time: "11:00",
    technician: { id: "u7", name: "Ravi" },
    notes: "",
    services: [],
    status: "IN_PROGRESS",
    is_overdue: false,
    started_at: "2026-12-08T09:05:00Z",
    completed_at: null,
    cancelled_at: null,
    cancel_reason: "",
    history: [],
    report: null,
    territory_id: "t1",
    created_by_name: "Meena",
    created_at: "2026-12-07T10:00:00Z",
    updated_at: "2026-12-08T09:05:00Z",
    ...overrides,
  };
}

vi.mock(
  "../../products/dms/services/appointments/api/appointments",
  async (importOriginal) => ({
    ...(await importOriginal<typeof appointmentsApi>()),
    fetchAppointments: vi.fn(() =>
      Promise.resolve([
        appointment({}),
        appointment({
          id: "s2",
          sa_no: "SA/DLA/26-27/0002",
          status: "COMPLETED",
          report: { id: "r2", sr_no: "SR/DLA/26-27/0002", status: "SIGNED" },
        }),
      ]),
    ),
  }),
);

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
const BASE = "/acme-motors/dms/services/service-reports";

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
  URL.createObjectURL = vi.fn(() => "blob:report-file");
  URL.revokeObjectURL = vi.fn();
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

describe("Service Reports in the sidebar", () => {
  it("comes right after Service Appointments", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");
    const visits = screen.getByRole("link", { name: "Service Appointments" });
    const reports = screen.getByRole("link", { name: "Service Reports" });
    expect(visits.compareDocumentPosition(reports) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
});

describe("the Service Reports list", () => {
  it("shows the drafts by default and the signed on their filter", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");
    expect(rows()).toEqual([
      expect.stringContaining("SR/DLA/26-27/0001"),
      expect.stringContaining("SR/DLA/26-27/0003"),
    ]);
    expect(screen.getByText("Waiting for the technician")).toBeInTheDocument();
    expect(screen.getByText("Waiting for the customer")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "SIGNED" } });
    expect(rows()).toEqual([expect.stringContaining("SR/DLA/26-27/0002")]);
  });

  it("the technician signs first: the customer's actions wait for it", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");
    const unsigned = await openMenu("SR/DLA/26-27/0001");
    for (const name of ["Customer signs here", "Send sign link", "Reopen"]) {
      expect(within(unsigned).getByRole("menuitem", { name })).toHaveAttribute("aria-disabled", "true");
    }
    expect(within(unsigned).getByRole("menuitem", { name: "Sign as technician" })).not.toHaveAttribute(
      "aria-disabled",
    );
  });
});

describe("who signs (the owner, 2026-12-09)", () => {
  it("somebody who is not the visit's technician cannot sign, and is told who does", async () => {
    vi.mocked(fetchServiceReports).mockResolvedValueOnce([
      { ...REPORTS[2]!, you: { sign: false, send_sign_link: true } },
    ]);
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");
    const menu = await openMenu("SR/DLA/26-27/0003");
    for (const name of ["Sign again as technician", "Customer signs here"]) {
      expect(within(menu).getByRole("menuitem", { name })).toHaveAttribute("aria-disabled", "true");
    }
    // Somebody above the technician still sends the link.
    expect(within(menu).getByRole("menuitem", { name: "Send sign link" })).not.toHaveAttribute(
      "aria-disabled",
    );
    expect(
      within(menu).getByText(
        "Only Ravi, the technician on SA/DLA/26-27/0001, signs. You may send the sign link.",
      ),
    ).toBeInTheDocument();
  });

  it("nor send the link when they are not above the technician", async () => {
    vi.mocked(fetchServiceReports).mockResolvedValueOnce([
      { ...REPORTS[2]!, you: { sign: false, send_sign_link: false } },
    ]);
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");
    const menu = await openMenu("SR/DLA/26-27/0003");
    expect(within(menu).getByRole("menuitem", { name: "Send sign link" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
  });
});

describe("the report beside the list", () => {
  it("fetches its photos and signatures through the checked download", async () => {
    renderRoute({ path: `${BASE}/r2`, children: screens });
    const panel = await screen.findByRole("complementary", { name: "SR/DLA/26-27/0002" });
    fireEvent.click(within(panel).getByRole("tab", { name: "Photos (1)" }));
    expect(await within(panel).findByRole("img", { name: "Before" })).toHaveAttribute(
      "src",
      "blob:report-file",
    );
    expect(requestBlob).toHaveBeenCalledWith(`${FILES}/photo/ph1/`);
  });
});

describe("signing", () => {
  it("the technician signs on the device", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");
    fireEvent.click(within(await openMenu("SR/DLA/26-27/0001")).getByRole("menuitem", { name: "Sign as technician" }));
    const dialog = await screen.findByRole("dialog", { name: "Technician signs SR/DLA/26-27/0001" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Sign" }));
    expect(await within(dialog).findByText("Sign in the box first.")).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("button", { name: /Draw/ }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Sign" }));
    await waitFor(() => expect(signServiceReport).toHaveBeenCalled());
    expect(vi.mocked(signServiceReport).mock.calls[0]!.slice(1)).toEqual([
      "r1",
      { signer: "technician", signature: "data:image/png;base64,c2ln" },
    ]);
  });

  it("the customer gives their name and signs", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");
    fireEvent.click(within(await openMenu("SR/DLA/26-27/0003")).getByRole("menuitem", { name: "Customer signs here" }));
    const dialog = await screen.findByRole("dialog", { name: "Customer signs SR/DLA/26-27/0003" });
    fireEvent.click(within(dialog).getByRole("button", { name: /Draw/ }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Sign" }));
    expect(
      await within(dialog).findByText("Give the name of the person signing for the customer."),
    ).toBeInTheDocument();
    fireEvent.change(within(dialog).getByLabelText(/Name of the person signing/), {
      target: { value: "Priya" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Sign" }));
    await waitFor(() => expect(signServiceReport).toHaveBeenCalled());
    expect(vi.mocked(signServiceReport).mock.calls[0]![2]).toEqual({
      signer: "customer",
      signature: "data:image/png;base64,c2ln",
      customer_name: "Priya",
    });
  });

  it("a sign link is made on request and copied only when Copy is pressed", async () => {
    const writeText = vi.fn(() => Promise.resolve());
    Object.assign(navigator, { clipboard: { writeText } });
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");
    fireEvent.click(within(await openMenu("SR/DLA/26-27/0003")).getByRole("menuitem", { name: "Send sign link" }));
    const dialog = await screen.findByRole("dialog", { name: "Sign link for SR/DLA/26-27/0003" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Make a link" }));
    await waitFor(() => expect(makeSignLink).toHaveBeenCalled());
    expect(await within(dialog).findByDisplayValue("https://app.example.com/sign/acme-motors/tok-1")).toBeInTheDocument();
    expect(writeText).not.toHaveBeenCalled();
    fireEvent.click(within(dialog).getByRole("button", { name: "Copy link" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith("https://app.example.com/sign/acme-motors/tok-1"));
  });

  it("reopening a signed report needs a reason", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");
    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "SIGNED" } });
    fireEvent.click(within(await openMenu("SR/DLA/26-27/0002")).getByRole("menuitem", { name: "Reopen" }));
    const dialog = await screen.findByRole("dialog", { name: "Reopen SR/DLA/26-27/0002" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Reopen" }));
    expect(await within(dialog).findByText("Say why the service report is reopened.")).toBeInTheDocument();
    fireEvent.change(within(dialog).getByLabelText(/Reason/), { target: { value: "Wrong part" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Reopen" }));
    await waitFor(() => expect(reopenServiceReport).toHaveBeenCalled());
    expect(vi.mocked(reopenServiceReport).mock.calls[0]!.slice(1)).toEqual(["r2", "Wrong part"]);
  });
});

describe("editing a draft", () => {
  it("findings, a line removed and its lines sent; the work order is not touched", async () => {
    const { router } = renderRoute({ path: `${BASE}/r1/edit`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "Edit SR/DLA/26-27/0001" });
    expect(screen.getByLabelText("Findings")).toHaveValue("Membrane fouled");
    fireEvent.change(screen.getByLabelText("Findings"), { target: { value: "Fouled, cleaned" } });
    fireEvent.click(screen.getByRole("button", { name: "Remove line 2" }));
    fireEvent.change(screen.getByLabelText("Quantity of line 1"), { target: { value: "2" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Service Report" }));
    await waitFor(() => expect(updateServiceReport).toHaveBeenCalled());
    expect(vi.mocked(updateServiceReport).mock.calls[0]!.slice(1)).toEqual([
      "r1",
      {
        findings: "Fouled, cleaned",
        remarks: "",
        items: [{ id: "i1", product_id: "p1", quantity: 2, description: "" }],
      },
    ]);
    await waitFor(() => expect(router.state.location.pathname).toBe(`${BASE}/r1`));
  });

  it("a new line needs an item", async () => {
    renderRoute({ path: `${BASE}/r1/edit`, children: screens });
    await screen.findByRole("heading", { level: 1, name: "Edit SR/DLA/26-27/0001" });
    fireEvent.click(screen.getByRole("button", { name: "+ Add Item" }));
    fireEvent.click(screen.getByRole("button", { name: "Save Service Report" }));
    expect(await screen.findByText("Every line needs an item.")).toBeInTheDocument();
    expect(updateServiceReport).not.toHaveBeenCalled();
  });
});

describe("on the appointment", () => {
  it("a visit in progress is completed by writing and signing its report", async () => {
    const { router } = renderRoute({
      path: "/acme-motors/dms/services/appointments",
      children: screens,
    });
    await screen.findByRole("table");
    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "all" } });
    const menu = await openMenu("SA/DLA/26-27/0001");
    expect(within(menu).queryByRole("menuitem", { name: "Mark completed" })).not.toBeInTheDocument();
    fireEvent.click(within(menu).getByRole("menuitem", { name: "Write service report" }));
    await waitFor(() => expect(createServiceReport).toHaveBeenCalled());
    expect(vi.mocked(createServiceReport).mock.calls[0]![1]).toBe("s1");
    await waitFor(() => expect(router.state.location.pathname).toBe(`${BASE}/r1/edit`));
  });

  it("a completed one opens its signed report, and is not reopened by hand", async () => {
    renderRoute({ path: "/acme-motors/dms/services/appointments", children: screens });
    await screen.findByRole("table");
    fireEvent.change(screen.getByLabelText("Show"), { target: { value: "all" } });
    const menu = await openMenu("SA/DLA/26-27/0002");
    expect(within(menu).getByRole("menuitem", { name: "Open signed service report" })).toBeInTheDocument();
    expect(within(menu).queryByRole("menuitem", { name: "Reopen" })).not.toBeInTheDocument();
  });
});


describe("the report as a PDF (the owner, 2026-12-09)", () => {
  it("Download PDF saves the server's PDF under the report's number, with no preview", async () => {
    renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");
    const menu = await openMenu("SR/DLA/26-27/0001");
    fireEvent.click(within(menu).getByRole("menuitem", { name: "Download PDF" }));
    await waitFor(() => expect(saveBlob).toHaveBeenCalledTimes(1));
    expect(fetchServiceReportPdf).toHaveBeenCalledWith("acme-motors", "r1");
    expect(vi.mocked(saveBlob).mock.calls[0]![1]).toBe("SR-DLA-26-27-0001.pdf");
  });

  it("View PDF shows its pages, and the page's Download saves the same PDF", async () => {
    const { router } = renderRoute({ path: BASE, children: screens });
    await screen.findByRole("table");
    const menu = await openMenu("SR/DLA/26-27/0001");
    fireEvent.click(within(menu).getByRole("menuitem", { name: "View PDF" }));
    await waitFor(() => expect(router.state.location.pathname).toBe(`${BASE}/r1/pdf`));
    expect(await screen.findByRole("img", { name: "Page 1 of 2" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Page 2 of 2" })).toBeInTheDocument();
    expect(saveBlob).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Download" }));
    expect(saveBlob).toHaveBeenCalledTimes(1);
    expect(vi.mocked(saveBlob).mock.calls[0]![1]).toBe("SR-DLA-26-27-0001.pdf");
    expect(fetchServiceReportPdf).toHaveBeenCalledTimes(1);
  });

  it("a report you cannot see is not found, with nothing to download", async () => {
    vi.mocked(fetchServiceReportPdf).mockRejectedValueOnce(
      new ApiError({ type: "about:blank", title: "Not found", status: 404, detail: "", code: "not_found", trace_id: "" }),
    );
    renderRoute({ path: `${BASE}/r9/pdf`, children: screens });
    expect(await screen.findByRole("alert")).toHaveTextContent("does not exist, or you cannot see it");
    expect(screen.getByRole("button", { name: "Download" })).toBeDisabled();
  });
});

describe("the report's owner (the owner, 2026-12-09)", () => {
  it("shows on Details and is changed by editing the report", async () => {
    const owned = { ...REPORTS[0]!, owner: { id: "u7", name: "Ravi" } };
    vi.mocked(fetchServiceReports).mockResolvedValue([owned]);
    const panel = renderRoute({ path: `${BASE}/r1`, children: screens });
    const details = await screen.findByRole("complementary", { name: "SR/DLA/26-27/0001" });
    const fact = within(details).getByText("Owner").closest("div")!;
    expect(within(fact).getByText("Ravi")).toBeInTheDocument();
    panel.unmount();

    renderRoute({ path: `${BASE}/r1/edit`, children: screens });
    const picker = await screen.findByLabelText("Owner");
    await waitFor(() => expect(picker).toHaveValue("u7"));
    fireEvent.change(picker, { target: { value: "u8" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Service Report" }));
    await waitFor(() => expect(updateServiceReport).toHaveBeenCalled());
    expect(vi.mocked(updateServiceReport).mock.calls[0]![2]).toMatchObject({ owner_user_id: "u8" });
    vi.mocked(fetchServiceReports).mockResolvedValue(REPORTS);
  });
});
