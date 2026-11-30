/**
 * Sales -> CONTACTS (the owner, 2026-11-30: "separate sub-modules, like Zoho"),
 * in the shared list format: every contact you may see -- name, company,
 * email, phone -- New Contact on the right, a ⋮ per row (Edit, Delete), and a
 * contact opening beside the list at its own address (`sales/contacts/<id>`).
 * A contact is attached to a company by picking one in its form, or to none.
 */

import { useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { asProblem } from "@xpredict/api-client";
import {
  ConfirmDialog,
  DetailPanel,
  ErrorState,
  RowMenu,
  TableSkeleton,
  listPageStyles as listStyles,
  recordPanelStyles as panel,
} from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import { useAccess } from "../../../../shell/access";
import { usePageSearch } from "../../../../stores/pageSearchStore";
import { useContacts, useDeleteContact } from "../hooks/useContacts";
import type { ContactRecord } from "../api/contacts";
import { ContactFormDialog } from "../components/ContactFormDialog";
import { apiErrorMessage } from "../../shared/api/errorMessage";
import { formatDate } from "../../shared/format/date";
import styles from "./Sales.module.css";

type Dialog = { mode: "new" } | { mode: "edit"; contact: ContactRecord } | null;

export function ContactsScreen() {
  const { membership } = useShellContext();
  const access = useAccess();
  const canCreate = access.can("dms.contact.create");
  const { data: contacts, isPending, isError, error, refetch } = useContacts();
  const query = usePageSearch((state) => state.query);
  const [dialog, setDialog] = useState<Dialog>(null);
  const [notice, setNotice] = useState<{ title: string; message: string; onConfirm?: () => void } | null>(
    null,
  );
  const deleteContact = useDeleteContact();

  const { contactId } = useParams<{ contactId: string }>();
  const navigate = useNavigate();
  const basePath = `/${membership.org_slug}/dms/sales/contacts`;
  const companiesPath = `/${membership.org_slug}/dms/sales/companies`;

  const shown = contacts?.filter((contact) => matches(contact, query));
  const selected = contactId ? contacts?.find((contact) => contact.id === contactId) : undefined;

  const askDelete = (contact: ContactRecord) =>
    setNotice({
      title: "Delete contact",
      message: `Delete ${contact.name}? Enquiries that also name a company keep it and lose the contact.`,
      onConfirm: () =>
        deleteContact.mutate(contact.id, {
          onSuccess: () => {
            if (contact.id === selected?.id) void navigate(basePath);
          },
          onError: (err) =>
            setNotice({ title: "Not deleted", message: apiErrorMessage(err, "Failed to delete.") }),
        }),
    });

  const menu = (contact: ContactRecord) => (
    <RowMenu
      label={`More actions for ${contact.name}`}
      items={[
        {
          label: "Edit",
          disabled: !access.can("dms.contact.update"),
          onSelect: () => setDialog({ mode: "edit", contact }),
        },
        {
          label: "Delete",
          danger: true,
          disabled: !access.can("dms.contact.delete"),
          onSelect: () => askDelete(contact),
        },
      ]}
    />
  );

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Contacts</h1>
      </div>

      <div className={listStyles.toolbar}>
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 contact" : `${String(shown.length)} contacts`}
          </span>
        )}
        <span className={listStyles.spacer} />
        <button
          type="button"
          className={listStyles.primaryButton}
          aria-disabled={canCreate ? undefined : true}
          title={canCreate ? undefined : "You can view contacts but not add them."}
          onClick={() => {
            if (canCreate) setDialog({ mode: "new" });
          }}
        >
          <PlusIcon />
          New Contact
        </button>
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && <TableSkeleton label="contacts" columns={[200, 200, 220, 140, 56]} rows={5} />}
          {isError && (
            <ErrorState
              title="Could not load contacts"
              code={asProblem(error).code}
              traceId={asProblem(error).trace_id}
              onRetry={() => void refetch()}
            />
          )}
          {shown && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <caption className={listStyles.visuallyHidden}>
                  Contacts. Select one to see their details.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Name</th>
                    <th scope="col">Company</th>
                    <th scope="col">Email</th>
                    <th scope="col">Phone</th>
                    <th scope="col" className={listStyles.actions}>
                      <span className={listStyles.visuallyHidden}>Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((contact) => {
                    const isOpen = contact.id === selected?.id;
                    return (
                      <tr
                        key={contact.id}
                        className={listStyles.row}
                        data-open={isOpen || undefined}
                        onClick={() => void navigate(`${basePath}/${contact.id}`)}
                      >
                        <th scope="row">
                          <Link
                            to={`${basePath}/${contact.id}`}
                            className={listStyles.primary}
                            aria-current={isOpen ? "page" : undefined}
                            onClick={(event) => event.stopPropagation()}
                          >
                            {contact.name}
                          </Link>
                        </th>
                        <td>{contact.company?.name ?? <span className={listStyles.none}>—</span>}</td>
                        <td>{contact.email || "—"}</td>
                        <td className={styles.nowrap}>{contact.phone || "—"}</td>
                        <td className={listStyles.actions} onClick={(event) => event.stopPropagation()}>
                          {menu(contact)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              {shown.length === 0 && (
                <p className={listStyles.empty}>
                  {contacts && contacts.length === 0
                    ? "No contacts yet. Add one here, then attach it to a company."
                    : `No contacts match “${query.trim()}”.`}
                </p>
              )}
            </div>
          )}
          {contactId && contacts && !selected && (
            <p className={listStyles.missing} role="status">
              That contact does not exist.{" "}
              <Link to={basePath} className={listStyles.linkButton}>
                Back to all contacts
              </Link>
            </p>
          )}
        </div>

        {selected && (
          <div className={listStyles.panelSlot}>
            <DetailPanel
              key={selected.id}
              label={selected.name}
              onClose={() => void navigate(basePath)}
              header={
                <>
                  <div className={panel.heading}>
                    <h2 className={panel.name}>{selected.name}</h2>
                    <p className={panel.description}>{selected.company?.name ?? "No company"}</p>
                  </div>
                  {menu(selected)}
                </>
              }
            >
              <div className={panel.panel}>
                <div className={panel.scroll}>
                  <dl className={styles.details}>
                    <Fact label="Company">
                      {selected.company ? (
                        <Link to={`${companiesPath}/${selected.company.id}`}>{selected.company.name}</Link>
                      ) : null}
                    </Fact>
                    <Fact label="Phone">{selected.phone}</Fact>
                    <Fact label="Email" wide>
                      {selected.email}
                    </Fact>
                    <Fact label="Enquiries">{selected.enquiry_count}</Fact>
                    <Fact label="Added">{formatDate(selected.created_at)}</Fact>
                  </dl>
                </div>
              </div>
            </DetailPanel>
          </div>
        )}
      </div>

      {dialog && (
        <ContactFormDialog
          existing={dialog.mode === "edit" ? dialog.contact : undefined}
          onClose={() => setDialog(null)}
          onSaved={(saved) => {
            setDialog(null);
            if (dialog.mode === "new") void navigate(`${basePath}/${saved.id}`);
          }}
        />
      )}
      <ConfirmDialog
        open={notice !== null}
        title={notice?.title ?? ""}
        message={notice?.message ?? ""}
        intent={notice?.onConfirm ? "danger" : "primary"}
        confirmLabel={notice?.onConfirm ? "Delete" : "OK"}
        onConfirm={() => {
          notice?.onConfirm?.();
          setNotice(null);
        }}
        onCancel={() => setNotice(null)}
      />
    </div>
  );
}

function Fact({ label, wide, children }: { label: string; wide?: boolean; children: ReactNode }) {
  const empty = children === null || children === undefined || children === "";
  return (
    <div className={wide ? styles.wide : undefined}>
      <dt>{label}</dt>
      <dd>{empty ? "—" : children}</dd>
    </div>
  );
}

function matches(contact: ContactRecord, query: string): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  return [contact.name, contact.company?.name, contact.email, contact.phone]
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
