/**
 * One role, opened beside the Roles tab's list (the owner, 2026-11-20, from
 * Zoho's) -- the same shape as every Admin panel side panel
 * (`RecordPanel.module.css`): a header with the role's initials, name,
 * description and ⋮, then tabs that stay put while the content scrolls.
 *
 * TWO TABS:
 *   Permissions  what the role holds, page by page: every action of the page,
 *                the held ones filled in. Read from the role builder's tree
 *                (`/admin/role-builder/`), so it is the same names as New Role.
 *   Users        who holds it, by the role each person actually holds (C89):
 *                the owner, the Organization Admins, or a custom role's own
 *                holders -- nobody until Assign Admin can give one.
 *
 * THE ⋮ IS A CUSTOM ROLE'S ONLY -- on the row Edit / Move / Delete Role, in the
 * panel Assign Users as well (the owner's Zoho screens). Built-in roles
 * cannot be changed or deleted, so they have none.
 *
 *   Edit Role     New Role's page, filled in (`admin.role.update`).
 *   Delete Role   "Are you sure?", then the request while the question is open,
 *                 so the server's refusal -- somebody still holds the role, a
 *                 member or a pending person -- is shown right there
 *                 (`admin.role.delete`).
 *   Move up / Move down   its place in the order (the owner, 2026-12-23; also
 *                 `admin.role.update`). Only a role BELOW YOUR OWN is yours to
 *                 edit, delete or move, and never past your own.
 *   Assign Users  Assign Admin's page with this role chosen (C89) -- for whoever
 *                 may assign admins, and only a role they may give.
 *
 * NO CLONE ROLE: the owner does not want it (2026-11-23), though Zoho has it.
 * New Role's "Copy permissions from" already starts a role from another.
 */

