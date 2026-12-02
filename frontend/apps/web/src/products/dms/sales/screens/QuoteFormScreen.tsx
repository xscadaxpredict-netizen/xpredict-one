/**
 * Sales -> New Quote / Edit Quote, ON ITS OWN PAGE (the owner, 2026-11-26: a
 * big form is a page, as New Role and New Territory). Opened from Enquiries,
 * and Quotations through `quoteFormPath()`; returns to
 * the page it came from (`back`).
 *
 *   sales/quotations/new?enquiry=…&types=…&back=…
 *   sales/quotations/<quoteId>/edit?back=…
 *
 * Editing needs the quote's enquiry; the address names only the quote, so it
 * is found in the enquiries list -- or, for a quote made with no enquiry
 * (2026-12-02), in that list. The form itself is `QuoteForm`.
 */

import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { listPageStyles as listStyles } from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import { useEnquiries, useQuotesWithoutEnquiry } from "../hooks/useEnquiries";
import { QuoteForm } from "../components/QuoteForm";
import { readQuoteTypes, safeBack } from "../quoteFormPath";

export function QuoteFormScreen() {
  const { membership } = useShellContext();
  const { quoteId } = useParams<{ quoteId: string }>();
  const [search] = useSearchParams();
  const navigate = useNavigate();
  const { data: enquiries, isPending } = useEnquiries();
  const { data: looseQuotes, isPending: loosePending } = useQuotesWithoutEnquiry();

  const back = safeBack(search.get("back"), membership.org_slug);
  const goBack = () => void navigate(back);

  // Editing: whose quote is it? The form needs the enquiry to find it.
  const owner = quoteId ? enquiries?.find((enq) => enq.quotes.some((q) => q.id === quoteId)) : undefined;
  const loose = quoteId ? looseQuotes?.find((q) => q.id === quoteId) : undefined;

  if (quoteId && (isPending || loosePending)) {
    return <p className={listStyles.missing}>Loading the quotation…</p>;
  }

  if (quoteId && enquiries && !owner && !loose) {
    return (
      <p className={listStyles.missing} role="status">
        That quotation no longer exists.{" "}
        <Link to={back} className={listStyles.linkButton}>
          Go back
        </Link>
      </p>
    );
  }

  // ONLY A DRAFT IS EDITED (2026-11-30): a sent quote is revised instead, so
  // an old Edit link to one says so rather than opening a form that cannot save.
  const editing = owner?.quotes.find((q) => q.id === quoteId) ?? loose;
  if (editing && editing.status !== "DRAFT") {
    return (
      <p className={listStyles.missing} role="status">
        {editing.quote_no} is {editing.status.toLowerCase()}, so it is not edited.{" "}
        {editing.status === "SENT" || editing.status === "REJECTED"
          ? "Revise it from Quotations to change it. "
          : ""}
        <Link to={back} className={listStyles.linkButton}>
          Go back
        </Link>
      </p>
    );
  }

  return (
    <QuoteForm
      // A fresh form per quote (and per new-quote target), never one carried over.
      key={quoteId ?? `new-${search.toString()}`}
      onClose={goBack}
      enquiryId={owner?.id ?? search.get("enquiry") ?? undefined}
      existingQuoteId={quoteId}
      allowedTypes={readQuoteTypes(search.get("types"))}
    />
  );
}
