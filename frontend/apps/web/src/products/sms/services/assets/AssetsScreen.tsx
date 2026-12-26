/**
 * SERVICES -> ASSETS (the owner, 2026-12-01): every installed machine you may
 * see, in the shared list format -- a filter on the left and New Asset on the
 * right, the topbar's search, a ⋮ per row (Edit, Delete), and an asset opening
 * beside the list at its own address (`assets/<id>`, `AssetPanel`). New Asset
 * and Edit are their own page.
 */

import { useState, type ReactNode } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { asProblem } from "@xpredict/api-client";
import {
  ConfirmDialog,
  ErrorState,
  ListFilter,
  RowMenu,
  TableSkeleton,
  listPageStyles as listStyles,
} from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import { useAccess } from "../../../../shell/access";
import { useListFilter } from "../../../../shared/useListFilter";
import { usePageSearch } from "../../../../stores/pageSearchStore";
import { apiErrorMessage } from "../../../../shared/api/errorMessage";
import { formatDate } from "../../../../shared/format/date";
import type { Asset } from "./api/assets";
import { useAssets, useDeleteAsset } from "./hooks/useAssets";
import { AssetPanel } from "./AssetPanel";
import { ASSET_BY_VISIT, ASSET_STATUS_LABEL, warrantyWord } from "./assetWords";
import { amcCoverLine } from "../amc-plans/amcPlanWords";
import { assetFormPath, assetsPath } from "./assetFormPath";
import styles from "./Assets.module.css";

type Filter =
  | "all"
  | "active"
  | "inactive"
  | "under_amc"
  | "no_amc"
  | "in_warranty"
  | "warranty_ended";

const FILTERS = [
  { value: "all", label: "All assets" },
  { value: "active", label: "Active" },
  { value: "inactive", label: "Inactive" },
  { value: "under_amc", label: "Under AMC" },
  { value: "no_amc", label: "No AMC" },
  { value: "in_warranty", label: "Under warranty" },
  { value: "warranty_ended", label: "Warranty ended" },
] as const;

const FILTER_WORD: Record<Filter, string> = {
  all: "assets",
  active: "active assets",
  inactive: "inactive assets",
  under_amc: "assets under AMC",
  no_amc: "assets with no AMC",
  in_warranty: "assets under warranty",
  warranty_ended: "assets whose warranty has ended",
};

function keeps(asset: Asset, filter: Filter): boolean {
  if (filter === "active") return asset.status === "ACTIVE";
  if (filter === "inactive") return asset.status === "INACTIVE";
  // Under AMC: covered today or by a plan still to start (2026-12-04).
  if (filter === "under_amc") return asset.amc !== null;
  if (filter === "no_amc") return asset.amc === null;
  if (filter === "in_warranty") return asset.in_warranty === true;
  if (filter === "warranty_ended") return asset.in_warranty === false;
  return true;
}

