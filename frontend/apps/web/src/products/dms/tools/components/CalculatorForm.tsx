import { ActivityIcon, BuildingIcon, Settings2Icon, UsersIcon } from "lucide-react";
import { formPageStyles as page } from "@xpredict/ui";

import type { ApplicationType } from "../api/capacityMath";

interface Props {
  input: any;
  onInputChange: (updates: any) => void;
  onCalculate: (e: React.FormEvent) => void;
  onReset: () => void;
}

export function CalculatorForm({ input, onInputChange, onCalculate, onReset }: Props) {
  const appType: ApplicationType = input.application || "Home/Appartments";

  const renderDynamicFields = () => {
    switch (appType) {
      case "Home/Appartments":
        return (
          <div className={page.field}>
            <label className={page.label} htmlFor="calc-houses">
              <BuildingIcon size={14} aria-hidden="true" /> Number of Houses
            </label>
            <input
              id="calc-houses"
              type="number"
              className={page.input}
              required
              min="1"
              value={input.houses || ""}
              onChange={(e) => onInputChange({ houses: Number(e.target.value) })}
            />
          </div>
        );

      case "Schools":
        return (
          <div className={page.field}>
            <label className={page.label} htmlFor="calc-occupancy">
              <UsersIcon size={14} aria-hidden="true" /> Occupancy (Students + Staff)
            </label>
            <input
              id="calc-occupancy"
              type="number"
              className={page.input}
              required
              min="1"
              value={input.occupancy || ""}
              onChange={(e) => onInputChange({ occupancy: Number(e.target.value) })}
            />
          </div>
        );

      case "Commercial":
      case "Restaurants":
      case "Offices":
      case "Public Toilet":
        return (
          <div className={page.field}>
            <label className={page.label} htmlFor="calc-footfall">
              <UsersIcon size={14} aria-hidden="true" /> Daily Footfall
            </label>
            <input
              id="calc-footfall"
              type="number"
              className={page.input}
              required
              min="1"
              value={input.footfall || ""}
              onChange={(e) => onInputChange({ footfall: Number(e.target.value) })}
            />
          </div>
        );

      case "Hospital":
        return (
          <>
            <div className={page.field}>
              <label className={page.label} htmlFor="calc-hosp-type">
                <ActivityIcon size={14} aria-hidden="true" /> Hospital Type
              </label>
              <select
                id="calc-hosp-type"
                className={page.select}
                value={input.hospitalType || "OPD"}
                onChange={(e) => onInputChange({ hospitalType: e.target.value })}
              >
                <option value="OPD">OPD</option>
                <option value="IPD">IPD</option>
              </select>
            </div>
            {input.hospitalType === "IPD" ? (
              <>
                <div className={page.field}>
                  <label className={page.label} htmlFor="calc-beds">
                    Number of Beds
                  </label>
                  <input
                    id="calc-beds"
                    type="number"
                    className={page.input}
                    required
                    min="1"
                    value={input.beds || ""}
                    onChange={(e) => onInputChange({ beds: Number(e.target.value) })}
                  />
                </div>
                <div className={page.field}>
                  <span className={page.label}>Additional Facilities (Optional)</span>
                  <div style={{ display: "flex", gap: "12px", flexWrap: "wrap", marginTop: "4px" }}>
                    <label style={{ display: "inline-flex", gap: 6, alignItems: "center" }}>
                      <input
                        type="checkbox"
                        checked={input.dialysis || false}
                        onChange={(e) => onInputChange({ dialysis: e.target.checked })}
                      />
                      Dialysis
                    </label>
                    <label style={{ display: "inline-flex", gap: 6, alignItems: "center" }}>
                      <input
                        type="checkbox"
                        checked={input.cancer || false}
                        onChange={(e) => onInputChange({ cancer: e.target.checked })}
                      />
                      Cancer
                    </label>
                    <label style={{ display: "inline-flex", gap: 6, alignItems: "center" }}>
                      <input
                        type="checkbox"
                        checked={input.surgeries || false}
                        onChange={(e) => onInputChange({ surgeries: e.target.checked })}
                      />
                      Surgeries
                    </label>
                  </div>
                </div>
              </>
            ) : (
              <div className={page.field}>
                <label className={page.label} htmlFor="calc-hosp-footfall">
                  Daily Footfall
                </label>
                <input
                  id="calc-hosp-footfall"
                  type="number"
                  className={page.input}
                  required
                  min="1"
                  value={input.footfall || ""}
                  onChange={(e) => onInputChange({ footfall: Number(e.target.value) })}
                />
              </div>
            )}
          </>
        );

      case "Industries":
        return (
          <>
            <div className={page.field}>
              <label className={page.label} htmlFor="calc-ind-type">
                <Settings2Icon size={14} aria-hidden="true" /> Treatment Type
              </label>
              <select
                id="calc-ind-type"
                className={page.select}
                value={input.industryType || "STP"}
                onChange={(e) => onInputChange({ industryType: e.target.value })}
              >
                <option value="STP">STP (Sewage)</option>
                <option value="ETP">ETP (Effluent)</option>
              </select>
            </div>
            {input.industryType === "STP" || !input.industryType ? (
              <>
                <div className={page.field}>
                  <label className={page.label} htmlFor="calc-employees">
                    Number of Employees
                  </label>
                  <input
                    id="calc-employees"
                    type="number"
                    className={page.input}
                    required
                    min="1"
                    value={input.employees || ""}
                    onChange={(e) => onInputChange({ employees: Number(e.target.value) })}
                  />
                </div>
                <div className={page.field}>
                  <label style={{ display: "inline-flex", gap: 6, alignItems: "center" }}>
                    <input
                      type="checkbox"
                      checked={input.kitchen || false}
                      onChange={(e) => onInputChange({ kitchen: e.target.checked })}
                    />
                    Include Kitchen?
                  </label>
                </div>
              </>
            ) : (
              <div className={page.field}>
                <label className={page.label} htmlFor="calc-water-consumed">
                  Water Consumed (Liters)
                </label>
                <input
                  id="calc-water-consumed"
                  type="number"
                  className={page.input}
                  required
                  min="1"
                  value={input.waterConsumed || ""}
                  onChange={(e) => onInputChange({ waterConsumed: Number(e.target.value) })}
                />
              </div>
            )}
          </>
        );

      case "Resorts":
        return (
          <>
            <div className={page.field}>
              <label className={page.label} htmlFor="calc-rooms">
                <BuildingIcon size={14} aria-hidden="true" /> Number of Rooms
              </label>
              <input
                id="calc-rooms"
                type="number"
                className={page.input}
                required
                min="1"
                value={input.rooms || ""}
                onChange={(e) => onInputChange({ rooms: Number(e.target.value) })}
              />
            </div>
            <div className={page.field}>
              <span className={page.label}>Additional Facilities (Optional)</span>
              <div style={{ display: "flex", gap: "12px", marginTop: "4px" }}>
                <label style={{ display: "inline-flex", gap: 6, alignItems: "center" }}>
                  <input
                    type="checkbox"
                    checked={input.kitchen || false}
                    onChange={(e) => onInputChange({ kitchen: e.target.checked })}
                  />
                  Kitchen
                </label>
                <label style={{ display: "inline-flex", gap: 6, alignItems: "center" }}>
                  <input
                    type="checkbox"
                    checked={input.pool || false}
                    onChange={(e) => onInputChange({ pool: e.target.checked })}
                  />
                  Swimming Pool
                </label>
              </div>
            </div>
          </>
        );

      default:
        return null;
    }
  };

  return (
    <div className={page.card}>
      <h2 className={page.cardTitle}>Input Parameters</h2>
      <form onSubmit={onCalculate} style={{ display: "flex", flexDirection: "column", gap: "14px" }}>
        <div className={page.field}>
          <label className={page.label} htmlFor="calc-app-type">
            Application Type
          </label>
          <select
            id="calc-app-type"
            className={page.select}
            value={appType}
            onChange={(e) =>
              onInputChange({
                application: e.target.value,
                houses: undefined,
                occupancy: undefined,
                footfall: undefined,
                hospitalType: undefined,
                beds: undefined,
                dialysis: undefined,
                cancer: undefined,
                surgeries: undefined,
                industryType: undefined,
                employees: undefined,
                kitchen: undefined,
                waterConsumed: undefined,
                rooms: undefined,
                pool: undefined,
              })
            }
          >
            <option value="Home/Appartments">Home / Appartments</option>
            <option value="Schools">Schools</option>
            <option value="Commercial">Commercial</option>
            <option value="Restaurants">Restaurants</option>
            <option value="Offices">Offices</option>
            <option value="Hospital">Hospital</option>
            <option value="Public Toilet">Public Toilet</option>
            <option value="Industries">Industries</option>
            <option value="Resorts">Resorts</option>
          </select>
        </div>

        {renderDynamicFields()}

        <div style={{ display: "flex", gap: "10px", justifyContent: "flex-end", marginTop: "6px" }}>
          <button type="button" className={page.btnSecondary} onClick={onReset}>
            Reset
          </button>
          <button type="submit" className={page.btnPrimary}>
            Calculate Capacity
          </button>
        </div>
      </form>
    </div>
  );
}
