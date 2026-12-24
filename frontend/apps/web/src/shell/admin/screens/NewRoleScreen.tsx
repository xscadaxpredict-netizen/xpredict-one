/**
 * Admins and Roles → Roles → Add Role: NEW ROLE (C72 piece 5; the owner,
 * 2026-11-20, designed on the canvas "New Role screen" from Zoho's).
 *
 *   Role name*, Description (max 500), Copy permissions from (a built-in role
 *   or one of the organisation's own).
 *
 *   One card per module, one row per page or tab, columns Full / View /
 *   Create / Edit / Delete / Others. A dash: that page has no such action.
 *   "More Permissions" opens the row's special actions underneath.
 *
 * THE GRID IS THE SERVER'S SECTION TREE (`/admin/role-builder/`), not a list
 * typed here: a new page or action appears with its migration.
 *
 * THE RULES, AS YOU CLICK (C79 rule 5): ticking anything ticks the row's View;
 * unticking View clears the row; Full ticks or clears the whole row. The
 * server checks all of them again, and that nobody builds a role with more
 * than they hold.
 *
 * EDIT ROLE IS THIS PAGE, FILLED IN (`EditRoleScreen`, a custom role's ⋮ →
 * Edit Role): the same grid and the same rules, because the server saves an
 * edited role exactly like a new one. No "Copy permissions from" -- the role
 * already has its own. Save and Cancel go back to the role's side panel.
 */

import { asProblem } from "@xpredict/api-client";
import { ErrorState, RolePermissionGrid, rolePermissionCount } from "@xpredict/ui";
import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";

import { useShellContext } from "../../context";
import { Button } from "../../components/Button";
import { FormBanner } from "../../components/FormBanner";
import {
  useCreatePanelRole,
  usePanelRoles,
  useRoleBuilder,
  useUpdatePanelRole,
} from "../hooks/useRoles";
import styles from "./NewRoleScreen.module.css";

/** The role Edit Role opens with: what it is called and holds today. */
interface EditedRole {
  code: string;
  name: string;
  summary: string;
  permissions: string[];
}

export function NewRoleScreen() {
  return <RoleForm />;
}

/**
 * Edit Role: waits for the role and the grid, then opens the form filled in.
 * The role's permissions come from the builder's copy-from list, which holds
 * every one of this organisation's own roles.
 */
export function EditRoleScreen() {
  const { roleCode = "" } = useParams();
  const roles = usePanelRoles();
  const builder = useRoleBuilder();

  if (roles.isPending || builder.isPending) {
    return (
      <div className={styles.page}>
        <p className={styles.note}>Loading the role…</p>
      </div>
    );
  }
  if (roles.isError || builder.isError) {
    const failure = asProblem(roles.error ?? builder.error);
    return (
      <div className={styles.page}>
        <ErrorState
          title="Could not load this role"
          code={failure.code}
          traceId={failure.trace_id}
          onRetry={() => {
            void roles.refetch();
            void builder.refetch();
          }}
        />
      </div>
    );
  }

  const role = roles.data.find((r) => r.code === roleCode);
  const template = builder.data.templates.find((t) => t.code === roleCode);
  if (!role || role.built_in || !role.editable || !template) {
    return (
      <div className={styles.page}>
        <p className={styles.note}>
          {role?.built_in
            ? "Built-in roles cannot be changed."
            : role && !role.editable
              ? "You can change only a role below your own."
              : "This role does not exist, or was deleted."}
        </p>
      </div>
    );
  }

  return (
    <RoleForm
      editing={{
        code: role.code,
        name: role.name,
        summary: role.summary,
        permissions: template.permissions,
      }}
    />
  );
}