export function AssetsScreen() {
  const { membership } = useShellContext();
  const access = useAccess();
  const canCreate = access.can("sms.asset.create");
  const canUpdate = access.can("sms.asset.update");
  const canDelete = access.can("sms.asset.delete");

  const { data: assets, isPending, isError, error, refetch } = useAssets();
  // The TOPBAR's box searches this page ("Search assets", `NavItem.search`).
  const query = usePageSearch((state) => state.query);
  const [filter, setFilter] = useListFilter<Filter>(FILTERS, "all");
  const [deleting, setDeleting] = useState<Asset | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const remove = useDeleteAsset();

  const { assetId } = useParams<{ assetId: string }>();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const basePath = assetsPath(membership.org_slug);
  const openForm = (id?: string) =>
    void navigate(assetFormPath({ orgSlug: membership.org_slug, assetId: id, back: pathname }));

  // `shown` is the LIST's view (filter, search); `selected` is what the URL
  // says is OPEN, looked up in the FULL list.
  const shown = assets?.filter((asset) => keeps(asset, filter) && matches(asset, query));
  const selected = assetId ? assets?.find((asset) => asset.id === assetId) : undefined;

  const confirmDelete = () => {
    if (!deleting) return;
    const gone = deleting;
    remove.mutate(gone.id, {
      onSuccess: () => {
        setDeleting(null);
        if (gone.id === assetId) void navigate(basePath);
      },
      onError: (err) => {
        setDeleting(null);
        setFailure(apiErrorMessage(err, "The asset was not deleted."));
      },
    });
  };

  /** The ⋮ of a row, and of the open asset's panel. */
  const menu = (asset: Asset) => (
    <RowMenu
      label={`More actions for ${asset.name}`}
      items={[
        {
          label: "Edit",
          disabled: asset.only_by_visit || !canUpdate,
          onSelect: () => openForm(asset.id),
        },
        {
          label: "Delete",
          disabled: asset.only_by_visit || !canDelete,
          onSelect: () => setDeleting(asset),
        },
      ]}
      note={
        !(canUpdate || canDelete)
          ? "You can view assets but not change them."
          : asset.only_by_visit
            ? ASSET_BY_VISIT
            : undefined
      }
    />
  );

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Assets</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter id="assets-filter" value={filter} options={FILTERS} onChange={setFilter} />
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 asset" : `${String(shown.length)} assets`}
          </span>
        )}
        <span className={listStyles.spacer} />
        <button
          type="button"
          className={listStyles.primaryButton}
          aria-disabled={canCreate ? undefined : true}
          title={canCreate ? undefined : "You can view assets but not add them."}
          onClick={() => {
            if (canCreate) openForm();
          }}
        >
          <PlusIcon />
          New Asset
        </button>
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && (
            <TableSkeleton label="assets" columns={[240, 180, 200, 110, 140, 90, 56]} rows={6} />
          )}

          {isError && (
            <ErrorState
              title="Could not load assets"
              code={asProblem(error).code}
              traceId={asProblem(error).trace_id}
              onRetry={() => void refetch()}
            />
          )}

          {shown && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <caption className={listStyles.visuallyHidden}>
                  Assets. Select one to see its details.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Asset</th>
                    <th scope="col">Item</th>
                    <th scope="col">Company / Contact</th>
                    <th scope="col">Installed</th>
                    <th scope="col">Warranty</th>
                    <th scope="col">AMC</th>
                    <th scope="col">Status</th>
                    <th scope="col" className={listStyles.actions}>
                      <span className={listStyles.visuallyHidden}>Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((asset) => (
                    <AssetRow
                      key={asset.id}
                      asset={asset}
                      basePath={basePath}
                      isOpen={asset.id === selected?.id}
                      onSelect={() => void navigate(`${basePath}/${asset.id}`)}
                      menu={menu(asset)}
                    />
                  ))}
                </tbody>
              </table>

              {shown.length === 0 && (
                <p className={listStyles.empty}>
                  {assets && assets.length === 0
                    ? "No assets yet. Add the machines you have installed for your customers."
                    : query.trim()
                      ? `No ${FILTER_WORD[filter]} match “${query.trim()}”.`
                      : `No ${FILTER_WORD[filter]}.`}
                </p>
              )}
            </div>
          )}

          {assetId && assets && !selected && (
            <p className={listStyles.missing} role="status">
              That asset does not exist.{" "}
              <Link to={basePath} className={listStyles.linkButton}>
                Back to all assets
              </Link>
            </p>
          )}
        </div>

        {selected && (
          <div className={listStyles.panelSlot}>
            <AssetPanel
              key={selected.id}
              asset={selected}
              menu={menu(selected)}
              onClose={() => void navigate(basePath)}
            />
          </div>
        )}
      </div>

      <ConfirmDialog
        open={deleting !== null}
        title="Delete asset?"
        message={
          deleting
            ? `${deleting.name}${deleting.serial_number ? ` (${deleting.serial_number})` : ""} will be deleted. This cannot be undone.`
            : ""
        }
        confirmLabel={remove.isPending ? "Deleting…" : "Delete"}
        intent="danger"
        onConfirm={confirmDelete}
        onCancel={() => setDeleting(null)}
      />

      <ConfirmDialog
        open={failure !== null}
        title="Asset not changed"
        message={failure ?? ""}
        confirmLabel="OK"
        intent="primary"
        onConfirm={() => setFailure(null)}
        onCancel={() => setFailure(null)}
      />
    </div>
  );
}

// ---- Row -------------------------------------------------------------------

function AssetRow({
  asset,
  basePath,
  isOpen,
  onSelect,
  menu,
}: {
  asset: Asset;
  basePath: string;
  isOpen: boolean;
  onSelect: () => void;
  menu: ReactNode;
}) {
  const warranty = warrantyWord(asset);
  return (
    <tr className={listStyles.row} data-open={isOpen || undefined} onClick={onSelect}>
      <th scope="row">
        <div className={listStyles.stack}>
          <Link
            to={`${basePath}/${asset.id}`}
            className={listStyles.primary}
            aria-current={isOpen ? "page" : undefined}
            onClick={(event) => event.stopPropagation()}
          >
            {asset.name}
          </Link>
          <span className={listStyles.sub}>{asset.serial_number || "No serial number"}</span>
        </div>
      </th>
      <td>{asset.item.name}</td>
      <td>
        <div className={listStyles.stack}>
          <span>{asset.party_name}</span>
          {asset.customer && asset.contact && (
            <span className={listStyles.sub}>{asset.contact.name}</span>
          )}
        </div>
      </td>
      <td className={styles.nowrap}>{formatDate(asset.installed_on)}</td>
      <td>
        {asset.warranty_expires_on ? (
          <div className={listStyles.stack}>
            <span className={styles.nowrap}>{formatDate(asset.warranty_expires_on)}</span>
            <span className={`${listStyles.sub} ${styles.warranty}`} data-in={String(asset.in_warranty)}>
              {warranty}
            </span>
          </div>
        ) : (
          "—"
        )}
      </td>
      <td>
        {asset.amc ? (
          <div className={listStyles.stack}>
            <span>{asset.amc.plan_type.name}</span>
            <span className={`${listStyles.sub} ${styles.nowrap}`}>{amcCoverLine(asset.amc)}</span>
          </div>
        ) : (
          <span className={listStyles.sub}>No AMC</span>
        )}
      </td>
      <td>
        <span className={styles.status} data-status={asset.status}>
          {ASSET_STATUS_LABEL[asset.status]}
        </span>
      </td>
      <td className={listStyles.actions} onClick={(event) => event.stopPropagation()}>
        {menu}
      </td>
    </tr>
  );
}

/** Case-insensitive, across name, serial number, item, customer, contact and city. */
function matches(asset: Asset, query: string): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  return [
    asset.name,
    asset.serial_number,
    asset.item.name,
    asset.item.item_code,
    asset.customer?.name,
    asset.contact?.name,
    asset.address.city,
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase()
    .includes(needle);
}

function PlusIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
      <path d="M8 3v10M3 8h10" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
    </svg>
  );
}
