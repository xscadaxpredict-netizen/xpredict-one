/**
 * DMS SETTINGS -> MASTERS -> AMC TYPES (the owner, 2026-12-07: "what if users
 * want a new type with defined clauses and documents?"), in the shared list
 * format: Active by default, New AMC Type on the right, the topbar's search, a
 * ⋮ per row (Edit, Make inactive / Make active, Delete -- greyed while a plan is
 * on it), and a type opening beside the list (`amc-types/<id>`). New and Edit
 * are their own page.
 *
 * FILED AT A TERRITORY (2026-12-08), THE ORGANISATION'S SHARED OR NOT (R4): a
 * Territory column and a "Shared" tag; from a territory a shared type is listed
 * (it is offered on their plans) and greyed in the ⋮.
 *
 * Every organisation started with Comprehensive and Non-Comprehensive, at the
 * organisation.
 */

import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { asProblem } from "@xpredict/api-client";
import {
  ConfirmDialog,
  ErrorState,
  ListFilter,
  RowMenu,
  TableSkeleton,
  listPageStyles as listStyles,
} from "@xpredict/ui";

import { useAccess } from "../../../../shell/access";
import { useShellContext } from "../../../../shell/context";
import { usePageSearch } from "../../../../stores/pageSearchStore";
import { apiErrorMessage } from "../../../../shared/api/errorMessage";
import { appName } from "../../../../shared/createdIn";
import styles from "../../services/requests/Requests.module.css";
import { PlusIcon } from "../../../../shared/components/icons";
import type { AmcTypeRecord } from "./amcTypes";
import { AmcTypePanel } from "./AmcTypePanel";
import { amcTypesPath, coversPartsWord, SHARED_NOTE } from "./amcTypeWords";
import { useAmcTypes, useDeleteAmcType, useUpdateAmcType } from "./useAmcTypes";

type Filter = "active" | "inactive" | "all";

const FILTERS = [
  { value: "active", label: "Active" },
  { value: "inactive", label: "Inactive" },
  { value: "all", label: "All AMC types" },
] as const;

