/**
 * The Admin panel -> Security & Controls -> POSITION (the owner, 2026-12-17;
 * DMS settings' Position tab from 2026-11-27): the organisation's one chart, a
 * position's side panel (its People tab one row per app), New Position and
 * Edit on their own page, Delete. The server's rules are tested in the
 * backend; these test the screens.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { ApiError } from "@xpredict/api-client";

import { fetchMe } from "../api/auth";
import type * as authApi from "../api/auth";
import {
  createPosition,
  deletePosition,
  fetchPositionPeople,
  fetchPositions,
  updatePosition,
  type Position,
} from "../admin/api/positions";
import type * as positionsApi from "../admin/api/positions";
import AdminRoutes from "../admin/routes";
import { useUiStore } from "../../stores/uiStore";
import { renderRoute } from "./harness";
import { me, ownerMembership } from "./factories";

vi.mock("../api/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof authApi>()),
  fetchMe: vi.fn(),
  logout: vi.fn().mockResolvedValue(undefined),
}));

// The chart helpers are real; only the calls are mocked.
vi.mock(
  "../admin/api/positions",
  async (importOriginal) => ({
    ...(await importOriginal<typeof positionsApi>()),
    fetchPositions: vi.fn(),
    createPosition: vi.fn(),
    updatePosition: vi.fn(),
    deletePosition: vi.fn(),
    fetchPositionPeople: vi.fn(),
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

const ALL = [
  "admin.position.view",
  "admin.position.create",
  "admin.position.update",
  "admin.position.delete",
];

function signedInWith(permissions: string[]) {
  const owner = ownerMembership();
  vi.mocked(fetchMe).mockResolvedValue(
    me({
      memberships: [
        {
          ...owner,
          apps: owner.apps.map((app) =>
            app.key === "admin"
              ? {
                  ...app,
                  // The owner's Admin panel permissions, with the chart's own replaced by these.
                  permissions: [
                    ...app.permissions.filter((code) => !code.startsWith("admin.position.")),
                    ...permissions,
                  ],
                }
              : app,
          ),
        },
      ],
    }),
  );
}

function position(overrides: Partial<Position>): Position {
  return {
    id: "x",
    name: "",
    description: "",
    share_with_peers: false,
    parent_id: "top",
    is_root: false,
    people_count: 0,
    ...overrides,
  };
}

/** In chart order, as the server sends it. */
const CHART: Position[] = [
  // The top is the Owner position, held by the owner (2026-11-27).
  position({
    id: "top",
    name: "Owner",
    parent_id: null,
    is_root: true,
    people_count: 1,
  }),
  position({ id: "md", name: "Managing Director", people_count: 1 }),
  position({
    id: "sm",
    name: "Sales Manager",
    parent_id: "md",
    people_count: 2,
    description: "Leads sales",
  }),
  position({
    id: "se",
    name: "Sales Executive",
    parent_id: "sm",
    people_count: 5,
    share_with_peers: true,
  }),
  position({ id: "tech", name: "Technician", parent_id: "md" }),
];

const screens = [{ path: "admin/*", element: <AdminRoutes /> }];
const PAGE = "/acme-motors/admin/positions";

/* jsdom has no `showModal()` / `close()` on <dialog>: enough for Delete's question. */
beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function showModal(
    this: HTMLDialogElement,
  ) {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
    this.removeAttribute("open");
    this.dispatchEvent(new Event("close"));
  };
});

beforeEach(() => {
  vi.clearAllMocks();
  window.localStorage.clear();
  useUiStore.setState({ openSettingsModule: {}, isSidebarCollapsed: false });
  signedInWith(ALL);
  vi.mocked(fetchPositions).mockResolvedValue(CHART);
  vi.mocked(fetchPositionPeople).mockResolvedValue([]);
});

function boxNamed(name: string) {
  return screen.getByRole("button", { name: new RegExp(`^${name}`) });
}

async function showChart(path = PAGE) {
  const rendered = renderRoute({ path, children: screens });
  await screen.findByRole("button", { name: /^Sales Executive/ });
  return rendered;
}

