/**
 * Sales -> Enquiries -> NEW ENQUIRY / EDIT ENQUIRY, ON ITS OWN PAGE (the owner,
 * 2026-11-27; was a dialog): the big-form format (`formPageStyles`) -- a back
 * arrow and the title, white cards (Customer, Enquiry, Agent / referral, and
 * Initial follow-up while creating), Save / Cancel at the bottom.
 *
 *   sales/enquiries/new?back=…
 *   sales/enquiries/<enquiryId>/edit?back=…
 *
 * THE CUSTOMER AND ITS CONTACT PERSON ARE PICKED, NOT TYPED (the owner,
 * 2026-11-27; Zoho Inventory's Customer since 2026-12-01): both are
 * search-and-pick fields (`SearchPicker`). A customer nobody has is offered as
 * "+ Add new customer", opening New Customer AS A DIALOG with the name filled in
 * (2026-12-02; was the page); saving it picks that customer here. Contact
 * persons live inside their customer, so they are added there, not here; a
 * person picked alone brings their customer. The picked customer's details
 * show read only.
 *
 * A saved new enquiry opens beside the Enquiries list; an edit goes back to
 * where it came from. A refused save stays on the page and says why at the top.
 */

import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeftIcon } from "lucide-react";
import { formPageStyles as page, listPageStyles as listStyles } from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import { useAccess } from "../../../../shell/access";
import { useCreateEnquiry, useCustomers, useEnquiries, useUpdateEnquiry } from "../hooks/useEnquiries";
import { CustomerPicker } from "../components/CustomerPicker";
import { SearchPicker } from "../../../../shared/components/SearchPicker";
import { CustomerFormDialog } from "../components/CustomerFormDialog";
import { useContactPicker } from "../hooks/useContacts";
import type { ContactChoice } from "../api/contacts";
import { formatAddress } from "../components/salesWords";
import type { Customer, Enquiry, NewEnquiry } from "../api/types";
import { enquiryBack } from "../enquiryFormPath";
import { apiErrorMessage } from "../../../../shared/api/errorMessage";
import styles from "./Sales.module.css";
import { OwnerField, useOwnerPick } from "../../../../shared/components/OwnerField";

/** What the page edits besides the customer. */
interface Fields {
  remarks: string;
  followup_remarks: string;
  followup_next_date: string;
  agent_name: string;
  lead_fee: number;
}

const EMPTY: Fields = {
  remarks: "",
  followup_remarks: "",
  followup_next_date: "",
  agent_name: "",
  lead_fee: 0,
};

function fieldsOf(enquiry: Enquiry): Fields {
  return {
    ...EMPTY,
    remarks: enquiry.remarks,
    agent_name: enquiry.agent_name || "",
    lead_fee: enquiry.lead_fee ? Number(enquiry.lead_fee) : 0,
  };
}

export function EnquiryFormScreen() {
  const { membership } = useShellContext();
  const { enquiryId } = useParams<{ enquiryId: string }>();
  const [search] = useSearchParams();
  const navigate = useNavigate();
  const back = enquiryBack(search.get("back"), membership.org_slug);
  const list = `/${membership.org_slug}/dms/sales/enquiries`;

  const { data: enquiries, isPending } = useEnquiries();
  const existing = enquiryId ? enquiries?.find((enq) => enq.id === enquiryId) : undefined;

  if (enquiryId && isPending) {
    return <p className={listStyles.missing}>Loading the enquiry…</p>;
  }
  if (enquiryId && !existing) {
    return (
      <p className={listStyles.missing} role="status">
        That enquiry no longer exists.{" "}
        <Link to={back} className={listStyles.linkButton}>
          Go back
        </Link>
      </p>
    );
  }

  return (
    <EnquiryForm
      // A fresh form per enquiry, never one carried over.
      key={enquiryId ?? "new"}
      existing={existing}
      onCancel={() => void navigate(back)}
      onSaved={(saved) =>
        // A new enquiry opens beside the list; an edit returns where it came from.
        void navigate(existing ? back : `${list}/${saved.id}`)
      }
    />
  );
}

