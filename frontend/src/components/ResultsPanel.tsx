import { useState } from "react";
import type { GenerateTestsResponse, IterationResult } from "../types/api";
import { CodeEditor } from "./CodeEditor";

interface ResultsPanelProps {
  result: GenerateTestsResponse;
  onNotice: (message: string, kind: "success" | "error") => void;
}

function MissingBranches({ branches }: { branches: IterationResult["missing_branches"] }) {
  if (!branches.length) {
    return <p className="muted no-margin">No missing branches reported.</p>;
  }

  return (
    <ul className="branch-list">
      {branches.map((branch, index) => (
        <li key={`${branch.line}-${branch.type}-${index}`}>
          <span className="branch-kind">{branch.type}</span>
          {branch.condition && <code>{branch.condition}</code>}
          <span className="muted">Ligne {branch.line}</span>
        </li>
      ))}
    </ul>
  );
}

export function ResultsPanel({ result, onNotice }: ResultsPanelProps) {
  const [copied, setCopied] = useState(false);
  const lastIteration = result.iterations.at(-1);
  const coverage = result.final_coverage_percent;
  const coverageWidth = Math.max(0, Math.min(100, coverage));

  async function copyTests() {
    try {
      await navigator.clipboard.writeText(result.final_test_code);
      setCopied(true);
      onNotice("Le code des tests a été copié.", "success");
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      onNotice("Le navigateur n’a pas autorisé l’accès au presse-papiers.", "error");
    }
  }

  function downloadTests() {
    const safeName = result.function_name.replace(/[^a-zA-Z0-9_-]/g, "_");
    const blob = new Blob([result.final_test_code], {
      type: "text/x-python;charset=utf-8",
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `test_${safeName}.py`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
    onNotice("Le fichier de tests a été téléchargé.", "success");
  }

  return (
    <div className="results-stack">
      <section className="panel result-overview">
        <div className="section-heading">
          <div>
            <div className="eyebrow">Rapport du backend</div>
            <h2>{result.function_name}</h2>
          </div>
          <span
            className={`status-pill ${
              result.target_reached ? "status-good" : "status-warn"
            }`}
          >
            <span className="status-dot" />
            {result.target_reached ? "Objectif atteint" : "Objectif non atteint"}
          </span>
        </div>

        <div className="result-stat-grid">
          <div className="result-stat coverage-stat">
            <span className="stat-label">Couverture de lignes</span>
            <strong>{coverage.toFixed(1)}%</strong>
            <div
              className="progress-track"
              role="progressbar"
              aria-label="Couverture de lignes"
              aria-valuenow={coverage}
              aria-valuemin={0}
              aria-valuemax={100}
            >
              <span className="progress-fill" style={{ width: `${coverageWidth}%` }} />
            </div>
            <span className="muted small">
              Ne représente pas à elle seule une couverture complète des branches.
            </span>
          </div>
          <div className="result-stat">
            <span className="stat-label">Itérations</span>
            <strong>{result.iterations.length}</strong>
            <span className="muted small">Jusqu’à l’arrêt du pipeline</span>
          </div>
          <div className="result-stat">
            <span className="stat-label">Tests réussis · dernière itération</span>
            <strong className="positive">{lastIteration?.tests_passed ?? "—"}</strong>
            <span className="muted small">Valeur réelle de la dernière itération</span>
          </div>
          <div className="result-stat">
            <span className="stat-label">Tests échoués · dernière itération</span>
            <strong className={lastIteration?.tests_failed ? "negative" : ""}>
              {lastIteration?.tests_failed ?? "—"}
            </strong>
            <span className="muted small">Valeur réelle de la dernière itération</span>
          </div>
          <div className="result-stat">
            <span className="stat-label">Couverture de branches</span>
            <strong>{result.final_branch_coverage_percent === null
              ? "N/A"
              : `${result.final_branch_coverage_percent.toFixed(1)}%`}</strong>
            <span className="muted small">
              {result.final_covered_branches ?? 0} / {result.final_total_branches ?? 0} branches
            </span>
          </div>
          <div className="result-stat">
            <span className="stat-label">Mutants tués / survivants</span>
            <strong>
              {result.mutation_killed_mutants === null || result.mutation_survived_mutants === null
                ? "N/A"
                : `${result.mutation_killed_mutants} / ${result.mutation_survived_mutants}`}
            </strong>
            <span className="muted small">
              {result.mutation_total_mutants === null
                ? "Mutmut non exécuté ou résultat indisponible"
                : `${result.mutation_total_mutants} mutant(s) classé(s)`}
            </span>
          </div>
        </div>

        <div className="result-line-detail">
          <strong>Types demandés:</strong> {result.test_types.join(", ")}
          <span><strong>Lignes exécutées:</strong> {result.final_executed_lines.join(", ") || "aucune donnée"}</span>
          <span><strong>Lignes manquantes:</strong> {result.final_missing_lines.join(", ") || "aucune"}</span>
        </div>
        {result.comparison_note && <p className="comparison-note">{result.comparison_note}</p>}
      </section>

      <section className="panel">
        <div className="section-heading code-heading">
          <div>
            <div className="eyebrow">Sortie finale</div>
            <h2>Tests générés</h2>
          </div>
          <div className="button-row">
            <button type="button" className="button button-secondary" onClick={copyTests}>
              {copied ? "Copié" : "Copier"}
            </button>
            <button type="button" className="button button-primary" onClick={downloadTests}>
              Télécharger .py
            </button>
          </div>
        </div>
        <CodeEditor
          label="Code final des tests générés"
          value={result.final_test_code}
          onChange={() => undefined}
          readOnly
          rows={Math.min(28, Math.max(12, result.final_test_code.split("\n").length))}
          className="editor-readonly"
        />
      </section>

      <section className="panel">
        <div className="section-heading">
          <div>
            <div className="eyebrow">Exécution</div>
            <h2>Historique des itérations</h2>
          </div>
          <span className="muted small">{result.iterations.length} résultat(s) du backend</span>
        </div>

        <div className="iteration-list">
          {result.iterations.map((iteration) => (
            <details className="iteration-card" key={iteration.iteration}>
              <summary>
                <span className="iteration-number">{String(iteration.iteration).padStart(2, "0")}</span>
                <strong>Itération {iteration.iteration}</strong>
                <span className="iteration-summary">
                  <span className="positive">{iteration.tests_passed} passés</span>
                  <span className={iteration.tests_failed ? "negative" : "muted"}>
                    {iteration.tests_failed} échoués
                  </span>
                  <span>{iteration.coverage_percent.toFixed(1)}% couverture</span>
                </span>
                <span className="disclosure">⌄</span>
              </summary>
              <div className="iteration-details">
                {iteration.coverage_diagnostic && (
                  <div className="diagnostic-box">
                    <strong>Diagnostic de couverture</strong>
                    <p>{iteration.coverage_diagnostic}</p>
                  </div>
                )}
                {iteration.execution_error && (
                  <div className="diagnostic-box">
                    <strong>Erreur d’exécution</strong>
                    <p>{iteration.execution_error}</p>
                  </div>
                )}
                <p className="muted small">
                  Durée: {iteration.duration_seconds === null
                    ? "non disponible"
                    : `${iteration.duration_seconds.toFixed(3)} s`}
                  {" · "}
                  Tests par type: {Object.entries(iteration.test_counts_by_type)
                    .map(([type, count]) => `${type}: ${count}`)
                    .join(", ") || "non classifiés"}
                  {" · "}
                  Branch coverage: {iteration.branch_coverage_percent === null
                    ? "N/A"
                    : `${iteration.branch_coverage_percent.toFixed(1)}%`}
                </p>
                <div className="iteration-subsection">
                  <h3>Branches manquantes</h3>
                  <MissingBranches branches={iteration.missing_branches} />
                </div>
                <div className="iteration-subsection">
                  <h3>Code généré à cette itération</h3>
                  <CodeEditor
                    label={`Code généré à l’itération ${iteration.iteration}`}
                    value={iteration.generated_test_code}
                    onChange={() => undefined}
                    readOnly
                    rows={Math.min(22, Math.max(8, iteration.generated_test_code.split("\n").length))}
                    className="editor-readonly"
                  />
                </div>
                <div className="iteration-subsection">
                  <h3>Sortie pytest</h3>
                  <pre className="terminal-output">
                    {iteration.test_output || "Aucune sortie pytest retournée."}
                  </pre>
                </div>
              </div>
            </details>
          ))}
        </div>
      </section>

      <section className="panel mutation-panel">
        <div className="section-heading">
          <div>
            <div className="eyebrow">Qualité complémentaire</div>
            <h2>Mutation testing · Mutmut</h2>
          </div>
          <span className="status-pill status-neutral">Optionnel</span>
        </div>
        {result.mutation_score === null ? (
          <p className="muted no-margin">
            Score indisponible
            {result.mutation_note ? ` — ${result.mutation_note}` : " : le mutation testing n’a pas été exécuté ou n’a pas retourné de score."}
          </p>
        ) : (
          <div className="mutation-result">
            <strong>{result.mutation_score.toFixed(1)}%</strong>
            <span className="muted">Score communiqué par le backend.</span>
          </div>
        )}
        <p className="muted small mutation-note">{result.mutation_note || "Aucune note Mutmut."}</p>
        {Object.keys(result.mutation_other_statuses).length > 0 && (
          <p className="muted small">
            Autres statuts: {Object.entries(result.mutation_other_statuses)
              .map(([status, count]) => `${status}: ${count}`)
              .join(", ")}
          </p>
        )}
        {result.mutation_results.length > 0 && (
          <ul className="branch-list">
            {result.mutation_results.map((mutant) => (
              <li key={`${mutant.mutant}-${mutant.status}`}>
                <span className="branch-kind">{mutant.status}</span>
                <code>{mutant.mutant}</code>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
