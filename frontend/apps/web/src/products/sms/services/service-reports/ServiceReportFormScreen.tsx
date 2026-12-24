/**
 * EDIT A SERVICE REPORT (the owner, 2026-12-08), its own page, while it is a
 * DRAFT:
 *
 *   Findings and remarks   what the technician found and anything to add
 *   Services and parts     what this visit did and used. It starts as the
 *                          appointment's services and the work order's parts;
 *                          the technician ADDS and DELETES lines (an item, a
 *                          quantity, a note -- NO PRICES: it is a record, and
 *                          THE WORK ORDER IS NEVER CHANGED by it, the owner's
 *                          choice)
 *   Photos                 uploaded at once, each with a caption; shown through
 *                          the checked download (`PrivateImage`)
 *
 * Saving changes clears the technician's signature if there was one (the
 * server's rule: a signature vouches for what it saw), and the page says so.
 * Signing is on the report's ⋮, not here.
 */

import { useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeftIcon } from "lucide-react";
import { formPageStyles as page, listPageStyles as listStyles } from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import { useServiceAccess } from "../../../../shared/appContext";
import { apiErrorMessage } from "../../../../shared/api/errorMessage";
import { SearchPicker } from "../../../../shared/components/SearchPicker";
import { TrashIcon } from "../../../dms/sales/components/LineItemsCard";
import lineStyles from "../../../dms/sales/components/QuoteForm.module.css";
import type { ProductPreset } from "../../../dms/sales/api/types";
import type { ServiceReport } from "./api/serviceReports";
import {
  useAddReportPhoto,
  useDeleteReportPhoto,
  useReportItemChoices,
  useServiceReports,
  useUpdateServiceReport,
} from "./hooks/useServiceReports";
import { PrivateImage } from "./PrivateImage";
import { serviceReportBack } from "./serviceReportWords";
import reportStyles from "./ServiceReports.module.css";
import { OwnerField, useOwnerPick } from "../../../../shared/components/OwnerField";

/** A line while it is edited. `key` is the screen's own; `id` the server's, if saved. */
interface LineDraft {
  key: string;
  id?: string;
  product_id: string | null;
  item_name: string;
  line_type: "SERVICE" | "PART" | null;
  quantity: number;
  description: string;
}

let nextKey = 0;
const newKey = () => `line-${String((nextKey += 1))}`;

export function ServiceReportFormScreen() {
  const { membership } = useShellContext();
  const { reportId = "" } = useParams<{ reportId: string }>();
  const [search] = useSearchParams();
  const navigate = useNavigate();
  const back = serviceReportBack(search.get("back"), membership.org_slug, reportId);
  const { data: reports, isPending } = useServiceReports();
  const report = reports?.find((r) => r.id === reportId);

  if (isPending) return <p className={listStyles.missing}>Loading the service report…</p>;
  if (!report) {
    return (
      <p className={listStyles.missing} role="status">
        That service report does not exist.{" "}
        <Link to={back} className={listStyles.linkButton}>
          Go back
        </Link>
      </p>
    );
  }
  return (
    <ReportForm
      key={report.id}
      report={report}
      onDone={() => void navigate(back)}
    />
  );
}