function EnquiryForm({
  existing,
  onCancel,
  onSaved,
}: {
  existing: Enquiry | undefined;
  onCancel: () => void;
  onSaved: (saved: Enquiry) => void;
}) {
  const owner = useOwnerPick("sales", existing?.owner, existing?.territory_id);
  const access = useAccess();
  const canAddCustomer = access.can("dms.customer.create");
  // A WON ENQUIRY KEEPS ITS COMPANY (2026-11-27): its order reads it through
  // the enquiry. The server refuses a change too (409 customer_locked).
  const customerLocked = existing?.status === "CLOSED";
  const [fields, setFields] = useState<Fields>(existing ? fieldsOf(existing) : EMPTY);
  // The picked customer, and what is typed in the picker while searching.
  const [customer, setCustomer] = useState<Customer | null>(existing?.customer ?? null);
  const [typed, setTyped] = useState(existing?.customer?.name ?? "");
  // THE CONTACT PERSON (2026-12-01): one of the customer's people; with none picked, anybody's.
  const [contactId, setContactId] = useState<string>(existing?.contact_id ?? "");
  // What is typed in the contact picker; the picked contact's name once picked.
  const [contactTyped, setContactTyped] = useState(
    existing?.contact_id ? (existing.contact?.name ?? "") : "",
  );
  const { data: allContacts } = useContactPicker();
  // "+ Add new customer" opens New Customer as a DIALOG (2026-12-02) with what was
  // typed; null while closed. The customer it makes is picked once the list has it.
  const [newCustomerName, setNewCustomerName] = useState<string | null>(null);
  const [returnedCustomerId, setReturnedCustomerId] = useState<string | null>(null);
  const [customerError, setCustomerError] = useState<string | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const bannerRef = useRef<HTMLParagraphElement>(null);
  const { data: customers, isFetching: customersRefreshing } = useCustomers();
  const createEnquiry = useCreateEnquiry();
  const updateEnquiry = useUpdateEnquiry();
  const saving = createEnquiry.isPending || updateEnquiry.isPending;

  const set = <K extends keyof Fields>(field: K, value: Fields[K]) =>
    setFields((prev) => ({ ...prev, [field]: value }));

  /** Choose the contact (or none): its id and the name shown in its field. */
  const chooseContact = (id: string, name: string) => {
    setContactId(id);
    setContactTyped(name);
    if (id) setCustomerError(null);
  };

  /** Pick a company; a contact not attached to it is cleared (or kept, when given). */
  const pick = (picked: Customer, keep?: { id: string; name: string }) => {
    if (keep) chooseContact(keep.id, keep.name);
    else if (picked.id !== customer?.id) chooseContact("", "");
    setCustomer(picked);
    setTyped(picked.name);
    setCustomerError(null);
  };

  useEffect(() => {
    if (!returnedCustomerId || !customers) return;
    const made = customers.find((c) => c.id === returnedCustomerId);
    // The list shown first may be the cached one, from before the customer was
    // made: wait for the refreshed list rather than give up on it.
    if (!made && customersRefreshing) return;
    if (made) pick(made);
    setReturnedCustomerId(null);
    // Once per returned id: `pick` changes on every render.
  }, [returnedCustomerId, customers, customersRefreshing]);

  /** Typing searches; an exact name picks that customer, anything else un-picks. */
  const handleType = (value: string) => {
    setTyped(value);
    const match = customers?.find((c) => c.name.trim().toLowerCase() === value.trim().toLowerCase());
    if (match?.id !== customer?.id) chooseContact("", "");
    setCustomer(match ?? null);
    if (match) setCustomerError(null);
  };

  // THE CONTACT PERSON'S CHOICES: the picked customer's people, else everybody's
  // (picking a person brings their customer).
  const contactChoices: ContactChoice[] = customer
    ? customer.contacts.map((c) => ({
        id: c.id,
        name: c.name,
        email: c.email,
        phone: c.phone,
        customer: { id: customer.id, name: customer.name },
      }))
    : (allContacts ?? []);

  /** Typing searches; one contact of exactly that name picks it, anything else un-picks. */
  const handleContactType = (value: string) => {
    const named = contactChoices.filter((c) => c.name.trim().toLowerCase() === value.trim().toLowerCase());
    const only = named.length === 1 ? named[0] : undefined;
    setContactTyped(value);
    setContactId(only?.id ?? "");
    if (only) setCustomerError(null);
  };

  /** A contact person brings their customer when another (or none) is picked. */
  const pickContact = (picked: ContactChoice) => {
    const theirs = customers?.find((c) => c.id === picked.customer.id);
    if (theirs && theirs.id !== customer?.id) pick(theirs, picked);
    else chooseContact(picked.id, picked.name);
  };

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    setFailure(null);
    // AN ENQUIRY IS FOR A CUSTOMER (2026-12-01).
    if (!customer) {
      setCustomerError("Choose the customer this enquiry is for.");
      return;
    }
    const onError = (err: unknown) => {
      setFailure(
        apiErrorMessage(err, existing ? "Failed to update enquiry." : "Failed to create enquiry."),
      );
      // The banner is at the top of a page that scrolls: bring it into view.
      requestAnimationFrame(() => bannerRef.current?.scrollIntoView({ block: "start" }));
    };
    if (existing) {
      updateEnquiry.mutate(
        {
          enquiryId: existing.id,
          body: {
            ...owner.body,
            customer_id: customer.id,
            contact_id: contactId || null,
            remarks: fields.remarks,
            agent_name: fields.agent_name,
            lead_fee: fields.lead_fee,
          },
        },
        { onSuccess: onSaved, onError },
      );
    } else {
      const body: NewEnquiry = {
      ...owner.body,
        customer_id: customer.id,
        contact_id: contactId || null,
        remarks: fields.remarks,
        followup_remarks: fields.followup_remarks,
        followup_next_date: fields.followup_next_date || null,
        agent_name: fields.agent_name,
        lead_fee: fields.lead_fee,
      };
      createEnquiry.mutate(body, { onSuccess: onSaved, onError });
    }
  };

  return (
    <div className={page.page}>
      <header className={page.header}>
        <div className={page.headerRow}>
          <button type="button" className={page.back} onClick={onCancel} aria-label="Back">
            <ArrowLeftIcon size={18} aria-hidden="true" />
          </button>
          <div>
            <h1 className={page.title}>{existing ? "Edit Enquiry" : "New Enquiry"}</h1>
            <p className={page.subtitle}>
              {existing ? existing.customer_name : "A company's or a person's enquiry, and its first follow-up"}
            </p>
          </div>
        </div>
      </header>

      <form id="enquiry-form" className={page.body} onSubmit={handleSubmit}>
        {failure && (
          <p ref={bannerRef} className={page.banner} role="alert">
            {failure}
          </p>
        )}

        <section className={page.card} aria-labelledby="enq-card-customer">
          <h2 id="enq-card-customer" className={page.cardTitle}>
            Company and contact
          </h2>
          <div className={page.pair}>
            {/* THE ENQUIRY NUMBER is the server's (ENQ/<code>/<FY>/<NNNN>): read
                only when editing, left out while creating (2026-11-26). */}
            {existing?.enquiry_no && (
              <div className={`${page.field} ${page.fieldWide}`}>
                <label className={page.label} htmlFor="enq-number">
                  Enquiry Number
                </label>
                <input id="enq-number" className={page.input} value={existing.enquiry_no} readOnly />
              </div>
            )}
            <div className={`${page.field} ${page.fieldWide}`}>
              <label className={page.label} htmlFor="enq-customer">
                Customer<span className={page.required}>*</span>
              </label>
              <CustomerPicker
                customers={customers}
                value={typed}
                selectedId={customer?.id ?? null}
                onType={handleType}
                onPick={pick}
                onAddNew={canAddCustomer ? (name) => setNewCustomerName(name) : undefined}
                disabled={customerLocked}
              />
              {customerLocked && (
                <p className={page.hint}>
                  This enquiry has a confirmed order, so its customer cannot change. Void the order
                  first.
                </p>
              )}
              {customerError && (
                <p className={page.fieldError} role="alert">
                  {customerError}
                </p>
              )}
            </div>
          </div>

          {/* THE CONTACT PERSON: the customer's people when one is picked, anybody's
              otherwise -- picking a person brings their customer (2026-12-01). */}
          <div className={page.field}>
            <label className={page.label} htmlFor="enq-contact">
              Contact person
            </label>
            <SearchPicker
              items={contactChoices}
              value={contactTyped}
              selectedId={contactId || null}
              onType={handleContactType}
              onPick={pickContact}
              meta={(c) =>
                [c.phone, c.email, customer ? "" : c.customer.name].filter(Boolean).join(" · ")
              }
              searchText={(c) => [c.phone, c.email, c.customer.name].filter(Boolean).join(" ")}
              noun={{ one: "contact person", many: "contact persons" }}
              inputId="enq-contact"
              emptyHint={
                customer
                  ? customer.contacts.length === 0
                    ? "No contact persons yet: add them on the customer."
                    : "None picked: the customer's primary contact is shown."
                  : undefined
              }
            />
          </div>
          {customer && (
            <dl className={styles.details} aria-label="Customer details">
              <Fact label="Email">{customer.email}</Fact>
              <Fact label="Billing address" wide>
                {formatAddress(customer.billing_address)}
              </Fact>
            </dl>
          )}
          <OwnerField
            module="sales"
            id="enquiry-owner"
            value={owner.value}
            onChange={owner.setValue}
            current={existing?.owner}
            territoryId={existing?.territory_id}
          />
        </section>

        <section className={page.card} aria-labelledby="enq-card-enquiry">
          <h2 id="enq-card-enquiry" className={page.cardTitle}>
            Enquiry
          </h2>
          <div className={page.field}>
            <label className={page.label} htmlFor="enq-remarks">
              Enquiry Remarks
              <span className={page.required}>*</span>
            </label>
            <textarea
              id="enq-remarks"
              required
              rows={4}
              className={page.textarea}
              placeholder="What is the customer looking for?"
              value={fields.remarks}
              onChange={(event) => set("remarks", event.target.value)}
            />
          </div>
        </section>

        <section className={page.card} aria-labelledby="enq-card-agent">
          <h2 id="enq-card-agent" className={page.cardTitle}>
            Agent / Referral (Optional)
          </h2>
          <div className={page.pair}>
            <div className={page.field}>
              <label className={page.label} htmlFor="enq-agent-name">
                Agent / Referrer Name
              </label>
              <input
                id="enq-agent-name"
                type="text"
                className={page.input}
                placeholder="e.g. Rajesh Kumar"
                value={fields.agent_name}
                onChange={(event) => set("agent_name", event.target.value)}
              />
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="enq-lead-fee">
                Lead Sourcing Fee (₹)
              </label>
              <input
                id="enq-lead-fee"
                type="number"
                min="0"
                step="100"
                className={page.input}
                placeholder="0"
                value={fields.lead_fee || ""}
                onChange={(event) => set("lead_fee", Number(event.target.value) || 0)}
              />
            </div>
          </div>
        </section>

        {!existing && (
          <section className={page.card} aria-labelledby="enq-card-followup">
            <h2 id="enq-card-followup" className={page.cardTitle}>
              Initial Follow-up
            </h2>
            <div className={page.pair}>
              <div className={`${page.field} ${page.fieldWide}`}>
                <label className={page.label} htmlFor="enq-fu-remarks">
                  Follow-up Remarks
                </label>
                <textarea
                  id="enq-fu-remarks"
                  rows={3}
                  className={page.textarea}
                  placeholder="E.g. Send pricing quote next week."
                  value={fields.followup_remarks}
                  onChange={(event) => set("followup_remarks", event.target.value)}
                />
              </div>
              <div className={page.field}>
                <label className={page.label} htmlFor="enq-fu-date">
                  Next Follow-up Date
                </label>
                <input
                  id="enq-fu-date"
                  type="date"
                  className={page.input}
                  value={fields.followup_next_date}
                  onChange={(event) => set("followup_next_date", event.target.value)}
                />
              </div>
            </div>
          </section>
        )}
      </form>

      <footer className={page.footer}>
        <button type="submit" form="enquiry-form" className={page.btnPrimary} disabled={saving}>
          {saving ? "Saving…" : existing ? "Update Enquiry" : "Save Enquiry"}
        </button>
        <button type="button" className={page.btnSecondary} onClick={onCancel} disabled={saving}>
          Cancel
        </button>
      </footer>

      <CustomerFormDialog
        initialName={newCustomerName}
        onClose={() => setNewCustomerName(null)}
        onSaved={(saved) => {
          setNewCustomerName(null);
          setReturnedCustomerId(saved.id);
        }}
      />
    </div>
  );
}

function Fact({ label, wide, children }: { label: string; wide?: boolean; children: string }) {
  return (
    <div className={wide ? styles.wide : undefined}>
      <dt>{label}</dt>
      <dd>{children || "—"}</dd>
    </div>
  );
}
