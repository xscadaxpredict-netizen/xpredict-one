import { useMemo, useState } from "react";
import { useLocation } from "react-router-dom";
import { useEnquiries } from "../../products/dms/sales/hooks/useEnquiries";
import { useTechSupport } from "../../products/dms/tech-support/api/techSupport";

export type NotificationType = "followup" | "call";

export interface AppNotification {
  id: string;
  type: NotificationType;
  title: string;
  subtitle: string;
  details?: string;
  targetDate?: string;
  dueLabel: string;
  urgency: "urgent" | "warning" | "info" | "normal";
  path: string;
}

/**
 * Calculates day difference from targetDateStr (YYYY-MM-DD) to current date:
 * - Negative: Past / Overdue
 * - 0: Today
 * - 1: Tomorrow (1 day before)
 * - 2: In 2 days (2 days before)
 * - > 2: Farther in the future
 */
function getDaysDiff(targetDateStr: string): number {
  if (!targetDateStr) return 999;
  try {
    const parts = targetDateStr.split("-").map(Number);
    const y = parts[0];
    const m = parts[1];
    const d = parts[2];
    if (y === undefined || m === undefined || d === undefined || isNaN(y) || isNaN(m) || isNaN(d)) return 999;
    const target = new Date(y, m - 1, d);
    const now = new Date();
    const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    const diffMs = target.getTime() - today.getTime();
    return Math.round(diffMs / (1000 * 60 * 60 * 24));
  } catch {
    return 999;
  }
}

export function useNotifications(orgSlug: string) {
  // DMS's follow-ups and call requests are DMS's notifications: loaded only
  // while DMS is the open app (2026-12-17), so another app never calls DMS's
  // views for them. Other apps have none of their own yet.
  const { pathname } = useLocation();
  const inDms = pathname.startsWith(`/${orgSlug}/dms`);
  const { data: enquiriesData = [] } = useEnquiries({ enabled: inDms });
  const { calls: callsData = [] } = useTechSupport(orgSlug, { enabled: inDms });
  const enquiries = inDms ? enquiriesData : [];
  const calls = inDms ? callsData : [];

  // Read / Dismissed IDs in local state
  const [readIds, setReadIds] = useState<Set<string>>(() => {
    try {
      const stored = localStorage.getItem(`notifs_read_${orgSlug}`);
      return stored ? new Set(JSON.parse(stored)) : new Set();
    } catch {
      return new Set();
    }
  });

  const markAsRead = (id: string) => {
    setReadIds((prev) => {
      const next = new Set(prev);
      next.add(id);
      try {
        localStorage.setItem(`notifs_read_${orgSlug}`, JSON.stringify([...next]));
      } catch {
        // ignore
      }
      return next;
    });
  };

  const markAllAsRead = (ids: string[]) => {
    setReadIds((prev) => {
      const next = new Set(prev);
      ids.forEach((id) => next.add(id));
      try {
        localStorage.setItem(`notifs_read_${orgSlug}`, JSON.stringify([...next]));
      } catch {
        // ignore
      }
      return next;
    });
  };

  const notifications = useMemo(() => {
    const list: AppNotification[] = [];

    // 1. Sales Follow-ups (2 days before, 1 day before, today, overdue)
    enquiries.forEach((enquiry) => {
      if ((enquiry.status === "OPEN" || enquiry.status === "QUOTED") && enquiry.followups && enquiry.followups.length > 0) {
        enquiry.followups.forEach((fu) => {
          if (fu.next_followup_date) {
            const diff = getDaysDiff(fu.next_followup_date);
            if (diff <= 2) {
              let dueLabel = "Due in 2 Days";
              let urgency: AppNotification["urgency"] = "info";

              if (diff < 0) {
                dueLabel = "Overdue Follow-up";
                urgency = "urgent";
              } else if (diff === 0) {
                dueLabel = "Due Today";
                urgency = "urgent";
              } else if (diff === 1) {
                dueLabel = "Due Tomorrow";
                urgency = "warning";
              }

              list.push({
                id: `fu-${enquiry.id}-${fu.id || fu.next_followup_date}`,
                type: "followup",
                title: `Follow-up: ${enquiry.customer_name}`,
                subtitle: fu.remarks || "Sales enquiry follow-up required",
                details: enquiry.contact?.phone ? `Phone: ${enquiry.contact?.phone}` : undefined,
                targetDate: fu.next_followup_date,
                dueLabel,
                urgency,
                path: `/${orgSlug}/dms/sales/enquiries`,
              });
            }
          }
        });
      }
    });

    // (The old Site Services' visits and complaints went with it, 2026-12-16.)

    // 2. Request for Calls (show until completed or cancelled)
    calls.forEach((call) => {
      if (call.status === "PENDING") {
        list.push({
          id: `call-${call.id}`,
          type: "call",
          title: `Call Request: ${call.name || "Customer"}`,
          subtitle: call.message || call.subject || "Callback requested",
          details: `Phone: ${call.phone}`,
          dueLabel: "Call Pending",
          urgency: "urgent",
          path: `/${orgSlug}/dms/tech-support/calls`,
        });
      }
    });

    // Sort: urgent items first, then warnings, then info
    const priorityWeight: Record<string, number> = {
      urgent: 3,
      warning: 2,
      info: 1,
      normal: 0,
    };

    list.sort((a, b) => (priorityWeight[b.urgency] ?? 0) - (priorityWeight[a.urgency] ?? 0));

    return list;
  }, [enquiries, calls, orgSlug]);

  const unreadCount = useMemo(() => {
    return notifications.filter((n) => !readIds.has(n.id)).length;
  }, [notifications, readIds]);

  return {
    notifications,
    unreadCount,
    readIds,
    markAsRead,
    markAllAsRead,
  };
}
