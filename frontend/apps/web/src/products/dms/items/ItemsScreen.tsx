/**
 * DMS -> ITEMS (the owner, 2026-11-27): one master list of what DMS sells and
 * buys -- each item with Sales and/or Purchase information, as in Zoho -- in
 * the shared list
 * format: a filter on the left and New Item on the right, the topbar's search,
 * a ⋮ per row, and an item opening beside the list at its own address
 * (`items/<id>`, `ItemPanel`). New Item and Edit are their own page.
 *
 * There is no delete: an item used in quotes is marked inactive, which keeps
 * it off new quote lines.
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

import { useShellContext } from "../../../shell/context";
import { dmsAccess, isOpenAppRoute } from "../../../shared/appContext";
import { usePageSearch } from "../../../stores/pageSearchStore";
import type { Item } from "./api/items";
import { useItems, useSetItemActive } from "./hooks/useItems";
import { ItemPanel } from "./ItemPanel";
import { ITEM_TYPE_LABEL, isLowStock, quantity, rupees } from "./itemWords";
import { itemFormPath } from "./itemFormPath";
import { apiErrorMessage } from "../../../shared/api/errorMessage";
import styles from "./Items.module.css";

type Filter =
  | "all"
  | "active"
  | "inactive"
  | "sellable"
  | "purchasable"
  | "tracked"
  | "low"
  | "GOODS"
  | "SERVICE";

const FILTERS = [
  { value: "all", label: "All items" },
  { value: "active", label: "Active" },
  { value: "inactive", label: "Inactive" },
  { value: "sellable", label: "Sellable" },
  { value: "purchasable", label: "Purchasable" },
  { value: "tracked", label: "Stock tracked" },
  { value: "low", label: "Low stock" },
  { value: "GOODS", label: "Goods" },
  { value: "SERVICE", label: "Services" },
] as const;

const FILTER_WORD: Record<Filter, string> = {
  all: "items",
  active: "active items",
  inactive: "inactive items",
  sellable: "sellable items",
  purchasable: "purchasable items",
  tracked: "items with stock tracked",
  low: "items low on stock",
  GOODS: "goods",
  SERVICE: "services",
};

function keeps(item: Item, filter: Filter): boolean {
  if (filter === "active") return item.is_active;
  if (filter === "inactive") return !item.is_active;
  if (filter === "sellable") return Boolean(item.is_sellable);
  if (filter === "purchasable") return Boolean(item.is_purchasable);
  if (filter === "tracked") return item.track_inventory;
  if (filter === "low") return isLowStock(item);
  if (filter === "GOODS" || filter === "SERVICE")
    return item.item_type === filter;
  return true;
}

export function ItemsScreen({
  basePath: customBasePath,
}: {
  basePath?: string;
} = {}) {
  const { membership } = useShellContext();
  const { itemId } = useParams<{ itemId: string }>();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const sms = isOpenAppRoute(pathname);
  const access = dmsAccess(membership);
  const canCreate = sms || access.can("dms.item.create");
  const canUpdate = sms || access.can("dms.item.update");
  const canDeactivate = sms || access.can("dms.item.deactivate");

  const { data: items, isPending, isError, error, refetch } = useItems();
  // The TOPBAR's box searches this page ("Search items", `NavItem.search`).
  const query = usePageSearch((state) => state.query);
  const [filter, setFilter] = useState<Filter>("all");
  const [failure, setFailure] = useState<string | null>(null);
  const setActive = useSetItemActive();

  const basePath = customBasePath ?? `/${membership.org_slug}/dms/items`;
  const openForm = (id?: string) => {
    if (customBasePath) {
      const formUrl = id
        ? `${basePath}/${id}/edit?back=${encodeURIComponent(pathname)}`
        : `${basePath}/new?back=${encodeURIComponent(pathname)}`;
      void navigate(formUrl);
      return;
    }
    void navigate(
      itemFormPath({
        orgSlug: membership.org_slug,
        itemId: id,
        back: pathname,
      }),
    );
  };

  /*
   * `shown` is the LIST's view (filter, search); `selected` is what the URL
   * says is OPEN, looked up in the FULL list.
   */
  const shown = items?.filter(
    (item) => keeps(item, filter) && matches(item, query),
  );
  const selected = itemId
    ? items?.find((item) => item.id === itemId)
    : undefined;

  const toggleActive = (item: Item) =>
    setActive.mutate(
      { itemId: item.id, active: !item.is_active },
      {
        onError: (err) =>
          setFailure(apiErrorMessage(err, "The item was not changed.")),
      },
    );

  /** The ⋮ of a row, and of the open item's panel. */
  const menu = (item: Item) => (
    <RowMenu
      label={`More actions for ${item.name}`}
      items={[
        {
          label: "Edit",
          disabled: !canUpdate,
          onSelect: () => openForm(item.id),
        },
        {
          label: item.is_active ? "Mark inactive" : "Mark active",
          disabled: !canDeactivate,
          onSelect: () => toggleActive(item),
        },
      ]}
      note={
        canUpdate || canDeactivate
          ? undefined
          : "You can view items but not change them."
      }
    />
  );

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Items</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter
          id="items-filter"
          value={filter}
          options={FILTERS}
          onChange={setFilter}
        />
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 item" : `${String(shown.length)} items`}
          </span>
        )}
        <span className={listStyles.spacer} />
        <button
          type="button"
          className={listStyles.primaryButton}
          aria-disabled={canCreate ? undefined : true}
          title={canCreate ? undefined : "You can view items but not add them."}
          onClick={() => {
            if (canCreate) openForm();
          }}
        >
          <PlusIcon />
          New Item
        </button>
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && (
            <TableSkeleton
              label="items"
              columns={[260, 90, 70, 120, 120, 110, 90, 56]}
              rows={6}
            />
          )}

          {isError && (
            <ErrorState
              title="Could not load items"
              code={asProblem(error).code}
              traceId={asProblem(error).trace_id}
              onRetry={() => void refetch()}
            />
          )}

          {shown && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <caption className={listStyles.visuallyHidden}>
                  Items. Select one to see its details.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Item</th>
                    <th scope="col">Type</th>
                    <th scope="col">Unit</th>
                    <th scope="col" className={styles.numeric}>
                      Selling price
                    </th>
                    <th scope="col" className={styles.numeric}>
                      Cost price
                    </th>
                    <th scope="col" className={styles.numeric}>
                      Stock on hand
                    </th>
                    <th scope="col">Status</th>
                    <th scope="col" className={listStyles.actions}>
                      <span className={listStyles.visuallyHidden}>Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((item) => (
                    <ItemRow
                      key={item.id}
                      item={item}
                      basePath={basePath}
                      isOpen={item.id === selected?.id}
                      onSelect={() => void navigate(`${basePath}/${item.id}`)}
                      menu={menu(item)}
                    />
                  ))}
                </tbody>
              </table>

              {shown.length === 0 && (
                <p className={listStyles.empty}>
                  {items && items.length === 0
                    ? "No items yet. Add what you sell and what you buy."
                    : query.trim()
                      ? `No ${FILTER_WORD[filter]} match “${query.trim()}”.`
                      : `No ${FILTER_WORD[filter]}.`}
                </p>
              )}
            </div>
          )}

          {itemId && items && !selected && (
            <p className={listStyles.missing} role="status">
              That item does not exist.{" "}
              <Link to={basePath} className={listStyles.linkButton}>
                Back to all items
              </Link>
            </p>
          )}
        </div>

        {selected && (
          <div className={listStyles.panelSlot}>
            <ItemPanel
              key={selected.id}
              item={selected}
              menu={menu(selected)}
              onClose={() => void navigate(basePath)}
            />
          </div>
        )}
      </div>

      <ConfirmDialog
        open={failure !== null}
        title="Item not changed"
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

