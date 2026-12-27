/**
 * The number of the record this one hangs off: a link when the person may open
 * it, plain text when they may not (the owner, 2026-12-26). A technician reads
 * which work order a cancelled visit was for without a link that ends at "does
 * not exist". `seen` is the server's answer (`in_sight`) and their role's.
 */

import type { ReactNode } from "react";
import { Link } from "react-router-dom";

export function LinkIfSeen({
  seen,
  to,
  children,
}: {
  seen: boolean;
  to: string;
  children: ReactNode;
}) {
  return seen ? <Link to={to}>{children}</Link> : <>{children}</>;
}
