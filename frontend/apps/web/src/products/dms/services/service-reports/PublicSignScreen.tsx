/**
 * THE CUSTOMER SIGNS A SERVICE REPORT BY LINK (step 4, the owner, 2026-12-09):
 * `/sign/<slug>/<token>`, outside the signed-in app -- the customer has no
 * account. Laid out like the report itself (who, the visit, services & parts,
 * findings, photos, the technician's signature), then the customer's name and
 * signature and one button. Signing locks the report and completes the visit.
 *
 * A link that no longer works -- unknown, expired, replaced, already signed --
 * gets one sentence and never says which (the server answers all four with the
 * same 404). Signed here, the page thanks them and offers nothing more.
 */

import { useState, type FormEvent } from "react";
import { useParams } from "react-router-dom";
import { asProblem } from "@xpredict/api-client";

import { SignaturePad } from "../../site-services/components/SignaturePad";
import { apiErrorMessage } from "../../shared/api/errorMessage";
import { formatDate, formatDateTime } from "../../shared/format/date";
import type { PublicReport } from "./api/publicSign";
import { usePublicReport, usePublicSign } from "./hooks/usePublicSign";
import styles from "./PublicSignScreen.module.css";

export default function PublicSignScreen() {
  const { orgSlug = "", token = "" } = useParams<{ orgSlug: string; token: string }>();
  const report = usePublicReport(orgSlug, token);
  const [signedBy, setSignedBy] = useState<string | null>(null);

  if (signedBy !== null) {
    return (
      <Frame>
        <div className={styles.message} role="status">
          <h1 className={styles.messageTitle}>Signed. Thank you, {signedBy}.</h1>
          <p>The service report is complete. You can close this page.</p>
        </div>
      </Frame>
    );
  }
  if (report.isPending) {
    return (
      <Frame>
        <p className={styles.message} role="status">
          Loading the service report…
        </p>
      </Frame>
    );
  }
  if (report.isError) {
    const gone = asProblem(report.error).status === 404;
    return (
      <Frame>
        <div className={styles.message} role="alert">
          <h1 className={styles.messageTitle}>
            {gone ? "This link is no longer valid" : "The service report could not be opened"}
          </h1>
          <p>
            {gone
              ? "It may have expired, been replaced by a newer link, or already been signed. Ask for a new link if you still need to sign."
              : "Please try again in a moment."}
          </p>
        </div>
      </Frame>
    );
  }
  return (
    <Frame>
      <ReportView r={report.data} />
      <SignForm orgSlug={orgSlug} token={token} onSigned={setSignedBy} />
    </Frame>
  );
}

function Frame({ children }: { children: React.ReactNode }) {
  return (
    <main className={styles.page}>
      <div className={styles.sheet}>{children}</div>
    </main>
  );
}

function addressLine(address: PublicReport["visit"]["address"]): string {
  return [address.street1, address.street2, address.city, address.state, address.zip_code, address.country]
    .filter(Boolean)
    .join(", ");
}