describe("the chart", () => {
  it("draws the organisation on top as a picture only, with Owner under it", async () => {
    await showChart();

    const chartBox = screen.getByRole("region", { name: "Position chart" });
    const org = within(chartBox).getByLabelText(
      "Acme Motors, the organisation",
    );
    // Not a button: nothing opens from it.
    expect(org.tagName).toBe("DIV");
    expect(org).toHaveTextContent("Organisation");
    // Owner hangs under it.
    expect(
      org.compareDocumentPosition(boxNamed("Owner")) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(boxNamed("Owner").closest("ul")?.parentElement?.contains(org)).toBe(
      true,
    );
  });

  it("draws the Owner position and each position under whom it reports to", async () => {
    await showChart();

    expect(screen.getByRole("heading", { name: "Position", level: 1 })).toBeInTheDocument();
    expect(boxNamed("Owner")).toHaveTextContent("1 person");
    expect(boxNamed("Sales Manager")).toHaveTextContent("2 people");
    expect(boxNamed("Sales Executive")).toHaveTextContent("Shares with peers");
    expect(boxNamed("Sales Manager")).not.toHaveTextContent(
      "Shares with peers",
    );
    // Not counting the Owner position at the top.
    expect(screen.getByText("4 positions")).toBeInTheDocument();
  });

  it("folds what reports to a position", async () => {
    await showChart();

    fireEvent.click(screen.getByRole("button", { name: "Fold Sales Manager" }));
    expect(
      screen.queryByRole("button", { name: /^Sales Executive/ }),
    ).not.toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("button", { name: "Unfold Sales Manager" }),
    );
    expect(boxNamed("Sales Executive")).toBeInTheDocument();
  });

  it("is searched from the topbar", async () => {
    await showChart();

    fireEvent.change(screen.getByPlaceholderText("Search positions"), {
      target: { value: "sales" },
    });
    expect(screen.getByText("2 matches")).toBeInTheDocument();
    expect(boxNamed("Sales Manager")).toHaveAttribute("data-match");
    expect(boxNamed("Technician")).not.toHaveAttribute("data-match");
  });
});

