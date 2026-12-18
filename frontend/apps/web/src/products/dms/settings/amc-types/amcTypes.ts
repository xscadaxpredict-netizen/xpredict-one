/**
 * DMS SETTINGS -> MASTERS -> AMC TYPES (the owner, 2026-12-07; DMS's own views
 * again on 2026-12-17 -- SMS has its own copy, both on one table): the
 * organisation's own AMC types -- a name, whether it covers parts, its CLAUSES
 * (copied onto each plan when it is made) and its DOCUMENTS (terms, brochure).
 *
 *   GET    dms/amc-types/                          every type (amc_type.view)
 *   POST   dms/amc-types/                          a new one (amc_type.create)
 *   PATCH  dms/amc-types/<id>/                     Edit / active (amc_type.update)
 *   DELETE dms/amc-types/<id>/                     Delete, no plan on it (amc_type.delete)
 *   POST   dms/amc-types/<id>/documents/           upload (amc_type.update)
 *   DELETE dms/amc-types/<id>/documents/<doc>/     remove (amc_type.update)
 *
 *   GET    dms/amc-types/choices/territory/       New's Territory field (amc_type.create)
 *
 * FILED AT A TERRITORY (the owner, 2026-12-08): a type is offered on AMC plans
 * at its territory and every territory under it, never at a sibling. People
 * see their area's types and those above them; they change only their area's
 * (`editable`). The territory is chosen on New and never changes.
 *
 * NOTE (Q48, open): an uploaded document can be opened by anybody who has its
 * address.
 */

import { request } from "../../../../shared/api/request";

export interface AmcClause {
  id: string;
  text: string;
}

export interface AmcTypeDocument {
  id: string;
  title: string;
  url: string;
  created_at: string;
}

export interface AmcTypeRecord {
  id: string;
  /** Where it is filed: offered there and below. */
  territory_id: string;
  /** The territory's name; the organisation's for the root. */
  territory_name: string;
  /** False for a type above this person's places: seen, not changed. */
  editable: boolean;
  name: string;
  description: string;
  covers_parts: boolean;
  is_active: boolean;
  clauses: AmcClause[];
  documents: AmcTypeDocument[];
  /** How many AMC plans are on it (every territory's): in use = not deleted. */
  plan_count: number;
  created_at: string;
  updated_at: string;
}

export interface AmcTypeInput {
  /** New only: where it is filed (blank: the person's own place). */
  territory_id?: string;
  name: string;
  description: string;
  covers_parts: boolean;
  is_active?: boolean;
  clauses: string[];
}

const base = (orgSlug: string) => `/api/v1/orgs/${orgSlug}/dms/amc-types`;

export function fetchAmcTypes(orgSlug: string): Promise<AmcTypeRecord[]> {
  return request<AmcTypeRecord[]>(`${base(orgSlug)}/`);
}

/** A place New AMC Type may file a type at, in tree order. */
export interface AmcTypePlace {
  id: string;
  name: string;
  kind: "organisation" | "region" | "dealer" | "branch" | "warehouse";
  depth: number;
}

export function fetchAmcTypePlaces(orgSlug: string): Promise<AmcTypePlace[]> {
  return request<AmcTypePlace[]>(`${base(orgSlug)}/choices/territory/`);
}

export function createAmcType(orgSlug: string, input: AmcTypeInput): Promise<AmcTypeRecord> {
  return request<AmcTypeRecord>(`${base(orgSlug)}/`, {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export function updateAmcType(
  orgSlug: string,
  typeId: string,
  input: Partial<AmcTypeInput>,
): Promise<AmcTypeRecord> {
  return request<AmcTypeRecord>(`${base(orgSlug)}/${typeId}/`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });
}

export function deleteAmcType(orgSlug: string, typeId: string): Promise<void> {
  return request<void>(`${base(orgSlug)}/${typeId}/`, { method: "DELETE" });
}

export function uploadAmcTypeDocument(
  orgSlug: string,
  typeId: string,
  file: File,
  title: string,
): Promise<AmcTypeRecord> {
  const form = new FormData();
  form.append("file", file);
  if (title.trim()) form.append("title", title.trim());
  return request<AmcTypeRecord>(`${base(orgSlug)}/${typeId}/documents/`, {
    method: "POST",
    body: form,
  });
}

export function deleteAmcTypeDocument(
  orgSlug: string,
  typeId: string,
  documentId: string,
): Promise<void> {
  return request<void>(`${base(orgSlug)}/${typeId}/documents/${documentId}/`, {
    method: "DELETE",
  });
}