function ReportView({ r }: { r: PublicReport }) {
  const v = r.visit;
  return (
    <>
      <header className={styles.header}>
        <p className={styles.org}>{r.organisation}</p>
        <h1 className={styles.title}>Service Report {r.sr_no}</h1>
        <p className={styles.muted}>Please read the report and sign at the bottom.</p>
      </header>

      <section className={styles.section} aria-labelledby="ps-visit">
        <h2 id="ps-visit" className={styles.sectionTitle}>
          The visit
        </h2>
        <dl className={styles.facts}>
          <dt>Customer</dt>
          <dd>{v.customer}</dd>
          <dt>Date</dt>
          <dd>{formatDate(v.date)}</dd>
          <dt>Technician</dt>
          <dd>{v.technician || "—"}</dd>
          {v.summary && (
            <>
              <dt>Job</dt>
              <dd>{v.summary}</dd>
            </>
          )}
          {v.assets.length > 0 && (
            <>
              <dt>Assets</dt>
              <dd>{v.assets.join(", ")}</dd>
            </>
          )}
          {addressLine(v.address) && (
            <>
              <dt>Address</dt>
              <dd>{addressLine(v.address)}</dd>
            </>
          )}
        </dl>
      </section>

      <section className={styles.section} aria-labelledby="ps-lines">
        <h2 id="ps-lines" className={styles.sectionTitle}>
          Services &amp; parts
        </h2>
        <table className={styles.lines}>
          <thead>
            <tr>
              <th scope="col">Item</th>
              <th scope="col">Type</th>
              <th scope="col" className={styles.qty}>
                Qty
              </th>
            </tr>
          </thead>
          <tbody>
            {r.items.map((line, index) => (
              <tr key={`${line.item_name}-${String(index)}`}>
                <td>
                  {line.item_name}
                  {line.description && <span className={styles.note}>{line.description}</span>}
                </td>
                <td>{line.line_type === "PART" ? "Part" : "Service"}</td>
                <td className={styles.qty}>{line.quantity}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      {(r.findings || r.remarks) && (
        <section className={styles.section} aria-labelledby="ps-findings">
          <h2 id="ps-findings" className={styles.sectionTitle}>
            Findings and remarks
          </h2>
          {r.findings && <p className={styles.text}>{r.findings}</p>}
          {r.remarks && <p className={styles.text}>{r.remarks}</p>}
        </section>
      )}

      {r.photos.length > 0 && (
        <section className={styles.section} aria-labelledby="ps-photos">
          <h2 id="ps-photos" className={styles.sectionTitle}>
            Photos
          </h2>
          <div className={styles.photos}>
            {r.photos.map((photo) => (
              <figure key={photo.url} className={styles.photo}>
                <img src={photo.url} alt={photo.caption || "Photo from the visit"} />
                {photo.caption && <figcaption>{photo.caption}</figcaption>}
              </figure>
            ))}
          </div>
        </section>
      )}

      <section className={styles.section} aria-labelledby="ps-tech">
        <h2 id="ps-tech" className={styles.sectionTitle}>
          Technician's signature
        </h2>
        {r.technician_signature ? (
          <>
            <img
              className={styles.signature}
              src={r.technician_signature.url}
              alt="The technician's signature"
            />
            <p className={styles.muted}>
              {[v.technician, formatDateTime(r.technician_signature.signed_at)].filter(Boolean).join(" · ")}
            </p>
          </>
        ) : (
          <p className={styles.muted}>Not signed</p>
        )}
      </section>
    </>
  );
}

function SignForm({
  orgSlug,
  token,
  onSigned,
}: {
  orgSlug: string;
  token: string;
  onSigned: (name: string) => void;
}) {
  const [name, setName] = useState("");
  const [signature, setSignature] = useState("");
  const [error, setError] = useState<string | null>(null);
  const sign = usePublicSign(orgSlug, token);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!name.trim()) return setError("Please enter your name.");
    if (!signature) return setError("Please sign in the box.");
    setError(null);
    sign.mutate(
      { customer_name: name.trim(), signature },
      {
        onSuccess: () => onSigned(name.trim()),
        onError: (e) =>
          setError(
            asProblem(e).status === 404
              ? "This link is no longer valid. Ask for a new link if you still need to sign."
              : apiErrorMessage(e, "The report could not be signed. Please try again."),
          ),
      },
    );
  };

  return (
    <form className={styles.signForm} onSubmit={submit} noValidate aria-labelledby="ps-sign">
      <h2 id="ps-sign" className={styles.sectionTitle}>
        Your signature
      </h2>
      <p className={styles.muted}>
        By signing you confirm the work in this report. The report is then locked.
      </p>
      <label className={styles.label} htmlFor="ps-name">
        Your name
      </label>
      <input
        id="ps-name"
        className={styles.input}
        autoComplete="name"
        value={name}
        onChange={(e) => setName(e.target.value)}
      />
      <SignaturePad
        label="Your signature"
        value={signature}
        onChange={(value: string) => setSignature(value ?? "")}
      />
      {error && (
        <p role="alert" className={styles.error}>
          {error}
        </p>
      )}
      <button type="submit" className={styles.button} disabled={sign.isPending}>
        {sign.isPending ? "Signing…" : "Sign the report"}
      </button>
    </form>
  );
}
