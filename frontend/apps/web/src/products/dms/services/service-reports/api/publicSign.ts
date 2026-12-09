/**
 * THE CUSTOMER'S SIGN LINK (step 4, the owner, 2026-12-09): the report a link
 * opens and the customer's signature, for somebody signed in as NOBODY.
 *
 *   GET  /api/v1/orgs/<slug>/dms/site-services/public/appointment-report/<token>/
 *   POST /api/v1/orgs/<slug>/dms/site-services/public/appointment-report/<token>/sign/
 *
 * The slug picks the organisation's database (the owner's choice: no separate
 * register of links); THE TOKEN IS THE CREDENTIAL -- single use, seven days. An
 * unknown, expired, replaced or used link is one 404, never why. Photos and the
 * technician's signature come through the link's own download, so a plain
 * `<img src>` shows them with no sign-in.
 *
 * `public: true`: there is no session to refresh, and a 401 must not send a
 * customer to the sign-in page.
 */

import { request } from "@xpredict/api-client";

export interface PublicReportLine {
  item_name: string;
  line_type: "SERVICE" | "PART";
  quantity: number;
  description: string;
}

export interface PublicReport {
  sr_no: string;
  organisation: string;
  visit: {
    customer: string;
    summary: string;
    date: string;
    assets: string[];
    address: Record<"street1" | "street2" | "city" | "state" | "zip_code" | "country", string>;
    technician: string;
  };
  findings: string;
  remarks: string;
  items: PublicReportLine[];
  photos: { caption: string; url: string }[];
  technician_signature: { url: string; signed_at: string } | null;
  sign_token_expires_at: string;
}

function base(orgSlug: string, token: string): string {
  return `/api/v1/orgs/${encodeURIComponent(orgSlug)}/dms/site-services/public/appointment-report/${encodeURIComponent(token)}`;
}

export function fetchPublicReport(orgSlug: string, token: string): Promise<PublicReport> {
  return request<PublicReport>(`${base(orgSlug, token)}/`, { public: true });
}

export function signPublicReport(
  orgSlug: string,
  token: string,
  body: { customer_name: string; signature: string },
): Promise<{ sr_no: string; signed: boolean }> {
  return request(`${base(orgSlug, token)}/sign/`, {
    method: "POST",
    body: JSON.stringify(body),
    public: true,
  });
}
