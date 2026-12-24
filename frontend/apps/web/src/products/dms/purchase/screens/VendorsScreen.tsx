import { useState } from "react";
import { Stars } from "../../../../shared/components/Stars";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { PlusIcon } from "lucide-react";
import { asProblem } from "@xpredict/api-client";
import {
  ErrorState,
  ListFilter,
  RowMenu,
  TableSkeleton,
  listPageStyles as listStyles,
} from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import { dmsAccess, isOpenAppRoute } from "../../../../shared/appContext";
import { usePageSearch } from "../../../../stores/pageSearchStore";
import { apiErrorMessage } from "../../../../shared/api/errorMessage";
import type { Vendor, VendorStatus } from "../api/types";
import { useSetVendorStatus, useVendors } from "../hooks/usePurchase";
import { VendorPanel, VendorStatusBadge } from "../components/VendorPanel";
import { MADE_BY, appName, useCreatedIn } from "../../../../shared/createdIn";
import styles from "../../sales/screens/Sales.module.css";

type Filter = "all" | VendorStatus;

const FILTERS = [
  { value: "all", label: "All vendors" },
  { value: "ACTIVE", label: "Active" },
  { value: "INACTIVE", label: "Inactive" },
] as const;

function readFilter(value: string | null): Filter {
  return FILTERS.find((f) => f.value === value)?.value ?? "all";
}