export function AmcTypesPage() {
  const { membership } = useShellContext();
  const access = useAccess();
  const canCreate = access.can("sms.amc_type.create");
  const canUpdate = access.can("sms.amc_type.update");
  const canDelete = access.can("sms.amc_type.delete");

  const { data: types, isPending, isError, error, refetch } = useAmcTypes();
  const query = usePageSearch((state) => state.query);
  const [filter, setFilter] = useState<Filter>("active");
  const [deleting, setDeleting] = useState<AmcTypeRecord | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const update = useUpdateAmcType();
  const remove = useDeleteAmcType();

  const { typeId } = useParams<{ typeId: string }>();
  const navigate = useNavigate();
  const basePath = amcTypesPath(membership.org_slug);

  const needle = query.trim().toLowerCase();
  const shown = types?.filter(
    (t) =>
      (filter === "all" || (filter === "active") === t.is_active) &&
      (!needle ||
        `${t.name} ${t.description} ${t.territory_name}`.toLowerCase().includes(needle)),
  );
  const selected = typeId ? types?.find((t) => t.id === typeId) : undefined;

  const setActive = (type: AmcTypeRecord, active: boolean) =>
    update.mutate(
      { typeId: type.id, input: { is_active: active } },
      { onError: (err) => setFailure(apiErrorMessage(err, "The AMC type was not changed.")) },
    );

  const menu = (type: AmcTypeRecord) => {
    const inUse = type.plan_count + type.sales_count > 0;
    // A shared type is a territory's to use, not to change.
    const mayUpdate = canUpdate && type.editable;
    const mayDelete = canDelete && type.editable;
    return (
      <RowMenu
        label={`More actions for ${type.name}`}
        items={[
          {
            label: "Edit",
            disabled: !mayUpdate,
            onSelect: () => void navigate(`${basePath}/${type.id}/edit`),
          },
          type.is_active
            ? { label: "Make inactive", disabled: !mayUpdate, onSelect: () => setActive(type, false) }
            : { label: "Make active", disabled: !mayUpdate, onSelect: () => setActive(type, true) },
          {
            label: "Delete",
            // A type in use is made inactive, never deleted.
            disabled: !mayDelete || inUse,
            onSelect: () => setDeleting(type),
          },
        ]}
        note={
          !canUpdate && !canDelete
            ? "You can view AMC types but not change them."
            : !type.editable
              ? SHARED_NOTE
              : inUse
                ? "AMC plans, quotes or sales orders are on it, so it cannot be deleted; make it inactive instead."
                : undefined
        }
      />
    );
  };

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>AMC Types</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter id="amc-types-filter" value={filter} options={FILTERS} onChange={setFilter} />
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 AMC type" : `${String(shown.length)} AMC types`}
          </span>
        )}
        <span className={listStyles.spacer} />
        <button
          type="button"
          className={listStyles.primaryButton}
          aria-disabled={canCreate ? undefined : true}
          title={canCreate ? undefined : "You can view AMC types but not make them."}
          onClick={() => {
            if (canCreate) void navigate(`${basePath}/new`);
          }}
        >
          <PlusIcon />
          New AMC Type
        </button>
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && <TableSkeleton label="AMC types" columns={[240, 160, 200, 90, 90, 90, 100, 56]} rows={4} />}
          {isError && (
            <ErrorState
              title="Could not load AMC types"
              code={asProblem(error).code}
              traceId={asProblem(error).trace_id}
              onRetry={() => void refetch()}
            />
          )}
          {shown && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <caption className={listStyles.visuallyHidden}>
                  AMC types. Select one to see its clauses and documents.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">AMC type</th>
                    <th scope="col">Territory</th>
                    <th scope="col">Covers</th>
                    <th scope="col">Clauses</th>
                    <th scope="col">Documents</th>
                    <th scope="col">Plans</th>
                    <th scope="col">Created in</th>
                    <th scope="col">Status</th>
                    <th scope="col" className={listStyles.actions}>
                      <span className={listStyles.visuallyHidden}>Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((type) => {
                    const open = type.id === selected?.id;
                    return (
                      <tr
                        key={type.id}
                        className={listStyles.row}
                        data-open={open || undefined}
                        onClick={() => void navigate(`${basePath}/${type.id}`)}
                      >
                        <th scope="row">
                          <div className={listStyles.stack}>
                            <div className={listStyles.entity}>
                              <Link
                                to={`${basePath}/${type.id}`}
                                className={listStyles.primary}
                                aria-current={open ? "page" : undefined}
                                onClick={(event) => event.stopPropagation()}
                              >
                                {type.name}
                              </Link>
                              {type.shared && <span className={listStyles.tag}>Shared</span>}
                            </div>
                            {type.description && (
                              <span className={listStyles.sub}>{type.description}</span>
                            )}
                          </div>
                        </th>
                        <td>{type.territory_name}</td>
                        <td>{coversPartsWord(type.covers_parts)}</td>
                        <td>{type.clauses.length}</td>
                        <td>{type.documents.length}</td>
                        <td>{type.plan_count}</td>
                        <td>{appName(type.source_app)}</td>
                        <td>
                          <span
                            className={styles.status}
                            data-status={type.is_active ? "ACTIVE" : "EXPIRED"}
                          >
                            {type.is_active ? "Active" : "Inactive"}
                          </span>
                        </td>
                        <td className={listStyles.actions} onClick={(event) => event.stopPropagation()}>
                          {menu(type)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              {shown.length === 0 && (
                <p className={listStyles.empty}>
                  {needle ? `No AMC types match “${query.trim()}”.` : "No AMC types here."}
                </p>
              )}
            </div>
          )}
          {typeId && types && !selected && (
            <p className={listStyles.missing} role="status">
              That AMC type does not exist.{" "}
              <Link to={basePath} className={listStyles.linkButton}>
                Back to all AMC types
              </Link>
            </p>
          )}
        </div>

        {selected && (
          <div className={listStyles.panelSlot}>
            <AmcTypePanel
              key={selected.id}
              type={selected}
              menu={menu(selected)}
              canUpdate={canUpdate && selected.editable}
              onClose={() => void navigate(basePath)}
            />
          </div>
        )}
      </div>

      <ConfirmDialog
        open={deleting !== null}
        title="Delete AMC type?"
        message={
          deleting
            ? `${deleting.name} will be deleted with its clauses and documents. This cannot be undone.`
            : ""
        }
        confirmLabel={remove.isPending ? "Deleting…" : "Delete"}
        intent="danger"
        onConfirm={() => {
          if (!deleting) return;
          const gone = deleting;
          remove.mutate(gone.id, {
            onSuccess: () => {
              setDeleting(null);
              if (gone.id === typeId) void navigate(basePath);
            },
            onError: (err) => {
              setDeleting(null);
              setFailure(apiErrorMessage(err, "The AMC type was not deleted."));
            },
          });
        }}
        onCancel={() => setDeleting(null)}
      />
      <ConfirmDialog
        open={failure !== null}
        title="AMC type not changed"
        message={failure ?? ""}
        confirmLabel="OK"
        intent="primary"
        onConfirm={() => setFailure(null)}
        onCancel={() => setFailure(null)}
      />
    </div>
  );
}
