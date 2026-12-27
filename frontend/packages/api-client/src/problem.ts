/**
 * RFC 9457 Problem Details — the shape of every API failure.
 *
 * The backend answers every error, from any layer, as application/problem+json.
 * `code` is the contract: switch on it. `detail` is prose the backend may reword
 * at any release, so matching on its text breaks silently and in production.
 */

import { asShown } from "./shownWords";

export interface FieldProblem {
  field: string;
  code: string;
  detail: string;
}

export interface Problem {
  type: string;
  title: string;
  status: number;
  detail: string;
  code: string;
  trace_id: string;
  instance?: string;
  errors?: FieldProblem[];
}

/**
 * Thrown by the api layer so callers get a typed error rather than a Response.
 *
 * ITS SENTENCES ARE IN THE SCREENS' WORDS (`asShown`): the server says
 * territory, a screen says business. Done here, where every failure passes, so
 * no screen can show the other word by forgetting. `code` and the field names
 * are the contract and are never touched.
 */
export class ApiError extends Error {
  readonly problem: Problem;

  constructor(problem: Problem) {
    const shown: Problem = {
      ...problem,
      detail: asShown(problem.detail ?? ""),
      ...(problem.errors && {
        errors: problem.errors.map((e) => ({ ...e, detail: asShown(e.detail ?? "") })),
      }),
    };
    super(shown.detail);
    this.name = "ApiError";
    this.problem = shown;
  }
}

/**
 * Narrow an unknown caught value to a Problem.
 *
 * Anything that is not an ApiError — a dropped connection, a bug in our own code —
 * becomes a synthetic 0 / `network_error`, so a caller never has to handle two
 * error shapes. `trace_id` is empty there because no server ever saw it.
 */
export function asProblem(error: unknown): Problem {
  if (error instanceof ApiError) return error.problem;

  return {
    type: "about:blank",
    title: "Network error",
    status: 0,
    detail: "Could not reach the server. Check your connection and try again.",
    code: "network_error",
    trace_id: "",
  };
}

/** True when the failure carries field-level errors a form can display. */
export function hasFieldErrors(
  problem: Problem,
): problem is Problem & { errors: FieldProblem[] } {
  return Array.isArray(problem.errors) && problem.errors.length > 0;
}
