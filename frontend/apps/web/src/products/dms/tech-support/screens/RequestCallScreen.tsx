import { useState } from "react";
import { useParams } from "react-router-dom";
import { PlusIcon } from "lucide-react";
import {
  DetailPanel,
  ListFilter,
  RowMenu,
  listPageStyles as listStyles,
  recordPanelStyles as panel,
} from "@xpredict/ui";

import { usePageSearch } from "../../../../stores/pageSearchStore";
import { CallRequestDialog } from "../components/CallRequestDialog";
import { ConfirmDeleteModal } from "../../../../shell/components/ConfirmDeleteModal";
import { useTechSupport } from "../api/techSupport";
import { useMe } from "../../../../shell/hooks/useAuth";
import { useDmsPermissions } from "../../shared/hooks/useDmsPermissions";
import type { CallStatus, RequestCall } from "../api/types";
import { longDate } from "../../sales/components/salesWords";
import styles from "../../sales/screens/Sales.module.css";

type Filter = "all" | CallStatus;

const FILTERS = [
  { value: "all", label: "All requests" },
  { value: "PENDING", label: "Pending" },
  { value: "COMPLETED", label: "Completed" },
  { value: "CANCELLED", label: "Cancelled" },
] as const;

const STATUS_LABEL: Record<CallStatus, string> = {
  PENDING: "Pending",
  COMPLETED: "Completed",
  CANCELLED: "Cancelled",
};

const BADGE_STATUS: Record<CallStatus, string> = {
  PENDING: "DRAFT",
  COMPLETED: "CONFIRMED",
  CANCELLED: "VOID",
};