describe("a position's panel", () => {
  it("opens beside the chart with its basic info", async () => {
    await showChart();

    fireEvent.click(boxNamed("Sales Manager"));

    const panel = await screen.findByRole("complementary", {
      name: "Sales Manager",
    });
    expect(
      within(panel).getByText("Reports to Managing Director"),
    ).toBeInTheDocument();
    expect(within(panel).getByText("Leads sales")).toBeInTheDocument();
    expect(within(panel).getByText("Off")).toBeInTheDocument();
  });

  it("lists who holds it on the People tab", async () => {
    vi.mocked(fetchPositionPeople).mockResolvedValue([
      {
        id: "m1",
        first_name: "Ravi",
        last_name: "Kumar",
        email: "ravi@acme.test",
        app: "dms",
        app_name: "DMS",
        role: { code: "dms.manager", name: "Manager" },
        places: ["North"],
        access_status: "active",
      },
      // Held per app (2026-12-17): the same person in CRM is a second row.
      {
        id: "m1",
        first_name: "Ravi",
        last_name: "Kumar",
        email: "ravi@acme.test",
        app: "crm",
        app_name: "CRM",
        role: { code: "crm.member", name: "CRM user" },
        places: ["North"],
        access_status: "disabled",
      },
    ]);
    await showChart(`${PAGE}/sm`);

    const panel = await screen.findByRole("complementary", {
      name: "Sales Manager",
    });
    fireEvent.click(within(panel).getByRole("tab", { name: "People (2)" }));

    expect(await within(panel).findAllByText("Ravi Kumar")).toHaveLength(2);
    expect(
      within(panel).getByText("DMS · ravi@acme.test · North"),
    ).toBeInTheDocument();
    expect(
      within(panel).getByText("CRM · ravi@acme.test · North"),
    ).toBeInTheDocument();
    expect(within(panel).getByText("Manager")).toBeInTheDocument();
    expect(within(panel).getByText("CRM user")).toBeInTheDocument();
    // Switched off in CRM only: the row says which app.
    expect(within(panel).getByText("CRM off")).toBeInTheDocument();
    expect(vi.mocked(fetchPositionPeople).mock.calls[0]![1]).toBe("sm");
    // It only lists: a position is given where an app is given (the owner, 2026-11-27).
    expect(
      within(panel).queryByRole("button", { name: /Assign users/ }),
    ).not.toBeInTheDocument();
  });

  it("greys Delete while positions report to it or people hold it", async () => {
    await showChart(`${PAGE}/sm`);

    fireEvent.keyDown(
      await screen.findByRole("button", {
        name: "More actions for Sales Manager",
      }),
      {
        key: "Enter",
      },
    );
    const menu = await screen.findByRole("menu");
    expect(
      within(menu).getByRole("menuitem", { name: "Delete" }),
    ).toHaveAttribute("aria-disabled", "true");
  });

  it("deletes an unused position after asking", async () => {
    vi.mocked(deletePosition).mockResolvedValue(undefined);
    const { router } = await showChart(`${PAGE}/tech`);

    fireEvent.keyDown(
      await screen.findByRole("button", {
        name: "More actions for Technician",
      }),
      {
        key: "Enter",
      },
    );
    fireEvent.click(
      within(await screen.findByRole("menu")).getByRole("menuitem", {
        name: "Delete",
      }),
    );
    fireEvent.click(await screen.findByRole("button", { name: "Delete" }));

    await waitFor(() => expect(deletePosition).toHaveBeenCalled());
    expect(vi.mocked(deletePosition).mock.calls[0]![1]).toBe("tech");
    await waitFor(() => expect(router.state.location.pathname).toBe(PAGE));
  });

  it("shows the server's refusal of a delete", async () => {
    vi.mocked(deletePosition).mockRejectedValue(
      new ApiError({
        type: "about:blank",
        title: "Conflict",
        status: 409,
        detail: "This position is in use: 1 pending invitation gives it.",
        code: "position_held",
        trace_id: "",
      }),
    );
    await showChart(`${PAGE}/tech`);

    fireEvent.keyDown(
      await screen.findByRole("button", {
        name: "More actions for Technician",
      }),
      {
        key: "Enter",
      },
    );
    fireEvent.click(
      within(await screen.findByRole("menu")).getByRole("menuitem", {
        name: "Delete",
      }),
    );
    fireEvent.click(await screen.findByRole("button", { name: "Delete" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "1 pending invitation gives it",
    );
  });

  it("shows the owner holding the Owner position, with no Assign users", async () => {
    vi.mocked(fetchPositionPeople).mockResolvedValue([
      {
        id: "owner",
        first_name: "Gajanan",
        last_name: "H",
        email: "owner@acme.test",
        app: "",
        app_name: "",
        role: { code: "owner", name: "Owner" },
        places: [],
        access_status: "active",
      },
    ]);
    await showChart(`${PAGE}/top`);

    const panel = await screen.findByRole("complementary", { name: "Owner" });
    expect(within(panel).getByText("Top of the chart")).toBeInTheDocument();
    fireEvent.click(within(panel).getByRole("tab", { name: "People (1)" }));

    expect(await within(panel).findByText("Gajanan H")).toBeInTheDocument();
    // The owner holds the top in every app.
    expect(within(panel).getByText("Every app · owner@acme.test")).toBeInTheDocument();
    expect(within(panel).getByText("1 person")).toBeInTheDocument();
    expect(
      within(panel).queryByRole("button", { name: /Assign users/ }),
    ).not.toBeInTheDocument();
  });

  it("offers nothing to change on the Owner position", async () => {
    await showChart(`${PAGE}/top`);

    fireEvent.keyDown(
      await screen.findByRole("button", {
        name: "More actions for Owner",
      }),
      {
        key: "Enter",
      },
    );
    const menu = await screen.findByRole("menu");
    expect(
      within(menu).getByRole("menuitem", { name: "Edit" }),
    ).toHaveAttribute("aria-disabled", "true");
    expect(
      within(menu).getByRole("menuitem", { name: "Delete" }),
    ).toHaveAttribute("aria-disabled", "true");
  });
});

describe("New Position, on its own page", () => {
  it("saves a position reporting to the one picked, and opens it", async () => {
    vi.mocked(createPosition).mockResolvedValue(
      position({ id: "svc", name: "Service Manager" }),
    );
    const { router } = renderRoute({
      path: `${PAGE}/new`,
      children: screens,
    });

    fireEvent.change(await screen.findByLabelText(/^Position name/), {
      target: { value: "Service Manager" },
    });
    // The top reads as the organisation and is the default.
    expect(screen.getByLabelText(/^Reports to/)).toHaveDisplayValue(
      "Owner (top)",
    );
    fireEvent.change(screen.getByLabelText(/^Reports to/), {
      target: { value: "md" },
    });
    fireEvent.click(
      screen.getByRole("checkbox", { name: /Share records with peers/ }),
    );
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(createPosition).toHaveBeenCalled());
    expect(vi.mocked(createPosition).mock.calls[0]![1]).toEqual({
      name: "Service Manager",
      description: "",
      share_with_peers: true,
      reports_to_id: "md",
    });
    await waitFor(() =>
      expect(router.state.location.pathname).toBe(`${PAGE}/svc`),
    );
  });

  it("sends the top as null", async () => {
    vi.mocked(createPosition).mockResolvedValue(
      position({ id: "new", name: "Director" }),
    );
    renderRoute({ path: `${PAGE}/new`, children: screens });

    fireEvent.change(await screen.findByLabelText(/^Position name/), {
      target: { value: "Director" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(createPosition).toHaveBeenCalled());
    expect(
      vi.mocked(createPosition).mock.calls[0]![1].reports_to_id,
    ).toBeNull();
  });

  it("needs a name, and shows a taken one on the field", async () => {
    vi.mocked(createPosition).mockRejectedValue(
      new ApiError({
        type: "about:blank",
        title: "Conflict",
        status: 409,
        detail: "Another position already uses that name.",
        code: "position_name_taken",
        trace_id: "",
      }),
    );
    renderRoute({ path: `${PAGE}/new`, children: screens });

    fireEvent.click(await screen.findByRole("button", { name: "Save" }));
    expect(
      await screen.findByText("A position needs a name."),
    ).toBeInTheDocument();
    expect(createPosition).not.toHaveBeenCalled();

    fireEvent.change(screen.getByLabelText(/^Position name/), {
      target: { value: "Sales Manager" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(
      await screen.findByText("Another position already uses that name."),
    ).toBeInTheDocument();
    expect(screen.getByLabelText(/^Position name/)).toHaveAttribute(
      "aria-invalid",
      "true",
    );
  });
});

describe("Edit Position", () => {
  it("is the form filled in, and never offers itself or what reports to it", async () => {
    renderRoute({ path: `${PAGE}/sm/edit`, children: screens });

    expect(
      await screen.findByRole("heading", { level: 1, name: "Edit Position" }),
    ).toBeInTheDocument();
    expect(await screen.findByLabelText(/^Position name/)).toHaveValue(
      "Sales Manager",
    );
    expect(screen.getByLabelText("Description")).toHaveValue("Leads sales");
    const reportsTo = screen.getByLabelText(/^Reports to/);
    expect(reportsTo).toHaveDisplayValue("Managing Director");
    const offered = within(reportsTo)
      .getAllByRole("option")
      .map((option) => option.textContent);
    expect(offered).toEqual(["Owner (top)", "Managing Director", "Technician"]);
  });

  it("moves it by its Reports to", async () => {
    vi.mocked(updatePosition).mockResolvedValue(CHART[2]!);
    renderRoute({ path: `${PAGE}/sm/edit`, children: screens });

    fireEvent.change(await screen.findByLabelText(/^Reports to/), {
      target: { value: "top" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(updatePosition).toHaveBeenCalled());
    expect(vi.mocked(updatePosition).mock.calls[0]!.slice(1)).toEqual([
      "sm",
      {
        name: "Sales Manager",
        description: "Leads sales",
        share_with_peers: false,
        reports_to_id: null,
      },
    ]);
  });

  it("is not offered for the organisation's own box", async () => {
    renderRoute({ path: `${PAGE}/top/edit`, children: screens });

    expect(
      await screen.findByText(/This is the Owner position/),
    ).toBeInTheDocument();
    expect(screen.queryByLabelText(/^Position name/)).not.toBeInTheDocument();
  });
});

describe("who may", () => {
  it("greys New Position, Edit and Delete for somebody who may only look", async () => {
    signedInWith(["admin.position.view"]);
    await showChart(`${PAGE}/tech`);

    expect(
      screen.getByRole("button", { name: /New Position/ }),
    ).toHaveAttribute("aria-disabled", "true");
    fireEvent.keyDown(
      await screen.findByRole("button", {
        name: "More actions for Technician",
      }),
      {
        key: "Enter",
      },
    );
    const menu = await screen.findByRole("menu");
    expect(
      within(menu).getByRole("menuitem", { name: "Edit" }),
    ).toHaveAttribute("aria-disabled", "true");
    expect(
      within(menu).getByRole("menuitem", { name: "Delete" }),
    ).toHaveAttribute("aria-disabled", "true");
  });
});