export function VendorsScreen({
  basePath: customBasePath,
  ordersPath: customOrdersPath,
}: {
  basePath?: string;
  ordersPath?: string;
} = {}) {
  const { membership } = useShellContext();
  const access = dmsAccess(membership);
  const { data: vendors, isPending, isError, error, refetch } = useVendors();
  const setStatus = useSetVendorStatus();
  const query = usePageSearch((state) => state.query);
  const [search] = useSearchParams();
  const [filter, setFilter] = useState<Filter>(readFilter(search.get("status")));
  const [actionError, setActionError] = useState("");

  const { vendorId } = useParams<{ vendorId: string }>();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const basePath = customBasePath ?? `/${membership.org_slug}/dms/purchase/vendors`;
  const ordersPath = customOrdersPath ?? `/${membership.org_slug}/dms/purchase/orders`;
  const canCreate = isOpenAppRoute(pathname) || access.can("dms.order.create");

  const createdIn = useCreatedIn(vendors, MADE_BY.vendors);
  const shown = vendors?.filter(
    (v) => (filter === "all" || v.status === filter) && matches(v, query),
  );
  const selected = vendorId ? vendors?.find((v) => v.id === vendorId) : undefined;

  const toggleStatus = (vendor: Vendor) => {
    setActionError("");
    const next: VendorStatus = vendor.status === "ACTIVE" ? "INACTIVE" : "ACTIVE";
    setStatus.mutate(
      { id: vendor.id, status: next },
      { onError: (err) => setActionError(apiErrorMessage(err, "Could not update vendor status.")) },
    );
  };

  const menu = (vendor: Vendor) => (
    <RowMenu
      label={`More actions for ${vendor.name}`}
      items={[
        {
          label: "Create Purchase Order",
          disabled: !canCreate || vendor.status !== "ACTIVE",
          onSelect: () =>
            void navigate(
              `${ordersPath}/new?vendor=${vendor.id}&back=${encodeURIComponent(pathname)}`,
            ),
        },
        {
          label: "Edit",
          disabled: !access.can("dms.order.update"),
          onSelect: () =>
            void navigate(`${basePath}/${vendor.id}/edit?back=${encodeURIComponent(pathname)}`),
        },
        {
          label: vendor.status === "ACTIVE" ? "Mark Inactive" : "Mark Active",
          disabled: !access.can("dms.order.update"),
          onSelect: () => toggleStatus(vendor),
        },
      ]}
    />
  );

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Vendors</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter id="vendors-filter" value={filter} options={FILTERS} onChange={setFilter} />
        {createdIn.filter}
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 vendor" : `${String(shown.length)} vendors`}
          </span>
        )}
        <span className={listStyles.spacer} />
        <button
          type="button"
          className={listStyles.primaryButton}
          aria-disabled={canCreate ? undefined : true}
          onClick={() => {
            if (canCreate) void navigate(`${basePath}/new?back=${encodeURIComponent(pathname)}`);
          }}
        >
          <PlusIcon />
          New Vendor
        </button>
      </div>

      {actionError && (
        <p className={listStyles.missing} role="alert">
          {actionError}
        </p>
      )}

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && (
            <TableSkeleton label="vendors" columns={[220, 140, 140, 120, 96, 56]} rows={6} />
          )}

          {isError && (
            <ErrorState
              title="Couldn't load vendors"
              code={asProblem(error).code}
              traceId={asProblem(error).trace_id}
              onRetry={() => void refetch()}
            />
          )}

          {shown && shown.length === 0 && (
            <div className={listStyles.empty}>
              <h2>{query ? "No matching vendors" : "No vendors yet"}</h2>
              <p>
                {query
                  ? `Nothing matched "${query}".`
                  : "Add a supplier to start raising purchase orders."}
              </p>
            </div>
          )}

          {shown && shown.length > 0 && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <caption className={listStyles.visuallyHidden}>
                  Every vendor. Select one to see its details, contacts and purchase orders.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Vendor</th>
                    <th scope="col">GSTIN</th>
                    <th scope="col">Source of Supply</th>
                    <th scope="col">Phone</th>
                    {createdIn.shown && <th scope="col">Created in</th>}
                    <th scope="col">Status</th>
                    <th scope="col" className={listStyles.actions}>
                      <span className={listStyles.visuallyHidden}>Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((vendor) => {
                    const isOpen = vendor.id === selected?.id;
                    return (
                      <tr
                        key={vendor.id}
                        className={listStyles.row}
                        data-open={isOpen || undefined}
                        onClick={() => void navigate(`${basePath}/${vendor.id}`)}
                      >
                        <th scope="row">
                          <div className={listStyles.stack}>
                            <Link
                              to={`${basePath}/${vendor.id}`}
                              className={`${listStyles.primary} ${styles.nowrap}`}
                              aria-current={isOpen ? "page" : undefined}
                              onClick={(event) => event.stopPropagation()}
                            >
                              {vendor.name}
                            </Link>
                            {vendor.company_name && vendor.company_name !== vendor.name && (
                              <span className={`${listStyles.sub} ${styles.nowrap}`}>
                                {vendor.company_name}
                              </span>
                            )}
                            {vendor.rating_count !== undefined && (
                              <span className={listStyles.sub}>
                                <Stars value={vendor.rating} count={vendor.rating_count} size={12} />
                              </span>
                            )}
                          </div>
                        </th>
                        <td className={styles.nowrap}>{vendor.gstin || "—"}</td>
                        <td>{vendor.source_of_supply || "—"}</td>
                        <td className={styles.nowrap}>{vendor.mobile || vendor.work_phone || "—"}</td>
                        {createdIn.shown && (
                          <td className={styles.nowrap}>{appName(vendor.source_app)}</td>
                        )}
                        <td>
                          <VendorStatusBadge status={vendor.status} />
                        </td>
                        <td
                          className={listStyles.actions}
                          onClick={(event) => event.stopPropagation()}
                        >
                          {menu(vendor)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {selected && (
          <div className={listStyles.panelSlot}>
            <VendorPanel
              key={selected.id}
              vendor={selected}
              menu={menu(selected)}
              onClose={() => void navigate(basePath)}
              onOpenOrder={(poId) => void navigate(`${ordersPath}/${poId}`)}
            />
          </div>
        )}
      </div>
    </div>
  );
}

function matches(v: Vendor, rawQuery: string): boolean {
  const q = rawQuery.trim().toLowerCase();
  if (!q) return true;
  return [v.name, v.company_name, v.gstin, v.email, v.mobile, v.source_of_supply].some((part) =>
    part?.toLowerCase().includes(q),
  );
}
