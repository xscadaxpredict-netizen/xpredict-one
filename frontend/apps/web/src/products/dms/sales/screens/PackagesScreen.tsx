import { useEffect, useState } from "react";
import { dmsAccess } from "../../../../shared/appContext";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { asProblem } from "@xpredict/api-client";
import {
  ErrorState,
  ListFilter,
  RowMenu,
  TableSkeleton,
  listPageStyles as listStyles,
} from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import { usePageSearch } from "../../../../stores/pageSearchStore";
import { usePackages } from "../hooks/usePackages";
import { PackagePanel, PackageStatusBadge } from "../components/PackagePanel";
import { PackageDocument } from "../components/PackageDocument";
import { VoidPackageDialog } from "../components/PackageActionDialogs";
import { longDate } from "../components/salesWords";
import type { PackageRecord } from "../api/types";
import styles from "./Sales.module.css";

type Filter = "all" | "PACKED" | "VOID";

const FILTERS = [
  { value: "all", label: "All packages" },
  { value: "PACKED", label: "Packed" },
  { value: "VOID", label: "Void" },
] as const;

const FILTER_WORD: Record<Filter, string> = {
  all: "",
  PACKED: "packed ",
  VOID: "void ",
};

function readFilter(value: string | null): Filter {
  return FILTERS.find((f) => f.value === value)?.value ?? "all";
}

export function PackagesScreen({
  basePath: customBasePath,
}: {
  basePath?: string;
} = {}) {
  const { membership } = useShellContext();
  const access = dmsAccess(membership);
  const { data: packages, isPending, isError, error, refetch } = usePackages();
  const query = usePageSearch((state) => state.query);
  const [search, setSearch] = useSearchParams();
  const [filter, setFilter] = useState<Filter>(readFilter(search.get("status")));

  const { packageId } = useParams<{ packageId: string }>();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const basePath = customBasePath ?? `/${membership.org_slug}/inventory/logistics/packages`;
  const canCreate = access.can("dms.order.confirm");

  const [printing, setPrinting] = useState<PackageRecord | null>(null);
  const [voiding, setVoiding] = useState<PackageRecord | null>(null);

  const shown = packages?.filter(
    (p) => (filter === "all" || p.status === filter) && matches(p, query),
  );
  const selected = packageId ? packages?.find((p) => p.id === packageId) : undefined;

  useEffect(() => {
    if (selected && search.get("print") === "1") {
      setPrinting(selected);
      const next = new URLSearchParams(search);
      next.delete("print");
      setSearch(next, { replace: true });
    }
  }, [selected, search, setSearch]);

  const menu = (pkg: PackageRecord) => (
    <RowMenu
      label={`More actions for ${pkg.package_no}`}
      items={[
        { label: "View / print slip", onSelect: () => setPrinting(pkg) },
        ...(pkg.status === "PACKED"
          ? [
              {
                label: "Void",
                danger: true,
                disabled: !canCreate,
                onSelect: () => setVoiding(pkg),
              },
            ]
          : []),
      ]}
    />
  );

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Packaging</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter id="packages-filter" value={filter} options={FILTERS} onChange={setFilter} />
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 package" : `${String(shown.length)} packages`}
          </span>
        )}
        <span className={listStyles.spacer} />
        <button
          type="button"
          className={listStyles.primaryButton}
          aria-disabled={canCreate ? undefined : true}
          title={canCreate ? undefined : "You can view packages but not create them."}
          onClick={() => {
            if (canCreate) void navigate(`${basePath}/new?back=${encodeURIComponent(pathname)}`);
          }}
        >
          <PlusIcon />
          New Package
        </button>
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && (
            <TableSkeleton label="packages" columns={[180, 220, 120, 110, 96, 56]} rows={5} />
          )}

          {isError && (
            <ErrorState
              title="Could not load packages"
              code={asProblem(error).code}
              traceId={asProblem(error).trace_id}
              onRetry={() => void refetch()}
            />
          )}

          {shown && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <caption className={listStyles.visuallyHidden}>
                  Every package slip. Select one to see its details and items.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Package #</th>
                    <th scope="col">Customer</th>
                    <th scope="col" className={styles.numericHead}>
                      Qty Packed
                    </th>
                    <th scope="col">Date</th>
                    <th scope="col">Status</th>
                    <th scope="col" className={listStyles.actions}>
                      <span className={listStyles.visuallyHidden}>Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((pkg) => {
                    const isOpen = pkg.id === selected?.id;
                    return (
                      <tr
                        key={pkg.id}
                        className={listStyles.row}
                        data-open={isOpen || undefined}
                        onClick={() => void navigate(`${basePath}/${pkg.id}`)}
                      >
                        <th scope="row">
                          <div className={listStyles.stack}>
                            <Link
                              to={`${basePath}/${pkg.id}`}
                              className={`${listStyles.primary} ${styles.nowrap}`}
                              aria-current={isOpen ? "page" : undefined}
                              onClick={(event) => event.stopPropagation()}
                            >
                              {pkg.package_no}
                            </Link>
                            <span className={`${listStyles.sub} ${styles.nowrap}`}>
                              {pkg.order_no}
                            </span>
                          </div>
                        </th>
                        <td>
                          <div className={listStyles.stack}>
                            <span>{pkg.customer_name}</span>
                            <span className={`${listStyles.sub} ${styles.nowrap}`}>
                              {pkg.items.length === 1
                                ? "1 item"
                                : `${String(pkg.items.length)} items`}
                            </span>
                          </div>
                        </td>
                        <td className={styles.numericCell}>
                          <span className={styles.amount}>{pkg.total_quantity}</span>
                        </td>
                        <td className={styles.nowrap}>{longDate(pkg.package_date)}</td>
                        <td>
                          <PackageStatusBadge pkg={pkg} />
                        </td>
                        <td
                          className={listStyles.actions}
                          onClick={(event) => event.stopPropagation()}
                        >
                          {menu(pkg)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>

              {shown.length === 0 && (
                <p className={listStyles.empty}>
                  {packages && packages.length === 0
                    ? "No packages yet. Create one from a sales order, or with New Package."
                    : query.trim()
                      ? `No ${FILTER_WORD[filter]}packages match “${query.trim()}”.`
                      : `No ${FILTER_WORD[filter]}packages.`}
                </p>
              )}
            </div>
          )}

          {packageId && packages && !selected && (
            <p className={listStyles.missing} role="status">
              That package no longer exists.{" "}
              <Link to={basePath} className={listStyles.linkButton}>
                Back to all packages
              </Link>
            </p>
          )}
        </div>

        {selected && (
          <div className={listStyles.panelSlot}>
            <PackagePanel
              key={selected.id}
              pkg={selected}
              menu={menu(selected)}
              onClose={() => void navigate(basePath)}
            />
          </div>
        )}
      </div>

      <PackageDocument pkg={printing} onClose={() => setPrinting(null)} />
      <VoidPackageDialog pkg={voiding} onClose={() => setVoiding(null)} />
    </div>
  );
}

function matches(pkg: PackageRecord, query: string): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  return [pkg.package_no, pkg.order_no, pkg.customer_name]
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
