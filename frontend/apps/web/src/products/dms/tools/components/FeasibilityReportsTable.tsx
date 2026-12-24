import { Plus } from "lucide-react";
import {
  EmptyState,
  ListFilter,
  RowMenu,
  TableSkeleton,
  listPageStyles as listStyles,
} from "@xpredict/ui";
import { useState } from "react";

import { usePageSearch } from "../../../../stores/pageSearchStore";
import type { FeasibilityReport } from "../api/types";
import salesStyles from "../../sales/screens/Sales.module.css";

interface Props {
  reports: FeasibilityReport[];
  isLoading?: boolean;
  onNewReport: () => void;
  onViewReport: (id: string) => void;
  onEditReport: (id: string) => void;
  onPrintReport: (id: string) => void;
  onDeleteReport: (report: FeasibilityReport) => void;
}

const TECH_FILTERS = [
  { value: "ALL", label: "All technologies" },
  { value: "AL", label: "Aluminium (Al)" },
  { value: "FE", label: "Mild Steel (Fe)" },
] as const;

export function FeasibilityReportsTable({
  reports,
  isLoading,
  onNewReport,
  onViewReport,
  onEditReport,
  onPrintReport,
  onDeleteReport,
}: Props) {
  const searchQuery = usePageSearch((state) => state.query);
  const [metalFilter, setMetalFilter] = useState<"ALL" | "AL" | "FE">("ALL");

  const filtered = reports.filter((rep) => {
    const q = searchQuery.toLowerCase().trim();
    const matchesSearch =
      !q ||
      (rep.asset_name || "").toLowerCase().includes(q) ||
      rep.site_name.toLowerCase().includes(q) ||
      rep.project_title.toLowerCase().includes(q) ||
      rep.proposed_model.toLowerCase().includes(q) ||
      rep.site_location.toLowerCase().includes(q) ||
      rep.water_type.toLowerCase().includes(q);

    const matchesMetal = metalFilter === "ALL" || rep.electrode_metal === metalFilter;
    return matchesSearch && matchesMetal;
  });

  const formatDate = (dateStr?: string) => {
    if (!dateStr) return "—";
    try {
      const d = new Date(dateStr);
      return d.toLocaleDateString("en-IN", {
        year: "numeric",
        month: "short",
        day: "numeric",
      });
    } catch {
      return dateStr;
    }
  };

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Feasibility Proposals</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter
          id="feasibility-filter"
          value={metalFilter}
          options={TECH_FILTERS}
          onChange={setMetalFilter}
        />
        <span className={listStyles.count} aria-live="polite">
          {filtered.length === 1 ? "1 proposal" : `${String(filtered.length)} proposals`}
        </span>
        <span className={listStyles.spacer} />
        <button type="button" className={listStyles.primaryButton} onClick={onNewReport}>
          <Plus />
          New Proposal
        </button>
      </div>

      {isLoading && (
        <TableSkeleton
          label="feasibility proposals"
          columns={[260, 160, 140, 120, 100, 96, 56]}
          rows={3}
        />
      )}

      {!isLoading && reports.length === 0 && (
        <EmptyState
          title="No feasibility proposals yet"
          body="Generate your first technical feasibility study and electrocoagulation reclaimer proposal."
          action={
            <button type="button" className={listStyles.primaryButton} onClick={onNewReport}>
              <Plus />
              Create First Proposal
            </button>
          }
        />
      )}

      {!isLoading && reports.length > 0 && filtered.length === 0 && searchQuery && (
        <EmptyState
          title="No proposals match your search"
          body={`Nothing matched "${searchQuery}".`}
        />
      )}

      {!isLoading && filtered.length > 0 && (
        <div className={listStyles.tableWrap}>
          <table className={listStyles.table}>
            <caption className={listStyles.visuallyHidden}>
              Feasibility proposals and technical reports.
            </caption>
            <thead>
              <tr>
                <th scope="col">Proposal &amp; Asset</th>
                <th scope="col">Model &amp; Capacity</th>
                <th scope="col">Technology</th>
                <th scope="col">Water Source</th>
                <th scope="col">Date</th>
                <th scope="col">Status</th>
                <th scope="col" className={listStyles.actions}>
                  <span className={listStyles.visuallyHidden}>Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((rep) => (
                <tr
                  key={rep.id}
                  className={listStyles.row}
                  onClick={() => onViewReport(rep.id)}
                >
                  <th scope="row">
                    <div className={listStyles.stack}>
                      <span className={listStyles.primary}>
                        {rep.project_title || "Feasibility Study & Technical Proposal"}
                      </span>
                      <span className={listStyles.sub}>
                        {[rep.asset_name || rep.site_name, rep.site_location]
                          .filter(Boolean)
                          .join(" · ") || "—"}
                      </span>
                    </div>
                  </th>
                  <td>
                    <div className={listStyles.stack}>
                      <span>{rep.proposed_model || "WWT-REC"}</span>
                      <span className={listStyles.sub}>
                        {rep.capacity_kld} KLD · {rep.operating_hours} hrs/day
                      </span>
                    </div>
                  </td>
                  <td>
                    <div className={listStyles.stack}>
                      <span>
                        {rep.electrode_metal === "FE" ? "Mild Steel (Fe)" : "Aluminium (Al)"}
                      </span>
                      <span className={listStyles.sub}>{rep.target_dose_mg_l} mg/L dose</span>
                    </div>
                  </td>
                  <td>{rep.water_type || "—"}</td>
                  <td className={salesStyles.nowrap}>
                    {formatDate(rep.survey_date || rep.created_at)}
                  </td>
                  <td>
                    <span
                      className={salesStyles.status}
                      data-status={rep.status === "DRAFT" ? "DRAFT" : "CONFIRMED"}
                    >
                      {rep.status === "DRAFT" ? "Draft" : "Final"}
                    </span>
                  </td>
                  <td
                    className={listStyles.actions}
                    onClick={(event) => event.stopPropagation()}
                  >
                    <RowMenu
                      label={`More actions for ${rep.project_title || rep.site_name}`}
                      items={[
                        { label: "View document", onSelect: () => onViewReport(rep.id) },
                        { label: "Edit in studio", onSelect: () => onEditReport(rep.id) },
                        { label: "Print / Save PDF", onSelect: () => onPrintReport(rep.id) },
                        { label: "Delete", danger: true, onSelect: () => onDeleteReport(rep) },
                      ]}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
