import type { AstAnalysis, AstFunction } from "../types/api";

interface AstResultsProps {
  analysis: AstAnalysis;
  selectedFunction: string;
  onSelectFunction: (functionInfo: AstFunction) => void;
}

function formatParameter(parameter: AstFunction["parameters"][number]): string {
  const annotation = parameter.annotation ? `: ${parameter.annotation}` : "";
  const defaultValue = parameter.default ? ` = ${parameter.default}` : "";
  return `${parameter.name}${annotation}${defaultValue}`;
}

export function AstResults({
  analysis,
  selectedFunction,
  onSelectFunction,
}: AstResultsProps) {
  return (
    <section className="panel ast-results">
      <div className="section-heading">
        <div>
          <div className="eyebrow">Analyse statique</div>
          <h2>{analysis.function_count} fonction(s) détectée(s)</h2>
        </div>
        <span className="status-pill status-good">Réponse AST réelle</span>
      </div>

      {analysis.functions.length === 0 ? (
        <div className="empty-state compact">
          Aucune fonction n’a été retournée pour ce code.
        </div>
      ) : (
        <div className="function-list">
          {analysis.functions.map((functionInfo) => (
            <details className="function-card" key={`${functionInfo.name}-${functionInfo.line_start}`}>
              <summary className="function-summary">
                <span className="disclosure">⌄</span>
                <span className="function-summary-copy">
                  <strong>{functionInfo.name}</strong>
                  <span>
                    Lignes {functionInfo.line_start}–{functionInfo.line_end}
                    <span className="summary-separator">·</span>
                    complexité {functionInfo.complexity}
                  </span>
                </span>
                <button
                  type="button"
                  className={`button button-small ${
                    selectedFunction === functionInfo.name ? "button-selected" : "button-secondary"
                  }`}
                  onClick={(event) => {
                    event.preventDefault();
                    event.stopPropagation();
                    onSelectFunction(functionInfo);
                  }}
                >
                  {selectedFunction === functionInfo.name ? "Sélectionnée" : "Choisir"}
                </button>
              </summary>
              <div className="function-details">
                <div className="detail-grid">
                  <div className="detail-cell">
                    <span className="detail-label">Paramètres</span>
                    <code>
                      {functionInfo.parameters.length
                        ? functionInfo.parameters.map(formatParameter).join(", ")
                        : "Aucun"}
                    </code>
                  </div>
                  <div className="detail-cell">
                    <span className="detail-label">Type de retour</span>
                    <code>{functionInfo.return_annotation || "Non spécifié"}</code>
                  </div>
                  <div className="detail-cell">
                    <span className="detail-label">Appels détectés</span>
                    <code>
                      {functionInfo.calls.length
                        ? functionInfo.calls
                            .map((call) => `${call.name}() · ligne ${call.line}`)
                            .join(", ")
                        : "Aucun"}
                    </code>
                  </div>
                  <div className="detail-cell">
                    <span className="detail-label">Tokens clés</span>
                    <code>
                      {functionInfo.key_tokens.length
                        ? functionInfo.key_tokens.join(", ")
                        : "Aucun"}
                    </code>
                  </div>
                </div>

                {functionInfo.docstring && (
                  <div className="docstring">
                    <span className="detail-label">Docstring</span>
                    <p>{functionInfo.docstring}</p>
                  </div>
                )}

                <div className="branch-section">
                  <span className="detail-label">
                    Branches · {functionInfo.branches.length}
                  </span>
                  {functionInfo.branches.length ? (
                    <ul className="branch-list">
                      {functionInfo.branches.map((branch, index) => (
                        <li key={`${branch.line}-${branch.type}-${index}`}>
                          <span className="branch-kind">{branch.type}</span>
                          {branch.condition && <code>{branch.condition}</code>}
                          <span className="muted">Ligne {branch.line}</span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="muted no-margin">Aucune branche détectée.</p>
                  )}
                </div>
              </div>
            </details>
          ))}
        </div>
      )}
    </section>
  );
}