import { asProblem } from "@xpredict/api-client";
import { DetailPanel, RolePermissionsList } from "@xpredict/ui";
import { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";

import { useAccess } from "../../access";
import { useShellContext } from "../../context";
import { type PanelRole, whyNotGiven } from "../api/roles";
import { useAdmins } from "../hooks/useAdmins";
import { useDeletePanelRole, useRoleBuilder } from "../hooks/useRoles";
import { roleInitials } from "../screens/RolesScreen";
import { ConfirmAppDialog } from "./ConfirmAppDialog";
import { recordPanelStyles as panel } from "@xpredict/ui";
import styles from "./RoleDetailPanel.module.css";
import { RowMenu, type RowMenuItem } from "@xpredict/ui";
import { displayName } from "./UserActions";

/** The Roles tab moves the role, and shows why when it could not. */
export type MoveRole = (role: PanelRole, direction: "up" | "down") => void;

/**
 * A custom role's ⋮, on its row or in its panel -- one component, so both
 * behave the same; only the order and Assign Users differ, as Zoho's do.
 */
function RoleActions({
  role,
  place,
  onMove,
}: {
  role: PanelRole;
  place: "row" | "panel";
  onMove: MoveRole;
}) {
  const access = useAccess();
  const { membership } = useShellContext();
  const navigate = useNavigate();
  const location = useLocation();
  const rolesPath = `/${membership.org_slug}/admin/admins-and-roles/roles`;
  const { mutateAsync: remove } = useDeletePanelRole({
    // Off the deleted role's address, so its panel does not linger -- but only
    // if it is the one open: deleting another from its row leaves yours be.
    onDeleted: () => {
      if (location.pathname.startsWith(`${rolesPath}/${role.code}`)) void navigate(rolesPath);
    },
  });
  const [deleting, setDeleting] = useState(false);

  if (role.built_in) return null;

  const canUpdate = access.can("admin.role.update");
  const edit: RowMenuItem = {
    label: "Edit Role",
    disabled: !canUpdate || !role.editable,
    onSelect: () => void navigate(`${rolesPath}/${role.code}/edit`),
  };
  const moves: RowMenuItem[] = [
    {
      label: "Move up",
      disabled: !canUpdate || !role.can_move_up,
      onSelect: () => onMove(role, "up"),
    },
    {
      label: "Move down",
      disabled: !canUpdate || !role.can_move_down,
      onSelect: () => onMove(role, "down"),
    },
  ];
  const del: RowMenuItem = {
    label: "Delete Role",
    danger: true,
    disabled: !access.can("admin.role.delete") || !role.editable,
    onSelect: () => setDeleting(true),
  };
  const assignUsers: RowMenuItem = {
    label: "Assign Users",
    disabled: !(
      role.grantable &&
      access.can("admin.admin.assign_admin") &&
      access.can("admin.user.view")
    ),
    onSelect: () =>
      void navigate(
        `/${membership.org_slug}/admin/admins-and-roles/assign-admin?role=${encodeURIComponent(role.code)}`,
      ),
  };
  const items = place === "row" ? [edit, ...moves, del] : [assignUsers, edit, ...moves, del];
  const whyNot = whyNotGiven(role);

  return (
    <>
      <RowMenu
        label={`More actions for ${role.name}`}
        items={items}
        note={
          !role.below_yours
            ? "You can give and change only roles below your own."
            : place === "panel" && whyNot
              ? `Assign Users: this role is ${whyNot}.`
              : undefined
        }
      />
      <ConfirmAppDialog
        open={deleting}
        onOpenChange={setDeleting}
        title={`Delete ${role.name}`}
        question="Are you sure you want to delete this role?"
        verb="Delete"
        onConfirm={() => remove(role.code)}
      />
    </>
  );
}

/** The ⋮ on a custom role's ROW: Edit, Move up, Move down, Delete. */
export function RoleRowActions({ role, onMove }: { role: PanelRole; onMove: MoveRole }) {
  return <RoleActions role={role} place="row" onMove={onMove} />;
}

/** The ⋮ in a custom role's PANEL header: Assign Users as well. */
function RolePanelActions({ role, onMove }: { role: PanelRole; onMove: MoveRole }) {
  return <RoleActions role={role} place="panel" onMove={onMove} />;
}

type Tab = "permissions" | "users";

interface RoleDetailPanelProps {
  role: PanelRole;
  onClose: () => void;
  onMove: MoveRole;
}

export function RoleDetailPanel({ role, onClose, onMove }: RoleDetailPanelProps) {
  const [tab, setTab] = useState<Tab>("permissions");

  return (
    <DetailPanel
      label={role.name}
      onClose={onClose}
      header={
        <>
          <span className={panel.badge} aria-hidden="true">
            {roleInitials(role.name)}
          </span>
          <div className={panel.heading}>
            <h2 className={panel.name}>{role.name}</h2>
            {/* Never given below the organisation (2026-12-16). */}
            {role.organisation_only && (
              <p className={styles.orgOnly}>Organisation only — never given to a territory admin</p>
            )}
            {role.summary ? (
              <p className={panel.description}>{role.summary}</p>
            ) : (
              <button
                type="button"
                className={styles.addDescription}
                aria-disabled="true"
                title="Coming later"
              >
                Add Description
              </button>
            )}
          </div>
          <RolePanelActions role={role} onMove={onMove} />
        </>
      }
    >
      <div className={panel.tabs} role="tablist" aria-label={`${role.name} details`}>
        {(
          [
            ["permissions", "Permissions"],
            ["users", "Users"],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="tab"
            id={`role-tab-${id}`}
            aria-selected={tab === id}
            aria-controls={`role-panel-${id}`}
            className={panel.tab}
            onClick={() => setTab(id)}
          >
            {label}
          </button>
        ))}
      </div>

      <div
        role="tabpanel"
        id={`role-panel-${tab}`}
        aria-labelledby={`role-tab-${tab}`}
        className={panel.panel}
      >
        {tab === "permissions" ? <Permissions role={role} /> : <Holders role={role} />}
      </div>
    </DetailPanel>
  );
}

/**
 * What the role holds, page by page. The owner's row is a rule, not a list:
 * every permission, including ones no role can give.
 */
function Permissions({ role }: { role: PanelRole }) {
  const { data: builder, isPending, isError } = useRoleBuilder();

  if (role.code === "owner") {
    return (
      <p className={panel.note}>
        The owner holds every permission by rule, including ones no role can give.
      </p>
    );
  }
  if (isPending) return <p className={panel.note}>Loading…</p>;
  if (isError || !builder) {
    return <p className={panel.note}>Could not load this role&rsquo;s permissions.</p>;
  }

  const held = new Set(builder.templates.find((t) => t.code === role.code)?.permissions ?? []);

  // Shared with DMS settings -> Roles (`@xpredict/ui`).
  return <RolePermissionsList roleName={role.name} modules={builder.modules} held={held} />;
}

/**
 * Who holds the role: the Admins tab's list, matched on the role EACH PERSON
 * ACTUALLY HOLDS (`admin_role.code`, C89) -- so Organization Admin lists only
 * its own holders, and a custom role lists its own, never each other's.
 */
function Holders({ role }: { role: PanelRole }) {
  const { data: admins, isPending, isError, error } = useAdmins();

  if (isPending) return <p className={panel.note}>Loading…</p>;
  if (isError) {
    return (
      <p className={panel.note}>
        {asProblem(error).status === 403
          ? "You cannot see who holds this role."
          : "Could not load who holds this role."}
      </p>
    );
  }

  const holders = (admins ?? []).filter((admin) => admin.admin_role.code === role.code);
  if (holders.length === 0) {
    return (
      <p className={panel.note}>
        {role.built_in
          ? "Nobody has this role."
          : "Nobody has this role yet. Giving a role to somebody comes with Assign Admin."}
      </p>
    );
  }

  return (
    <div className={panel.scroll}>
      <p className={panel.count}>
        {holders.length === 1 ? "1 user" : `${String(holders.length)} users`}
      </p>
      <ul className={panel.people} aria-label={`People with ${role.name}`}>
        {holders.map((admin) => (
          <li key={admin.id} className={panel.person}>
            <span className={panel.avatar} aria-hidden="true">
              {roleInitials(displayName(admin))}
            </span>
            <div className={panel.personText}>
              <span className={panel.personName}>{displayName(admin)}</span>
              {displayName(admin) !== admin.email && (
                <span className={panel.email}>{admin.email}</span>
              )}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
