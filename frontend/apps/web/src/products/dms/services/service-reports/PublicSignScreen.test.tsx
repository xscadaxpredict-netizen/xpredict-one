/**
 * THE CUSTOMER'S SIGN PAGE (step 4, 2026-12-09): `/sign/<slug>/<token>`, signed
 * in as nobody. It shows the report, takes a name and a signature, and thanks
 * them; a dead link gets one sentence that never says why.
 */

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@xpredict/api-client";

import PublicSignScreen from "./PublicSignScreen";
import { fetchPublicReport, signPublicReport, type PublicReport } from "./api/publicSign";

vi.mock("./api/publicSign", () => ({
  fetchPublicReport: vi.fn(),
  signPublicReport: vi.fn(),
}));

// A canvas cannot be drawn on in jsdom: the pad is a button that "signs".
vi.mock("../../site-services/components/SignaturePad", () => ({
  SignaturePad: ({ label, onChange }: { label: string; onChange: (v: string) => void }) => (
    <button type="button" onClick={() => onChange("data:image/png;base64,c2ln")}>
      {`Draw ${label}`}
    </button>
  ),
}));

const FILES = "/api/v1/orgs/acme-motors/dms/site-services/public/appointment-report/tok-1/files";

const REPORT: PublicReport = {
  sr_no: "SR/DLA/26-27/0001",
  organisation: "Acme Motors",
  visit: {
    customer: "Narang Plastics",
    summary: "Quarterly service",
    date: "2026-12-08",
    assets: ["RO plant 1"],
    address: { street1: "Plot 4", street2: "", city: "Peenya", state: "", zip_code: "", country: "" },
    technician: "Ravi",
  },
  findings: "Membrane fouled",
  remarks: "",
  items: [
    { item_name: "Membrane cleaning", line_type: "SERVICE", quantity: 1, description: "" },
    { item_name: "Filter cartridge", line_type: "PART", quantity: 2, description: "Replaced" },
  ],
  photos: [{ caption: "Before", url: `${FILES}/photo/ph1/` }],
  technician_signature: { url: `${FILES}/technician-signature/`, signed_at: "2026-12-08T10:00:00Z" },
  sign_token_expires_at: "2026-12-15T10:00:00Z",
};

function renderAt(path = "/sign/acme-motors/tok-1") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/sign/:orgSlug/:token" element={<PublicSignScreen />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function notFound() {
  return new ApiError({
    type: "about:blank",
    title: "Not found",
    status: 404,
    detail: "Sign link not found.",
    code: "not_found",
    trace_id: "",
  });
}

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(fetchPublicReport).mockResolvedValue(REPORT);
  vi.mocked(signPublicReport).mockResolvedValue({ sr_no: REPORT.sr_no, signed: true });
});

describe("the customer's sign page", () => {
  it("shows the report as the customer signs it, its files through the link", async () => {
    renderAt();
    expect(await screen.findByRole("heading", { name: "Service Report SR/DLA/26-27/0001" })).toBeInTheDocument();
    expect(fetchPublicReport).toHaveBeenCalledWith("acme-motors", "tok-1");
    expect(screen.getByText("Acme Motors")).toBeInTheDocument();
    expect(screen.getByText("Narang Plastics")).toBeInTheDocument();
    expect(screen.getByText("Membrane cleaning")).toBeInTheDocument();
    expect(screen.getByText("Membrane fouled")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Before" })).toHaveAttribute("src", `${FILES}/photo/ph1/`);
    expect(screen.getByRole("img", { name: "The technician's signature" })).toHaveAttribute(
      "src",
      `${FILES}/technician-signature/`,
    );
  });

  it("needs a name and a signature, then signs and thanks them", async () => {
    renderAt();
    const button = await screen.findByRole("button", { name: "Sign the report" });
    fireEvent.click(button);
    expect(screen.getByRole("alert")).toHaveTextContent("Please enter your name.");
    fireEvent.change(screen.getByLabelText("Your name"), { target: { value: " Mr. Shah " } });
    fireEvent.click(button);
    expect(screen.getByRole("alert")).toHaveTextContent("Please sign in the box.");
    expect(signPublicReport).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Draw Your signature" }));
    fireEvent.click(button);
    expect(await screen.findByRole("heading", { name: "Signed. Thank you, Mr. Shah." })).toBeInTheDocument();
    expect(signPublicReport).toHaveBeenCalledWith("acme-motors", "tok-1", {
      customer_name: "Mr. Shah",
      signature: "data:image/png;base64,c2ln",
    });
  });

  it("a dead link says so once, never why", async () => {
    vi.mocked(fetchPublicReport).mockRejectedValue(notFound());
    renderAt();
    expect(await screen.findByRole("heading", { name: "This link is no longer valid" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Sign the report" })).not.toBeInTheDocument();
  });

  it("a link that died while the page was open says so on signing", async () => {
    vi.mocked(signPublicReport).mockRejectedValue(notFound());
    renderAt();
    fireEvent.change(await screen.findByLabelText("Your name"), { target: { value: "Shah" } });
    fireEvent.click(screen.getByRole("button", { name: "Draw Your signature" }));
    fireEvent.click(screen.getByRole("button", { name: "Sign the report" }));
    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent("This link is no longer valid."),
    );
  });
});
