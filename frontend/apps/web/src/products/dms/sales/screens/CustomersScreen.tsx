/**
 * Sales -> COMPANIES (was Customers; the owner, 2026-11-30: Companies and
 * Contacts are separate sub-modules, like Zoho), in the shared list format: every customer you may see, New Customer
 * on the right, a ⋮ per row, and a customer opening beside the list at its own
 * address (`sales/customers/<id>`, `CustomerPanel`).
 *
 * The owner's choices: NO FILTER (the topbar's search narrows the list); the
 * table is Name, Territory, Contact, Phone, Email -- ONE ROW PER COMPANY, and
 * Territory tells apart two companies of one name filed in two territories (a
 * name is unique per territory only; the owner kept that, 2026-11-30); New
 * Customer and Edit are a white dialog
 * (`CustomerFormDialog`); no delete yet. Customers made by an enquiry naming
 * somebody new are listed here too.
 */

import { useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { asProblem } from "@xpredict/api-client";
import { ErrorState, RowMenu, TableSkeleton, listPageStyles as listStyles } from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import { useAccess } from "../../../../shell/access";
import { usePageSearch } from "../../../../stores/pageSearchStore";
import { useCustomerDirectory } from "../hooks/useCustomerDirectory";
import type { CustomerRecord } from "../api/customers";
import { CustomerPanel } from "../components/CustomerPanel";
import { CustomerFormDialog } from "../components/CustomerFormDialog";
import { firstContact } from "../components/salesWords";
import styles from "./Sales.module.css";

/** Which dialog is open: none, New Customer, or Edit of one customer. */
type Dialog = { mode: "new" } | { mode: "edit"; customer: CustomerRecord } | null;

export function CustomersScreen() {
  const { membership } = useShellContext();
  const access = useAccess();
  const canCreate = access.can("dms.customer.create");
  const canUpdate = access.can("dms.customer.update");

  const { data: customers, isPending, isError, error, refetch } = useCustomerDirectory();
  // The TOPBAR's box searches this page ("Search customers", `NavItem.search`).
  const query = usePageSearch((state) => state.query);
  const [dialog, setDialog] = useState<Dialog>(null);

  const { customerId } = useParams<{ customerId: string }>();
  const navigate = useNavigate();
  const basePath = `/${membership.org_slug}/dms/sales/companies`;

  /*
   * `shown` is the LIST's view (the search); `selected` is what the URL says
   * is OPEN, looked up in the FULL list -- a search is no reason to close the
   * customer somebody is reading.
   */
  const shown = customers?.filter((customer) => matches(customer, query));
  const selected = customerId ? customers?.find((customer) => customer.id === customerId) : undefined;

  /** The ⋮ of a row, and of the open customer's panel. */
  const menu = (customer: CustomerRecord) => (
    <RowMenu
      label={`More actions for ${customer.name}`}
      items={[
        {
          label: "Edit",
          disabled: !canUpdate,
          onSelect: () => setDialog({ mode: "edit", customer }),
        },
      ]}
      note={canUpdate ? undefined : "You can view companies but not edit them."}
    />
  );

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Companies</h1>
      </div>

      <div className={listStyles.toolbar}>
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 company" : `${String(shown.length)} companies`}
          </span>
        )}
        <span className={listStyles.spacer} />
        <button
          type="button"
          className={listStyles.primaryButton}
          // Greyed, not disabled: it stays focusable and says why (the list format).
          aria-disabled={canCreate ? undefined : true}
          onClick={() => {
            if (canCreate) setDialog({ mode: "new" });
          }}
          title={canCreate ? undefined : "You can view companies but not add them."}
        >
          <PlusIcon />
          New Company
        </button>
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && <TableSkeleton label="companies" columns={[220, 160, 180, 140, 220, 56]} rows={5} />}

          {isError && (
            <ErrorState
              title="Could not load companies"
              code={asProblem(error).code}
              traceId={asProblem(error).trace_id}
              onRetry={() => void refetch()}
            />
          )}

          {shown && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <caption className={listStyles.visuallyHidden}>
                  Companies. Select one to see its details and contacts.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Name</th>
                    <th scope="col">Territory</th>
                    <th scope="col">Contact</th>
                    <th scope="col">Phone</th>
                    <th scope="col">Email</th>
                    <th scope="col" className={listStyles.actions}>
                      <span className={listStyles.visuallyHidden}>Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((customer) => (
                    <CustomerRow
                      key={customer.id}
                      customer={customer}
                      basePath={basePath}
                      isOpen={customer.id === selected?.id}
                      onSelect={() => void navigate(`${basePath}/${customer.id}`)}
                      menu={menu(customer)}
                    />
                  ))}
                </tbody>
              </table>

              {shown.length === 0 && (
                <p className={listStyles.empty}>
                  {customers && customers.length === 0
                    ? "No companies yet. Add one here, or they are added when an enquiry names a new one."
                    : `No companies match “${query.trim()}”.`}
                </p>
              )}
            </div>
          )}

          {/* An address naming a customer not in the list: a stale link, or
              one out of reach. Said, not silently dropped. */}
          {customerId && customers && !selected && (
            <p className={listStyles.missing} role="status">
              That company does not exist.{" "}
              <Link to={basePath} className={listStyles.linkButton}>
                Back to all companies
              </Link>
            </p>
          )}
        </div>

        {selected && (
          <div className={listStyles.panelSlot}>
            <CustomerPanel
              key={selected.id}
              customer={selected}
              menu={menu(selected)}
              onClose={() => void navigate(basePath)}
            />
          </div>
        )}
      </div>

      {dialog && (
        <CustomerFormDialog
          existing={dialog.mode === "edit" ? dialog.customer : undefined}
          onClose={() => setDialog(null)}
          onSaved={(saved) => {
            setDialog(null);
            // A new customer opens beside the list.
            if (dialog.mode === "new") void navigate(`${basePath}/${saved.id}`);
          }}
        />
      )}
    </div>
  );
}

// ---- Row -------------------------------------------------------------------

function CustomerRow({
  customer,
  basePath,
  isOpen,
  onSelect,
  menu,
}: {
  customer: CustomerRecord;
  basePath: string;
  isOpen: boolean;
  onSelect: () => void;
  menu: ReactNode;
}) {
  return (
    <tr className={listStyles.row} data-open={isOpen || undefined} onClick={onSelect}>
      <th scope="row">
        <Link
          to={`${basePath}/${customer.id}`}
          className={listStyles.primary}
          aria-current={isOpen ? "page" : undefined}
          onClick={(event) => event.stopPropagation()}
        >
          {customer.name}
        </Link>
      </th>
      <td>{customer.territory_name || "—"}</td>
      <td>{firstContact(customer)?.name || "—"}</td>
      <td className={styles.nowrap}>{firstContact(customer)?.phone || "—"}</td>
      <td>{customer.email || "—"}</td>
      {/* Stops clicks from the ⋮ and its dialog reaching the row and opening it. */}
      <td className={listStyles.actions} onClick={(event) => event.stopPropagation()}>
        {menu}
      </td>
    </tr>
  );
}

// ---- Helpers ----------------------------------------------------------------

/** Case-insensitive, across what the row shows. */
function matches(customer: CustomerRecord, query: string): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  return [
    customer.name,
    customer.territory_name,
    ...customer.contacts.flatMap((c) => [c.name, c.phone]),
    customer.email,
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