function ReportForm({ report, onDone }: { report: ServiceReport; onDone: () => void }) {
  const owner = useOwnerPick("sms", report?.owner, report?.territory_id);
  const access = useServiceAccess();
  const draft = report.status === "DRAFT";
  const allowed = access.can("dms.service_report.update") && draft;
  const bannerRef = useRef<HTMLParagraphElement>(null);
  const [findings, setFindings] = useState(report.findings);
  const [remarks, setRemarks] = useState(report.remarks);
  const [lines, setLines] = useState<LineDraft[]>(() =>
    report.items.map((line) => ({ ...line, key: newKey() })),
  );
  const [error, setError] = useState("");
  const update = useUpdateServiceReport();

  const setLine = (key: string, change: Partial<LineDraft>) =>
    setLines((current) => current.map((line) => (line.key === key ? { ...line, ...change } : line)));

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (lines.some((line) => !line.product_id && !line.id)) {
      setError("Every line needs an item.");
      return;
    }
    if (lines.some((line) => !Number.isInteger(line.quantity) || line.quantity < 1)) {
      setError("Every line needs a quantity of at least 1.");
      return;
    }
    setError("");
    update.mutate(
      {
        reportId: report.id,
        input: {
      ...owner.body,
          findings: findings.trim(),
          remarks: remarks.trim(),
          items: lines.map((line) => ({
            ...(line.id ? { id: line.id } : {}),
            product_id: line.product_id,
            quantity: line.quantity,
            description: line.description.trim(),
          })),
        },
      },
      {
        onSuccess: onDone,
        onError: (err) => {
          setError(apiErrorMessage(err, "The service report was not saved. Please try again."));
          requestAnimationFrame(() => bannerRef.current?.scrollIntoView({ block: "start" }));
        },
      },
    );
  };

  return (
    <div className={page.page}>
      <header className={page.header}>
        <div className={page.headerRow}>
          <button type="button" className={page.back} onClick={onDone} aria-label="Back">
            <ArrowLeftIcon size={18} aria-hidden="true" />
          </button>
          <div>
            <h1 className={page.title}>{`Edit ${report.sr_no}`}</h1>
            <p className={page.subtitle}>
              {report.appointment.sa_no} · {report.customer.name} · {report.work_order.summary}
            </p>
          </div>
        </div>
      </header>

      <form id="service-report-form" className={page.body} onSubmit={submit} noValidate>
        {!allowed && (
          <p className={page.notice}>
            {draft
              ? "You can view service reports but not edit them."
              : "This service report is signed. Reopen it to change it."}
          </p>
        )}
        {allowed && report.technician_signature && (
          <p className={page.notice}>
            Saving a change clears the technician's signature (and any sign link): they sign
            again for the report as it then stands.
          </p>
        )}
        {error && (
          <p ref={bannerRef} className={page.banner} role="alert">
            {error}
          </p>
        )}

        <section className={page.card} aria-labelledby="sr-card-findings">
          <h2 id="sr-card-findings" className={page.cardTitle}>
            Findings and remarks
          </h2>
          <div className={page.pair}>
            <div className={`${page.field} ${page.fieldWide}`}>
              <label className={page.label} htmlFor="sr-findings">
                Findings
              </label>
              <textarea
                id="sr-findings"
                className={page.textarea}
                rows={4}
                value={findings}
                disabled={!allowed}
                placeholder="What was found on the visit"
                onChange={(e) => setFindings(e.target.value)}
              />
            </div>
            <div className={`${page.field} ${page.fieldWide}`}>
              <label className={page.label} htmlFor="sr-remarks">
                Remarks
              </label>
              <textarea
                id="sr-remarks"
                className={page.textarea}
                rows={2}
                value={remarks}
                disabled={!allowed}
                placeholder="Anything else for the customer"
                onChange={(e) => setRemarks(e.target.value)}
              />
            </div>
          </div>
          <OwnerField
            module="sms"
            id="sr-owner"
            disabled={!allowed}
            value={owner.value}
            onChange={owner.setValue}
            current={report?.owner}
            territoryId={report?.territory_id}
          />
        </section>

        {/* THE WORK ORDER'S LINE TABLE (`LineItemsCard itemsOnly`, 2026-12-09): the same
            card header with "+ Add Item", item with its note below, Type, Qty and the
            trash button -- without prices, which a report does not carry. */}
        <section className={page.card} aria-labelledby="sr-card-lines">
          <div className={page.cardHeader}>
            <h2 id="sr-card-lines" className={page.cardTitle}>
              Services &amp; parts
            </h2>
            <button
              type="button"
              className={page.btnSecondary}
              disabled={!allowed}
              onClick={() =>
                setLines((current) => [
                  ...current,
                  {
                    key: newKey(),
                    product_id: null,
                    item_name: "",
                    line_type: null,
                    quantity: 1,
                    description: "",
                  },
                ])
              }
            >
              + Add Item
            </button>
          </div>
          <p className={page.hint}>
            What this visit did and used. The work order is not changed by these lines. A booked
            service you remove here was not done: when the customer signs, it is taken off the
            visit and the work order waits for another visit to do it.
          </p>
          {lines.length > 0 && (
            <div className={lineStyles.tableWrapper}>
              <table className={lineStyles.itemsTable}>
                <caption className={listStyles.visuallyHidden}>Services &amp; parts</caption>
                <thead>
                  <tr>
                    <th scope="col">Item / Note</th>
                    <th scope="col" style={{ width: "90px" }}>
                      Type
                    </th>
                    <th scope="col" style={{ width: "80px" }}>
                      Qty
                    </th>
                    <th scope="col" style={{ width: "40px" }}>
                      <span className={listStyles.visuallyHidden}>Remove</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {lines.map((line, index) => (
                    <tr key={line.key}>
                      <td>
                        <div style={{ display: "flex", gap: "8px", flexDirection: "column" }}>
                          {line.id && !line.product_id ? (
                            // Copied from an old work order line with no item: kept by name.
                            <span>{line.item_name}</span>
                          ) : (
                            <LineItemPicker
                              line={line}
                              index={index}
                              territory={report?.territory_id}
                              disabled={!allowed}
                              onPick={(item) =>
                                setLine(line.key, {
                                  product_id: item.id,
                                  item_name: item.name,
                                  line_type: item.item_type === "SERVICE" ? "SERVICE" : "PART",
                                })
                              }
                            />
                          )}
                          <input
                            className={lineStyles.input}
                            aria-label={`Note on line ${String(index + 1)}`}
                            placeholder="Note (optional)"
                            value={line.description}
                            disabled={!allowed}
                            onChange={(e) => setLine(line.key, { description: e.target.value })}
                          />
                        </div>
                      </td>
                      <td>
                        <span aria-label={`Type of line ${String(index + 1)}`}>
                          {line.line_type === "PART"
                            ? "Part"
                            : line.line_type === "SERVICE"
                              ? "Service"
                              : "—"}
                        </span>
                      </td>
                      <td>
                        <input
                          type="number"
                          min={1}
                          className={lineStyles.input}
                          aria-label={`Quantity of line ${String(index + 1)}`}
                          value={line.quantity}
                          disabled={!allowed}
                          onChange={(e) => setLine(line.key, { quantity: Number(e.target.value) })}
                        />
                      </td>
                      <td>
                        <button
                          type="button"
                          className={lineStyles.btnIconDanger}
                          aria-label={`Remove line ${String(index + 1)}`}
                          disabled={!allowed}
                          onClick={() =>
                            setLines((current) => current.filter((l) => l.key !== line.key))
                          }
                        >
                          <TrashIcon />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <PhotosCard report={report} allowed={allowed} />
      </form>

      <footer className={page.footer}>
        <button
          type="submit"
          form="service-report-form"
          className={page.btnPrimary}
          disabled={update.isPending || !allowed}
        >
          {update.isPending ? "Saving…" : "Save Service Report"}
        </button>
        <button type="button" className={page.btnSecondary} onClick={onDone} disabled={update.isPending}>
          Cancel
        </button>
      </footer>
    </div>
  );
}

/** One line's item: search the active items as you type. */
function LineItemPicker({
  line,
  index,
  territory,
  disabled,
  onPick,
}: {
  line: LineDraft;
  index: number;
  /** R3: the report's territory -- only items that fit it. */
  territory?: string | null;
  disabled: boolean;
  onPick: (item: ProductPreset) => void;
}) {
  const [typed, setTyped] = useState(line.item_name);
  const { data: items } = useReportItemChoices(line.product_id ? "" : typed, territory);
  return (
    <SearchPicker
      items={items}
      value={typed}
      selectedId={line.product_id}
      onType={setTyped}
      onPick={(item) => {
        setTyped(item.name);
        onPick(item);
      }}
      meta={(item) => (item.item_type === "SERVICE" ? "Service" : "Part")}
      noun={{ one: "item", many: "items" }}
      inputId={`sr-item-${line.key}`}
      ariaLabel={`Item on line ${String(index + 1)}`}
      disabled={disabled}
    />
  );
}

/** Photos are saved as they are added or removed -- not with the form. */
function PhotosCard({ report, allowed }: { report: ServiceReport; allowed: boolean }) {
  const add = useAddReportPhoto();
  const remove = useDeleteReportPhoto();
  const [file, setFile] = useState<File | null>(null);
  const [caption, setCaption] = useState("");
  const [error, setError] = useState("");
  const input = useRef<HTMLInputElement>(null);

  const upload = () => {
    if (!file) {
      setError("Choose the photo to upload.");
      return;
    }
    setError("");
    add.mutate(
      { reportId: report.id, file, caption },
      {
        onSuccess: () => {
          setFile(null);
          setCaption("");
          if (input.current) input.current.value = "";
        },
        onError: (err) => setError(apiErrorMessage(err, "The photo was not added.")),
      },
    );
  };

  return (
    <section className={page.card} aria-labelledby="sr-card-photos">
      <h2 id="sr-card-photos" className={page.cardTitle}>
        Photos
      </h2>
      {report.photos.length === 0 ? (
        <p className={page.hint}>No photos yet.</p>
      ) : (
        <ul className={reportStyles.photoGrid} aria-label="Photos">
          {report.photos.map((photo) => (
            <li key={photo.id}>
              <PrivateImage src={photo.url} alt={photo.caption || "Photo"} className={reportStyles.photo} />
              {photo.caption && <span className={page.hint}>{photo.caption}</span>}
              <button
                type="button"
                className={listStyles.linkButton}
                disabled={!allowed || remove.isPending}
                onClick={() =>
                  remove.mutate(
                    { reportId: report.id, photoId: photo.id },
                    { onError: (err) => setError(apiErrorMessage(err, "The photo was not removed.")) },
                  )
                }
              >
                Remove
              </button>
            </li>
          ))}
        </ul>
      )}
      {allowed && (
        <div className={reportStyles.photoRow}>
          <div className={page.field}>
            <label className={page.label} htmlFor="sr-photo-file">
              Photo
            </label>
            <input
              ref={input}
              id="sr-photo-file"
              type="file"
              accept="image/png,image/jpeg,image/webp"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
          </div>
          <div className={page.field}>
            <label className={page.label} htmlFor="sr-photo-caption">
              Caption
            </label>
            <input
              id="sr-photo-caption"
              className={page.input}
              value={caption}
              placeholder="e.g. Before cleaning"
              onChange={(e) => setCaption(e.target.value)}
            />
          </div>
          <button type="button" className={page.btnSecondary} onClick={upload} disabled={add.isPending}>
            {add.isPending ? "Uploading…" : "Add photo"}
          </button>
        </div>
      )}
      {error && (
        <p className={page.fieldError} role="alert">
          {error}
        </p>
      )}
    </section>
  );
}
