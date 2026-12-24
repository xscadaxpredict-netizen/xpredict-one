import { useState, useMemo } from "react";
import { useParams } from "react-router-dom";
import { formPageStyles as page } from "@xpredict/ui";

import { CalculatorForm } from "../components/CalculatorForm";
import { calculateCapacity, matchStandardMachine, STANDARD_MACHINES_KLD } from "../api/capacityMath";
import { useTools } from "../api/tools";
import styles from "./CapacityCalculatorScreen.module.css";

const INITIAL_INPUT = {
  application: "Home/Appartments",
};

export function CapacityCalculatorScreen() {
  const { orgSlug } = useParams<{ orgSlug: string }>();
  const { calculatorSettings, settingsPending } = useTools(orgSlug || "");

  const [input, setInput] = useState<any>(INITIAL_INPUT);
  const [result, setResult] = useState<any>(null);

  const constants = useMemo(() => {
    return calculatorSettings?.constants || {};
  }, [calculatorSettings]);

  const handleCalculate = (e: React.FormEvent) => {
    e.preventDefault();
    const { totalLiters, breakdown } = calculateCapacity(input.application, input, constants);
    const stpCapacityLiters = totalLiters * 0.85;
    const stpCapacityKLD = Math.ceil(stpCapacityLiters / 1000);
    const standardMachine = matchStandardMachine(stpCapacityKLD);

    setResult({
      totalDailyDemand: totalLiters,
      breakdown,
      stpCapacityLiters,
      stpCapacity: stpCapacityKLD,
      standardMachine,
    });
  };

  const handleReset = () => {
    setInput(INITIAL_INPUT);
    setResult(null);
  };

  if (settingsPending) {
    return <div style={{ padding: "2rem", textAlign: "center" }}>Loading Calculator Master Data...</div>;
  }

  return (
    <div className={page.page}>
      <header className={page.header}>
        <div className={page.headerRow}>
          <div>
            <h1 className={page.title}>Plant Capacity Calculator</h1>
            <p className={page.subtitle}>
              Estimate Sewage Treatment capacities and match with our standard machine lineup.
            </p>
          </div>
        </div>
      </header>

      <div className={page.body}>
        <div className={styles.contentRow}>
          <div style={{ flex: 1 }}>
            <CalculatorForm
              input={input}
              onInputChange={(updates) => setInput((prev: any) => ({ ...prev, ...updates }))}
              onCalculate={handleCalculate}
              onReset={handleReset}
            />
          </div>
          <div style={{ flex: 1 }}>
            {result ? (
              <div className={page.card}>
                <h2 className={page.cardTitle}>Calculation Results</h2>
                <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
                  <div style={{ padding: "1rem", backgroundColor: "var(--color-bg-3)", borderRadius: "8px" }}>
                    <p style={{ color: "var(--color-text-2)", fontSize: "0.9rem", marginBottom: "0.5rem" }}>
                      Total Daily Demand
                    </p>
                    <p style={{ fontSize: "1.5rem", fontWeight: 600, color: "var(--color-primary)" }}>
                      {result.totalDailyDemand.toLocaleString()} Liters
                    </p>
                    <p style={{ fontSize: "0.85rem", color: "var(--color-text-3)", marginTop: "0.25rem" }}>
                      {result.breakdown}
                    </p>
                  </div>

                  <div
                    style={{
                      padding: "1rem",
                      backgroundColor: "var(--color-bg-3)",
                      borderRadius: "8px",
                      borderLeft: "4px solid var(--color-primary, #2563eb)",
                    }}
                  >
                    <p style={{ color: "var(--color-text-2)", fontSize: "0.85rem", marginBottom: "0.35rem" }}>
                      Suggested Standard Machine
                    </p>
                    <p style={{ fontSize: "1.45rem", fontWeight: 700, color: "var(--color-primary, #2563eb)" }}>
                      {result.standardMachine.label}
                    </p>
                    <p style={{ fontSize: "0.85rem", color: "var(--color-text-3)", marginTop: "0.25rem" }}>
                      {result.standardMachine.description}
                    </p>
                  </div>

                  <div style={{ padding: "1rem", backgroundColor: "var(--color-bg-3)", borderRadius: "8px" }}>
                    <p style={{ fontSize: "0.85rem", fontWeight: 600, color: "var(--color-text-2)", marginBottom: "0.65rem" }}>
                      Standard Machine Lineup (6 KLD, 25 KLD, 50 KLD):
                    </p>
                    <div style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap" }}>
                      {STANDARD_MACHINES_KLD.map((cap) => {
                        const isMatch = result.standardMachine.capacityKLD === cap;
                        const isUnder = cap < result.stpCapacity;
                        return (
                          <div
                            key={cap}
                            style={{
                              flex: 1,
                              minWidth: "100px",
                              padding: "0.75rem",
                              borderRadius: "8px",
                              border: isMatch ? "2px solid var(--color-primary, #2563eb)" : "1px solid var(--color-border)",
                              backgroundColor: isMatch ? "rgba(37, 99, 235, 0.08)" : "var(--color-surface)",
                              textAlign: "center",
                            }}
                          >
                            <div
                              style={{
                                fontSize: "1.1rem",
                                fontWeight: 700,
                                color: isMatch ? "var(--color-primary, #1d4ed8)" : "var(--color-text)",
                              }}
                            >
                              {cap} KLD
                            </div>
                            <div
                              style={{
                                fontSize: "0.75rem",
                                marginTop: "4px",
                                fontWeight: isMatch ? 600 : 400,
                                color: isMatch
                                  ? "var(--color-primary, #2563eb)"
                                  : isUnder
                                    ? "var(--color-text-3)"
                                    : "var(--color-text-2)",
                              }}
                            >
                              {isMatch ? "✓ Recommended" : isUnder ? "Below Load" : "Available"}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                </div>
              </div>
            ) : (
              <div className={page.card} style={{ textAlign: "center", color: "var(--color-text-3)", padding: "3rem 1.5rem" }}>
                Fill the form on the left to see results.
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
