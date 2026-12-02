/**
 * Sales -> Customers -> NEW CUSTOMER / EDIT CUSTOMER, ON ITS OWN PAGE (the
 * owner, 2026-12-01: "I don't want a dialog", from Zoho Inventory's screens).
 * Labels on the left, as Zoho's:
 *
 *   always shown     Customer Type, Primary Contact (salutation, first name, last
 *                    name), Company Name, DISPLAY NAME (required; it follows the
 *                    company or the person until somebody types it), Email
 *                    Address, Phone (work phone, mobile)
 *   Other Details    GST treatment, GSTIN (for a registered or SEZ customer),
 *                    place of supply, PAN, payment terms, website
 *   Address          billing and shipping, each with attention and phone;
 *                    "Copy billing address"
 *   Contact Persons  the whole list; one is the primary (the one above)
 *
 * Left out until decided: customer language, currency (INR), portal access,
 * documents, custom fields, reporting tags, remarks, the GST-portal prefill.
 *
 * One display name per territory: a taken name comes back as 409
 * `customer_name_taken` and is shown on that field. Editing changes the
 * customer only -- enquiries, quotes and orders keep what they were written
 * with, and documents keep the payment terms they were made with.
 *
 *   sales/customers/new?back=…[&name=…][&pick=1]
 *   sales/customers/<customerId>/edit?back=…
 */

import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { listPageStyles as listStyles } from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import { useCustomerDirectory } from "../hooks/useCustomerDirectory";
import { CustomerForm } from "../components/CustomerForm";
import { customerBack, customersPath, withPickedCustomer } from "../customerFormPath";

export function CustomerFormScreen() {
  const { membership } = useShellContext();
  const { customerId } = useParams<{ customerId: string }>();
  const [search] = useSearchParams();
  const navigate = useNavigate();
  const back = customerBack(search.get("back"), membership.org_slug);
  const list = customersPath(membership.org_slug);
  const pickAfter = search.get("pick") === "1";
  const { data: customers, isPending } = useCustomerDirectory();
  const existing = customerId ? customers?.find((c) => c.id === customerId) : undefined;

  if (customerId && isPending) return <p className={listStyles.missing}>Loading the customer…</p>;
  if (customerId && !existing) {
    return (
      <p className={listStyles.missing} role="status">
        That customer does not exist.{" "}
        <Link to={back} className={listStyles.linkButton}>
          Go back
        </Link>
      </p>
    );
  }

  return (
    <CustomerForm
      key={customerId ?? "new"}
      existing={existing}
      initialName={search.get("name") ?? ""}
      onCancel={() => void navigate(back)}
      onSaved={(saved) => {
        // Asked for by the enquiry form: back there, with the customer picked.
        if (pickAfter) void navigate(withPickedCustomer(back, saved.id));
        // An edit goes back where it came from; a new one opens beside the list.
        else void navigate(existing ? back : `${list}/${saved.id}`);
      }}
    />
  );
}
