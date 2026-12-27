/**
 * DMS -> Tools: a customer's machine on EC Dosing and Feasibility comes from
 * DMS's OWN address (the owner, 2026-12-24). They used to ask SMS, which now
 * refuses whoever has not been given SMS -- the box would have been empty with
 * no error.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor } from "@testing-library/react";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import { request } from "../../shared/api/request";
import DmsRoutes from "../../products/dms/routes";
import { renderRoute } from "./harness";
import { me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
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

const MACHINE = {
  id: "a1",
  name: "Narang RO",
  serial_number: "SN-1",
  item: { id: "i1", name: "RO Plant" },
  party_name: "Narang Plastics",
  address: { street1: "Plot 4", street2: "", city: "Peenya", state: "", zip_code: "560058", country: "" },
  installed_on: "2026-06-02",
};

vi.mock("../../shared/api/request", () => ({
  request: vi.fn((url: string) => {
    if (url.endsWith("/asset-choices/")) return Promise.resolve([MACHINE]);
    // The live figures never arrive: this is about the box, not the sums.
    if (url.endsWith("/calculate/")) return new Promise(() => {});
    return Promise.resolve(/template|settings/.test(url) ? {} : []);
  }),
}));

const asked = () => vi.mocked(request).mock.calls.map(([url]) => String(url));

beforeEach(() => {
  vi.mocked(request).mockClear();
  vi.mocked(fetchMe).mockResolvedValue(me({ memberships: [ownerMembership()] }));
});

/** A page of Tools with its machine box on screen. */
async function openWithBox(page: string, inputId: string): Promise<HTMLElement> {
  renderRoute({
    path: `/acme-motors/dms/tools/${page}`,
    children: [{ path: "dms/*", element: <DmsRoutes /> }],
  });
  // Feasibility opens on its list of proposals.
  if (page === "feasibility") {
    fireEvent.click(await screen.findByRole("button", { name: "New Proposal" }));
  }
  await waitFor(() => expect(document.getElementById(inputId)).toBeInTheDocument());
  return document.getElementById(inputId)!;
}

describe("the machine picker in Tools", () => {
  it.each([
    ["ec-dosing", "ec-asset-picker"],
    ["feasibility", "feas-asset-picker"],
  ])("offers DMS's own list on %s, and never asks SMS", async (page, inputId) => {
    const box = await openWithBox(page, inputId);
    fireEvent.focus(box);
    fireEvent.change(box, { target: { value: "SN-1" } });

    // Found by its serial number, shown with whose it is.
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Narang RO.*Narang Plastics/ }));
    expect(box).toHaveValue("Narang RO");
    expect(asked()).toContain("/api/v1/orgs/acme-motors/dms/tools/asset-choices/");
    expect(asked().filter((url) => url.includes("/sms/"))).toEqual([]);
  });

  it("fills in Feasibility's client name, address and survey date", async () => {
    const box = await openWithBox("feasibility", "feas-asset-picker");
    fireEvent.focus(box);
    fireEvent.change(box, { target: { value: "Narang" } });
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Narang RO/ }));

    expect(screen.getAllByDisplayValue("Narang RO").length).toBeGreaterThan(1);
    expect(screen.getByDisplayValue(/Plot 4.*Peenya.*560058/)).toBeInTheDocument();
    expect(screen.getByDisplayValue("2026-06-02")).toBeInTheDocument();
  });
});