function ItemRow({
  item,
  basePath,
  isOpen,
  onSelect,
  menu,
}: {
  item: Item;
  basePath: string;
  isOpen: boolean;
  onSelect: () => void;
  menu: ReactNode;
}) {
  const name = item.name;
  return (
    <tr
      className={listStyles.row}
      data-open={isOpen || undefined}
      onClick={onSelect}
    >
      <th scope="row">
        <div className={listStyles.stack}>
          <Link
            to={`${basePath}/${item.id}`}
            className={listStyles.primary}
            aria-current={isOpen ? "page" : undefined}
            onClick={(event) => event.stopPropagation()}
          >
            {name}
          </Link>
          <span className={listStyles.sub}>{item.item_code || "No code"}</span>
        </div>
      </th>
      <td>{ITEM_TYPE_LABEL[item.item_type]}</td>
      <td>{item.unit || "—"}</td>
      {/* A price only for the side it is on (sales / purchase information). */}
      <td className={styles.numeric}>
        {item.is_sellable ? (
          <div className={listStyles.stack}>
            <span>{rupees(item.base_price)}</span>
            <span className={listStyles.sub}>GST {Number(item.gst_rate)}%</span>
          </div>
        ) : (
          "—"
        )}
      </td>
      <td className={styles.numeric}>
        {item.is_purchasable &&
        item.cost_price !== null &&
        item.cost_price !== undefined
          ? rupees(item.cost_price)
          : "—"}
      </td>
      {/* Stock only for a tracked item; "Low stock" at or below its reorder point. */}
      <td className={styles.numeric}>
        {item.track_inventory && item.stock_on_hand !== null ? (
          <div className={listStyles.stack}>
            <span>{quantity(item.stock_on_hand)}</span>
            {isLowStock(item) && (
              <span className={styles.lowStock}>Low stock</span>
            )}
          </div>
        ) : (
          "—"
        )}
      </td>
      <td>
        <span className={styles.status} data-active={String(item.is_active)}>
          {item.is_active ? "Active" : "Inactive"}
        </span>
      </td>
      <td
        className={listStyles.actions}
        onClick={(event) => event.stopPropagation()}
      >
        {menu}
      </td>
    </tr>
  );
}

/** Case-insensitive, across name, code, HSN/SAC and both descriptions. */
function matches(item: Item, query: string): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  return [
    item.name,
    item.item_code,
    item.hsn,
    item.sales_description,
    item.purchase_description,
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase()
    .includes(needle);
}

function PlusIcon() {
  return (
    <svg
      width="16"
      height="16"
      viewBox="0 0 16 16"
      aria-hidden="true"
      focusable="false"
    >
      <path
        d="M8 3v10M3 8h10"
        stroke="currentColor"
        strokeWidth="1.75"
        strokeLinecap="round"
      />
    </svg>
  );
}