export function RequestCallScreen() {
  const { orgSlug } = useParams<{ orgSlug: string }>();
  const { data: me } = useMe();
  const { canCreateCallRequest, canResolveCallRequest, canDeleteCallRequest } =
    useDmsPermissions();
  const { calls = [], createCall, updateCall, deleteCall } = useTechSupport(orgSlug!);
  const query = usePageSearch((state) => state.query);

  const [filter, setFilter] = useState<Filter>("all");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [deleteId, setDeleteId] = useState<string | null>(null);
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [formData, setFormData] = useState<Partial<RequestCall>>({});

  const q = query.trim().toLowerCase();
  const shown = calls.filter((c) => {
    if (filter !== "all" && c.status !== filter) return false;
    if (!q) return true;
    return [c.subject, c.name, c.phone, c.email, c.message].some((p) =>
      p?.toLowerCase().includes(q),
    );
  });

  const selected = selectedId ? calls.find((c) => c.id === selectedId) : undefined;

  const handleUpdateStatus = (id: string, status: CallStatus) => {
    updateCall({ id, status });
  };

  const handleDelete = () => {
    if (!deleteId) return;
    deleteCall(deleteId);
    if (selectedId === deleteId) setSelectedId(null);
    setDeleteId(null);
  };

  const handleSubmitRequest = (e: React.FormEvent) => {
    e.preventDefault();
    const userName =
      [me?.first_name, me?.last_name].filter(Boolean).join(" ") ||
      me?.email ||
      "Support Request";
    const userEmail = me?.email || "";

    const data = new FormData();
    data.append("name", formData.name || userName);
    data.append("phone", formData.phone || "");
    data.append("email", formData.email || userEmail);
    data.append(
      "subject",
      formData.subject || (formData.message ? formData.message.slice(0, 60) : "Callback Request"),
    );
    data.append("message", formData.message || "");
    data.append("status", "PENDING");

    if (formData.attachment instanceof File) {
      data.append("attachment", formData.attachment);
    }

    createCall(data);
    setIsModalOpen(false);
    setFormData({});
  };

  const menu = (call: RequestCall) => (
    <RowMenu
      label={`More actions for ${call.subject}`}
      items={[
        ...(call.status === "PENDING" && canResolveCallRequest
          ? [
              {
                label: "Mark Completed",
                onSelect: () => handleUpdateStatus(call.id, "COMPLETED"),
              },
              {
                label: "Cancel Request",
                danger: true,
                onSelect: () => handleUpdateStatus(call.id, "CANCELLED"),
              },
            ]
          : []),
        ...(canDeleteCallRequest
          ? [
              {
                label: "Delete",
                danger: true,
                onSelect: () => setDeleteId(call.id),
              },
            ]
          : []),
      ]}
    />
  );

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Request for Call</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter
          id="calls-filter"
          value={filter}
          options={FILTERS}
          onChange={setFilter}
        />
        <span className={listStyles.count} aria-live="polite">
          {shown.length === 1 ? "1 request" : `${String(shown.length)} requests`}
        </span>
        <span className={listStyles.spacer} />
        {canCreateCallRequest && (
          <button
            type="button"
            className={listStyles.primaryButton}
            onClick={() => {
              setFormData({});
              setIsModalOpen(true);
            }}
          >
            <PlusIcon />
            Request Callback
          </button>
        )}
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {shown.length === 0 ? (
            <div className={listStyles.empty}>
              <h2>{query ? "No matching requests" : "No callback requests yet"}</h2>
              <p>
                {query
                  ? `Nothing matched "${query}".`
                  : "Log an issue and our engineering team will call you back."}
              </p>
            </div>
          ) : (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <caption className={listStyles.visuallyHidden}>
                  Tech support callback requests.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Subject / Issue</th>
                    <th scope="col">Contact</th>
                    <th scope="col">Phone</th>
                    <th scope="col">Date</th>
                    <th scope="col">Status</th>
                    <th scope="col" className={listStyles.actions}>
                      <span className={listStyles.visuallyHidden}>Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((call) => {
                    const isOpen = call.id === selected?.id;
                    return (
                      <tr
                        key={call.id}
                        className={listStyles.row}
                        data-open={isOpen || undefined}
                        onClick={() => setSelectedId(isOpen ? null : call.id)}
                      >
                        <th scope="row">
                          <div className={listStyles.stack}>
                            <span className={listStyles.primary}>{call.subject}</span>
                            {call.message && (
                              <span className={listStyles.sub}>{call.message}</span>
                            )}
                          </div>
                        </th>
                        <td>{call.name || "—"}</td>
                        <td className={styles.nowrap}>{call.phone || "—"}</td>
                        <td className={styles.nowrap}>{longDate(call.date)}</td>
                        <td>
                          <span
                            className={styles.status}
                            data-status={BADGE_STATUS[call.status]}
                          >
                            {STATUS_LABEL[call.status]}
                          </span>
                        </td>
                        <td
                          className={listStyles.actions}
                          onClick={(event) => event.stopPropagation()}
                        >
                          {menu(call)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {selected && (
          <div className={listStyles.panelSlot}>
            <DetailPanel
              label={selected.subject}
              onClose={() => setSelectedId(null)}
              header={
                <>
                  <div className={panel.heading}>
                    <h2 className={panel.name}>{selected.subject}</h2>
                    <p className={panel.description}>{selected.name}</p>
                  </div>
                  {menu(selected)}
                </>
              }
            >
              <div className={panel.panel}>
                <div className={panel.scroll}>
                  <dl className={styles.details}>
                    <div>
                      <dt>Status</dt>
                      <dd>
                        <span
                          className={styles.status}
                          data-status={BADGE_STATUS[selected.status]}
                        >
                          {STATUS_LABEL[selected.status]}
                        </span>
                      </dd>
                    </div>
                    <div>
                      <dt>Date</dt>
                      <dd>{longDate(selected.date)}</dd>
                    </div>
                    <div>
                      <dt>Phone</dt>
                      <dd>{selected.phone || "—"}</dd>
                    </div>
                    <div>
                      <dt>Email</dt>
                      <dd>{selected.email || "—"}</dd>
                    </div>
                    {selected.message && (
                      <div className={styles.wide}>
                        <dt>Message</dt>
                        <dd style={{ whiteSpace: "pre-line" }}>{selected.message}</dd>
                      </div>
                    )}
                    {typeof selected.attachment === "string" && selected.attachment && (
                      <div className={styles.wide}>
                        <dt>Attachment</dt>
                        <dd>
                          <a
                            href={selected.attachment}
                            target="_blank"
                            rel="noopener noreferrer"
                          >
                            {selected.attachment_name || "View attachment"}
                          </a>
                        </dd>
                      </div>
                    )}
                  </dl>
                </div>
              </div>
            </DetailPanel>
          </div>
        )}
      </div>

      <CallRequestDialog
        isOpen={isModalOpen}
        form={formData}
        onFormChange={(updates) => setFormData((prev) => ({ ...prev, ...updates }))}
        onSubmit={handleSubmitRequest}
        onClose={() => setIsModalOpen(false)}
      />

      <ConfirmDeleteModal
        isOpen={!!deleteId}
        onCancel={() => setDeleteId(null)}
        onConfirm={handleDelete}
      />
    </div>
  );
}