function RoleForm({ editing }: { editing?: EditedRole }) {
  const { membership } = useShellContext();
  const navigate = useNavigate();
  const rolesPath = `/${membership.org_slug}/admin/admins-and-roles/roles`;
  // Where Save and Cancel go: the list after New Role, the role's panel after Edit.
  const backPath = editing ? `${rolesPath}/${editing.code}` : rolesPath;
  const { data: builder, isPending, isError, error, refetch } = useRoleBuilder();
  const { mutateAsync: create, isPending: creating } = useCreatePanelRole();
  const { mutateAsync: update, isPending: updating } = useUpdatePanelRole();
  const saving = creating || updating;

  const [name, setName] = useState(editing?.name ?? "");
  const [description, setDescription] = useState(editing?.summary ?? "");
  const [held, setHeld] = useState<Set<string>>(() => new Set(editing?.permissions ?? []));
  const [nameError, setNameError] = useState<string | null>(null);
  const [problem, setProblem] = useState<{ message: string; traceId?: string } | null>(null);

  function copyFrom(code: string) {
    const template = builder?.templates.find((t) => t.code === code);
    setHeld(new Set(template?.permissions ?? []));
  }

  async function save() {
    setProblem(null);
    setNameError(null);
    if (!name.trim()) {
      setNameError("Enter a role name.");
      return;
    }
    if (held.size === 0) {
      setProblem({ message: "Tick at least one permission." });
      return;
    }
    const body = { name: name.trim(), description: description.trim(), permissions: [...held] };
    try {
      if (editing) {
        await update({ code: editing.code, body });
      } else {
        await create(body);
      }
      void navigate(backPath);
    } catch (failure) {
      const found = asProblem(failure);
      const fieldMessage = found.errors?.[0]?.detail;
      setProblem({
        message: fieldMessage ?? found.detail,
        traceId: found.status >= 500 ? found.trace_id : undefined,
      });
    }
  }

  const total = builder ? rolePermissionCount(builder.modules) : undefined;

  return (
    <div className={styles.page}>
      <header className={styles.header}>
        <h1 className={styles.title}>{editing ? "Edit Role" : "New Role"}</h1>
      </header>

      <div className={styles.body}>
        {problem && <FormBanner traceId={problem.traceId}>{problem.message}</FormBanner>}

        <section aria-label="Role details" className={styles.card}>
          <div className={styles.pair}>
            <div className={styles.field}>
              <label htmlFor="role-name" className={styles.label}>
                Role name <span className={styles.required}>*</span>
              </label>
              <input
                id="role-name"
                type="text"
                maxLength={100}
                value={name}
                aria-invalid={nameError ? true : undefined}
                aria-describedby={nameError ? "role-name-error" : undefined}
                onChange={(event) => setName(event.target.value)}
                className={styles.input}
              />
              {nameError && (
                <p id="role-name-error" className={styles.fieldError}>
                  {nameError}
                </p>
              )}
            </div>

            {!editing && (
              <div className={styles.field}>
                <label htmlFor="role-copy" className={styles.label}>
                  Copy permissions from
                </label>
                <select
                  id="role-copy"
                  className={styles.input}
                  defaultValue=""
                  onChange={(event) => copyFrom(event.target.value)}
                >
                  <option value="">Start blank</option>
                  {builder?.templates.map((template) => (
                    <option key={template.code} value={template.code}>
                      {template.name}
                    </option>
                  ))}
                </select>
              </div>
            )}
          </div>

          <div className={styles.field}>
            <label htmlFor="role-description" className={styles.label}>
              Description
            </label>
            <textarea
              id="role-description"
              rows={3}
              maxLength={500}
              placeholder="Max. 500 characters"
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              className={styles.textarea}
            />
          </div>
        </section>

        <div className={styles.permissionsHeading}>
          <h2 className={styles.subtitle}>Permissions</h2>
          {total !== undefined && (
            <p className={styles.count} aria-live="polite">
              {held.size} of {total} permissions selected
            </p>
          )}
        </div>

        {isPending && <p className={styles.note}>Loading the Admin panel&rsquo;s pages…</p>}
        {isError && (
          <ErrorState
            title="Could not load the permissions"
            code={asProblem(error).code}
            traceId={asProblem(error).trace_id}
            onRetry={() => void refetch()}
          />
        )}

        {/* The grid and its rules are shared with DMS settings -> Roles (`@xpredict/ui`). */}
        {builder && (
          <RolePermissionGrid modules={builder.modules} held={held} onChange={setHeld} />
        )}

        <p className={styles.notice}>
          Ticking any action ticks View too: you cannot act on a page you cannot see. Unticking
          View clears the row.
        </p>
        <p className={styles.notice}>
          Actions marked <strong>Organisation only</strong> are for the whole organisation: a role
          holding any of them is given only to people at the organisation, never to a territory
          admin.
        </p>
      </div>

      <footer className={styles.footer}>
        <Button type="button" isLoading={saving} onClick={() => void save()}>
          {saving ? "Saving…" : "Save"}
        </Button>
        <Button type="button" variant="secondary" onClick={() => void navigate(backPath)}>
          Cancel
        </Button>
      </footer>
    </div>
  );
}
