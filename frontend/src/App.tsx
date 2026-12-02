import { useEffect, useRef, useState } from "react";
import { AstResults } from "./components/AstResults";
import { CodeEditor } from "./components/CodeEditor";
import { ResultsPanel } from "./components/ResultsPanel";
import {
  analyzeFile,
  analyzeCapabilities,
  analyzeText,
  ApiRequestError,
  generateFromFile,
  generateFromText,
  getAstHealth,
  getRagHealth,
  indexExample,
} from "./services/api";
import type {
  AstAnalysis,
  AstFunction,
  GenerateTestsResponse,
  HealthResponse,
  IndexExampleRequest,
  IndexExampleResponse,
  SourceCapabilities,
  TestType,
} from "./types/api";

type View = "dashboard" | "analysis" | "generation" | "results" | "knowledge";
type Notice = { kind: "success" | "error" | "info"; message: string } | null;
type ServiceState = { loading: boolean; data: HealthResponse | null; error: string | null };

const sampleCode = `def calculate_total_price(price, quantity, discount_percent):
    if price < 0:
        raise ValueError("price must be non-negative")

    subtotal = price * quantity

    return round(subtotal * (1 - discount_percent / 100), 2)
`;

const navigation: { id: View; label: string; short: string }[] = [
  { id: "dashboard", label: "Dashboard", short: "01" },
  { id: "analysis", label: "Code Analysis", short: "02" },
  { id: "generation", label: "Test Generation", short: "03" },
  { id: "results", label: "Results", short: "04" },
  { id: "knowledge", label: "RAG Knowledge Base", short: "05" },
];

const testTypeDetails: Record<TestType, { title: string; description: string }> = {
  unit: {
    title: "Unit tests",
    description: "Check the target function in isolation.",
  },
  integration: {
    title: "Integration tests",
    description: "Check how related functions work together.",
  },
  api: {
    title: "API tests",
    description: "Exercise a detected FastAPI route.",
  },
  edge_case: {
    title: "Edge cases",
    description: "Check boundary values and invalid inputs.",
  },
};

const pageCopy: Record<View, { eyebrow: string; title: string; subtitle: string }> = {
  dashboard: {
    eyebrow: "OVERVIEW",
    title: "TestForge AI",
    subtitle: "Python test generation and analysis.",
  },
  analysis: {
    eyebrow: "01 · ANALYSIS",
    title: "Code Analysis",
    subtitle: "Review functions, branches and detected routes.",
  },
  generation: {
    eyebrow: "02 · TEST GENERATION",
    title: "Test Generation",
    subtitle: "Configure and run a test generation request.",
  },
  results: {
    eyebrow: "RESULTS",
    title: "Generation Results",
    subtitle: "Test code, execution results and coverage.",
  },
  knowledge: {
    eyebrow: "EXAMPLES",
    title: "Knowledge Base",
    subtitle: "Save validated tests as reusable examples.",
  },
};

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "Une erreur inattendue est survenue.";
}

function StatusIndicator({
  label,
  service,
}: {
  label: string;
  service: ServiceState;
}) {
  const connected = Boolean(service.data && service.data.status === "ok");
  return (
    <div className="service-indicator">
      <span className={`service-led ${service.loading ? "led-loading" : connected ? "led-online" : "led-offline"}`} />
      <span>{label}</span>
      <strong>{service.loading ? "Vérification" : connected ? "Connecté" : "Indisponible"}</strong>
    </div>
  );
}

export default function App() {
  const [view, setView] = useState<View>("dashboard");
  const [sourceCode, setSourceCode] = useState(sampleCode);
  const [sourceFile, setSourceFile] = useState<File | null>(null);
  const [uploadedContent, setUploadedContent] = useState("");
  const [analysis, setAnalysis] = useState<AstAnalysis | null>(null);
  const [analysisSource, setAnalysisSource] = useState("");
  const [capabilities, setCapabilities] = useState<SourceCapabilities | null>(null);
  const [capabilitiesSource, setCapabilitiesSource] = useState("");
  const [selectedTestTypes, setSelectedTestTypes] = useState<TestType[]>([]);
  const [functionName, setFunctionName] = useState("");
  const [maxIterations, setMaxIterations] = useState(3);
  const [runMutation, setRunMutation] = useState(false);
  const [result, setResult] = useState<GenerateTestsResponse | null>(null);
  const [ragHealth, setRagHealth] = useState<ServiceState>({
    loading: true,
    data: null,
    error: null,
  });
  const [astHealth, setAstHealth] = useState<ServiceState>({
    loading: true,
    data: null,
    error: null,
  });
  const [refreshing, setRefreshing] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [indexing, setIndexing] = useState(false);
  const [notice, setNotice] = useState<Notice>(null);
  const [indexResponse, setIndexResponse] = useState<IndexExampleResponse | null>(null);
  const analysisLock = useRef(false);
  const generationLock = useRef(false);
  const indexLock = useRef(false);

  const analysisIsCurrent = analysis !== null && analysisSource === sourceCode;
  const capabilitiesAreCurrent = capabilities !== null && capabilitiesSource === sourceCode;
  const supportedTestTypes = capabilitiesAreCurrent
    ? capabilities.supported_test_types.filter((testType) => {
        if (testType === "integration") {
          return capabilities.integration_functions.includes(functionName);
        }
        if (testType === "api") {
          return capabilities.routes.some((route) => route.handler === functionName && route.app_name);
        }
        return true;
      })
    : ["unit", "edge_case"] as TestType[];
  const functions = analysisIsCurrent ? analysis.functions : [];
  useEffect(() => {
    void refreshHealth();
  }, []);

  async function refreshHealth() {
    setRefreshing(true);
    setRagHealth((current) => ({ ...current, loading: true, error: null }));
    setAstHealth((current) => ({ ...current, loading: true, error: null }));

    const [rag, ast] = await Promise.allSettled([getRagHealth(), getAstHealth()]);
    if (rag.status === "fulfilled") {
      setRagHealth({ loading: false, data: rag.value, error: null });
    } else {
      setRagHealth({ loading: false, data: null, error: errorMessage(rag.reason) });
    }
    if (ast.status === "fulfilled") {
      setAstHealth({ loading: false, data: ast.value, error: null });
    } else {
      setAstHealth({ loading: false, data: null, error: errorMessage(ast.reason) });
    }
    setRefreshing(false);
  }

  function notify(message: string, kind: "success" | "error" | "info" = "info") {
    setNotice({ message, kind });
  }

  function handleSourceChange(value: string) {
    setSourceCode(value);
    setSelectedTestTypes(["unit"]);
  }

  async function handleFileChange(file: File | undefined) {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".py")) {
      notify("Sélectionne un fichier Python avec l’extension .py.", "error");
      return;
    }
    try {
      const text = await file.text();
      setSourceFile(file);
      setUploadedContent(text);
      setSourceCode(text);
      setAnalysis(null);
      setAnalysisSource("");
      setCapabilities(null);
      setCapabilitiesSource("");
      setSelectedTestTypes(["unit"]);
      setFunctionName("");
      notify(`${file.name} chargé dans l’éditeur.`, "success");
    } catch {
      notify("Impossible de lire ce fichier. Vérifie son encodage UTF-8.", "error");
    }
  }

  async function handleAnalyze() {
    if (analysisLock.current) return;
    if (!sourceCode.trim()) {
      notify("Ajoute du code Python avant de lancer l’analyse.", "error");
      return;
    }
    analysisLock.current = true;
    setAnalyzing(true);
    setNotice(null);
    try {
      const [analysisResult, capabilityResult] = await Promise.allSettled([
        sourceFile && sourceCode === uploadedContent
          ? analyzeFile(sourceFile)
          : analyzeText(sourceCode),
        analyzeCapabilities(sourceCode),
      ]);
      if (analysisResult.status === "rejected") throw analysisResult.reason;
      const response = analysisResult.value;
      setAnalysis(response);
      setAnalysisSource(sourceCode);
      if (capabilityResult.status === "fulfilled") {
        setCapabilities(capabilityResult.value);
        setCapabilitiesSource(sourceCode);
        setSelectedTestTypes((current) => {
          const retained = current.filter((value) =>
            capabilityResult.value.supported_test_types.includes(value),
          );
          return retained.length ? retained : ["unit"];
        });
      } else {
        setCapabilities(null);
        setCapabilitiesSource("");
      }
      if (!response.functions.some((item) => item.name === functionName)) {
        setFunctionName(response.functions[0]?.name ?? "");
      }
      notify(
        capabilityResult.status === "fulfilled"
          ? `${response.function_count} fonction(s) et capacités de test analysées.`
          : `${response.function_count} fonction(s) AST retournée(s), mais les capacités de test n’ont pas pu être déterminées.`,
        capabilityResult.status === "fulfilled" ? "success" : "info",
      );
    } catch (error) {
      notify(errorMessage(error), "error");
    } finally {
      analysisLock.current = false;
      setAnalyzing(false);
    }
  }

  function selectFunction(functionInfo: AstFunction) {
    setFunctionName(functionInfo.name);
    const lines = sourceCode.split(/\r?\n/);
    const functionCode = lines
      .slice(functionInfo.line_start - 1, functionInfo.line_end)
      .join("\n");
    const signature = functionCode.split(/\r?\n/).find((line) => line.trim())?.trim() ?? "";
    setIndexForm((current) => ({
      ...current,
      function_name: functionInfo.name,
      function_signature: signature,
      function_code: functionCode,
      test_code:
        result?.function_name === functionInfo.name
          ? result.final_test_code
          : current.test_code,
    }));
    notify(`${functionInfo.name} sélectionnée pour la génération.`, "success");
  }

  async function handleGenerate(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (generationLock.current) return;
    if (!sourceCode.trim()) {
      notify("Le code source est vide.", "error");
      return;
    }
    if (!functionName.trim()) {
      notify("Sélectionne une fonction après l’analyse AST ou saisis son nom.", "error");
      return;
    }

    generationLock.current = true;
    setGenerating(true);
    const requestedTestTypes = selectedTestTypes.filter((testType) =>
      supportedTestTypes.includes(testType),
    );
    if (requestedTestTypes.length === 0) requestedTestTypes.push("unit");
    setNotice({
      kind: "info",
      message: `Requête envoyée au backend ${runMutation ? "avec Mutmut" : "sans Mutmut"}. Aucun nouvel essai automatique ne sera lancé.`,
    });
    try {
      const response =
        sourceFile && sourceCode === uploadedContent
          ? await generateFromFile(
              sourceFile,
              functionName.trim(),
              maxIterations,
              runMutation,
              requestedTestTypes,
            )
          : await generateFromText(sourceCode, functionName.trim(), maxIterations, runMutation, requestedTestTypes);
      setResult(response);
      setView("results");
      notify(
        response.target_reached
          ? "Génération terminée : la cible est atteinte selon le backend."
          : "Génération terminée : la cible n’est pas atteinte selon le backend.",
        response.target_reached ? "success" : "info",
      );
      void refreshHealth();
    } catch (error) {
      const prefix =
        error instanceof ApiRequestError && error.status
          ? `HTTP ${error.status} — `
          : "";
      notify(`${prefix}${errorMessage(error)}`, "error");
    } finally {
      generationLock.current = false;
      setGenerating(false);
    }
  }

  const [indexForm, setIndexForm] = useState<IndexExampleRequest>({
    function_name: "",
    function_signature: "",
    function_code: "",
    test_code: "",
    test_type: "unit",
    metadata: {},
  });

  async function handleIndex(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (indexLock.current) return;
    indexLock.current = true;
    setIndexing(true);
    setNotice(null);
    try {
      const response = await indexExample(indexForm);
      setIndexResponse(response);
      notify(
        `Exemple indexé. Le magasin contient maintenant ${response.total_indexed} exemple(s).`,
        "success",
      );
      void refreshHealth();
    } catch (error) {
      const prefix =
        error instanceof ApiRequestError && error.status
          ? `HTTP ${error.status} — `
          : "";
      notify(`${prefix}${errorMessage(error)}`, "error");
    } finally {
      indexLock.current = false;
      setIndexing(false);
    }
  }

  function renderDashboard() {
    return (
      <div className="page-stack">
        <section className="hero-panel">
          <div className="hero-copy">
            <div className="eyebrow light-eyebrow">PYTHON TESTING</div>
            <h2>Generate and evaluate<br />Python tests.</h2>
            <p>
              Analyze Python code, generate tests, and review execution and coverage results.
            </p>
            <button
              type="button"
              className="button button-light"
              onClick={() => setView("analysis")}
            >
              Analyze code <span aria-hidden="true">→</span>
            </button>
          </div>
          <div className="hero-mark" aria-hidden="true">
            <div className="orbit orbit-one" />
            <div className="orbit orbit-two" />
            <div className="orbit-core">TF</div>
            <span className="orbit-node node-a">AST</span>
            <span className="orbit-node node-b">RAG</span>
            <span className="orbit-node node-c">TEST</span>
          </div>
        </section>

        <section className="health-grid">
          <article className="panel health-card">
            <div className="health-card-icon">R</div>
            <div className="health-card-copy">
              <span className="stat-label">Test API · :8100</span>
              <strong>{ragHealth.loading ? "Checking…" : ragHealth.data?.status === "ok" ? "Connected" : "Unavailable"}</strong>
              <span className="muted small">
                Model provider: {ragHealth.data?.llm_provider ?? "—"}
              </span>
            </div>
            <span className={`service-led ${ragHealth.loading ? "led-loading" : ragHealth.data?.status === "ok" ? "led-online" : "led-offline"}`} />
          </article>
          <article className="panel health-card">
            <div className="health-card-icon icon-violet">A</div>
            <div className="health-card-copy">
              <span className="stat-label">Analysis API · :8000</span>
              <strong>{astHealth.loading ? "Checking…" : astHealth.data?.status === "ok" ? "Connected" : "Unavailable"}</strong>
              <span className="muted small">
                {ragHealth.data
                  ? `Test API access: ${ragHealth.data.ast_service_reachable ? "Available" : "Unavailable"}`
                  : "Python code analysis"}
              </span>
            </div>
            <span className={`service-led ${astHealth.loading ? "led-loading" : astHealth.data?.status === "ok" ? "led-online" : "led-offline"}`} />
          </article>
          <article className="panel health-card examples-card">
            <div className="health-card-icon icon-amber">↗</div>
            <div className="health-card-copy">
              <span className="stat-label">Saved examples</span>
              <strong>{ragHealth.data?.indexed_examples ?? "—"}</strong>
              <span className="muted small">Available for retrieval</span>
            </div>
          </article>
        </section>

        <div className="notice notice-info">
          <span className="notice-mark">i</span>
          <p>
            Generation requests use the configured provider and may consume API quota.
          </p>
          <button
            type="button"
            className="button button-quiet"
            disabled={refreshing}
            onClick={() => void refreshHealth()}
          >
            {refreshing ? "Refreshing…" : "Refresh"}
          </button>
        </div>

        <section className="panel pipeline-panel">
          <div className="section-heading">
            <div>
              <div className="eyebrow">WORKFLOW</div>
              <h2>Test generation process</h2>
            </div>
          </div>
          <div className="pipeline-steps">
            {[
              ["01", "Analyze", "Identify functions and branches."],
              ["02", "Retrieve", "Find relevant saved examples."],
              ["03", "Generate", "Create pytest tests with the configured model."],
              ["04", "Evaluate", "Run tests and measure coverage."],
            ].map(([number, title, detail], index) => (
              <div className="pipeline-step" key={number}>
                <span className="step-number">{number}</span>
                <div>
                  <strong>{title}</strong>
                  <p>{detail}</p>
                </div>
                {index < 3 && <span className="step-arrow" aria-hidden="true">→</span>}
              </div>
            ))}
          </div>
        </section>
      </div>
    );
  }

  function renderAnalysis() {
    return (
      <div className="page-stack">
        <section className="panel">
          <div className="section-heading">
            <div>
              <div className="eyebrow">SOURCE CODE</div>
              <h2>Python source</h2>
              <p className="section-description">
                Paste code or upload a .py file to analyze.
              </p>
            </div>
            <button
              type="button"
              className="button button-secondary"
              onClick={() => {
                setSourceFile(null);
                setUploadedContent("");
                handleSourceChange(sampleCode);
                setAnalysis(null);
                setAnalysisSource("");
                setCapabilities(null);
                setCapabilitiesSource("");
              }}
            >
              Load sample
            </button>
          </div>
          <div className="editor-toolbar">
            <span className="file-indicator"><span className="python-dot">Py</span>{sourceFile?.name ?? "source.py"}</span>
            <label className="button button-secondary upload-button">
              Upload .py
              <input
                type="file"
                accept=".py,text/x-python"
                onChange={(event) => void handleFileChange(event.target.files?.[0])}
              />
            </label>
          </div>
          <CodeEditor
            label="Python source code"
            value={sourceCode}
            onChange={handleSourceChange}
            placeholder="Paste your Python function here…"
            rows={19}
          />
          {analysis && !analysisIsCurrent && (
            <div className="inline-warning">
              Le code a changé depuis la dernière analyse. Relance l’analyse pour actualiser les fonctions et branches.
            </div>
          )}
          <div className="form-footer">
            <span className="muted small">
              {sourceCode.split(/\r?\n/).length} lignes · l’analyse n’appelle pas Gemini
            </span>
            <button
              type="button"
              className="button button-primary"
              disabled={analyzing || !sourceCode.trim()}
              onClick={() => void handleAnalyze()}
            >
              {analyzing ? <><span className="spinner" /> Analyzing…</> : "Analyze source"}
            </button>
          </div>
        </section>

        {analysisIsCurrent && analysis && (
          <>
            <AstResults
              analysis={analysis}
              selectedFunction={functionName}
              onSelectFunction={selectFunction}
            />
            {capabilitiesAreCurrent && (
              <section className="panel capability-panel">
                <div className="eyebrow">DETECTED CAPABILITIES</div>
                <h2>Available test categories</h2>
                <div className="capability-chips">
                  {capabilities.supported_test_types.map((testType) => (
                    <span className="status-pill status-neutral" key={testType}>{testType}</span>
                  ))}
                </div>
                <h3>FastAPI routes</h3>
                {capabilities.routes.length ? (
                  <ul className="branch-list">
                    {capabilities.routes.map((route) => (
                      <li key={`${route.method}-${route.path}-${route.handler}`}>
                        <span className="branch-kind">{route.method}</span>
                        <code>{route.path}</code>
                        <span className="muted">{route.handler}</span>
                      </li>
                    ))}
                  </ul>
                ) : <p className="muted no-margin">No statically detectable FastAPI routes.</p>}
              </section>
            )}
            <div className="action-strip">
              <div>
                <strong>{functionName || "Select a function"}</strong>
                <span className="muted small">Function selected for the next step</span>
              </div>
              <button
                type="button"
                className="button button-primary"
                disabled={!functionName}
                onClick={() => setView("generation")}
              >
                Continue to generation <span aria-hidden="true">→</span>
              </button>
            </div>
          </>
        )}
      </div>
    );
  }

  function renderGeneration() {
    return (
      <div className="page-stack">
        <section className="panel">
          <div className="section-heading">
            <div>
              <div className="eyebrow">BACKEND PIPELINE</div>
              <h2>Generation settings</h2>
              <p className="section-description">
                The request analyzes the source, retrieves examples, generates tests, then runs pytest and coverage.
              </p>
            </div>
            <span className="status-pill status-neutral">
              {ragHealth.data?.llm_provider ? `Provider: ${ragHealth.data.llm_provider}` : "Provider unavailable"}
            </span>
          </div>

          <form onSubmit={(event) => void handleGenerate(event)}>
            <div className="field-grid">
              <label className="field">
                <span>Function</span>
                {functions.length ? (
                  <select
                    value={functions.some((item) => item.name === functionName) ? functionName : ""}
                    onChange={(event) => setFunctionName(event.target.value)}
                  >
                    <option value="">Select an analyzed function</option>
                    {functions.map((item) => (
                      <option key={`${item.name}-${item.line_start}`} value={item.name}>
                        {item.name}
                      </option>
                    ))}
                  </select>
                ) : (
                  <input
                    value={functionName}
                    onChange={(event) => setFunctionName(event.target.value)}
                    placeholder="e.g. calculate_total_price"
                  />
                )}
                {analysis && !analysisIsCurrent && (
                  <small className="field-hint">AST results are stale; reanalyze or enter the function name manually.</small>
                )}
              </label>
              <label className="field">
                <span>Maximum attempts</span>
                <select
                  value={maxIterations}
                  onChange={(event) => setMaxIterations(Number(event.target.value))}
                >
                  {Array.from({ length: 10 }, (_, index) => index + 1).map((count) => (
                    <option value={count} key={count}>{count} iteration{count > 1 ? "s" : ""}</option>
                  ))}
                </select>
              </label>
            </div>

            <fieldset className="test-type-fieldset">
              <legend>Test types</legend>
              <p className="test-type-intro">
                Select the test categories to include.
              </p>
              <div className="test-type-grid">
                {(["unit", "integration", "api", "edge_case"] as TestType[]).map((testType) => {
                  const available = supportedTestTypes.includes(testType);
                  const selected = available && selectedTestTypes.includes(testType);
                  const status = available
                    ? "Ready"
                    : capabilitiesAreCurrent
                      ? "Not found"
                      : "Analyze first";
                  const statusClass = available
                    ? "test-type-status-ready"
                    : capabilitiesAreCurrent
                      ? "test-type-status-unavailable"
                      : "";
                  return (
                    <label
                      className={`test-type-option${selected ? " test-type-selected" : ""}${available ? "" : " test-type-disabled"}`}
                      key={testType}
                    >
                      <input
                        type="checkbox"
                        checked={selected}
                        disabled={!available || (selected && selectedTestTypes.length === 1)}
                        onChange={(event) => {
                          setSelectedTestTypes((current) =>
                            event.target.checked
                              ? [...current, testType]
                              : current.filter((value) => value !== testType),
                          );
                        }}
                        aria-label={testTypeDetails[testType].title}
                      />
                      <span className="test-type-copy">
                        <span className="test-type-heading">
                          <strong>{testTypeDetails[testType].title}</strong>
                          <span className={`test-type-status ${statusClass}`}>
                              {status}
                          </span>
                        </span>
                        <small>{testTypeDetails[testType].description}</small>
                      </span>
                    </label>
                  );
                })}
              </div>
              <p className="test-type-note">
                API tests require a statically detected FastAPI route. Analyze the source to check category availability.
              </p>
            </fieldset>

            <div className="mutation-option">
              <label className="checkbox-control">
                <input
                  type="checkbox"
                  checked={runMutation}
                  onChange={(event) => setRunMutation(event.target.checked)}
                />
                <span className="custom-checkbox" />
                <span>
                  <strong>Run mutation testing</strong>
                  <small>Mutmut may significantly increase execution time.</small>
                </span>
              </label>
            </div>

            <div className="source-review">
              <div className="source-review-heading">
                <div>
                  <span className="eyebrow">SOURCE</span>
                  <span className="muted small">
                    {sourceCode.split(/\r?\n/).length} lines
                    {sourceFile && sourceCode === uploadedContent ? ` · ${sourceFile.name}` : " · editable text"}
                  </span>
                </div>
                <button type="button" className="text-button" onClick={() => setView("analysis")}>
                  Edit source
                </button>
              </div>
              <CodeEditor
                label="Python source to submit for generation"
                value={sourceCode}
                onChange={handleSourceChange}
                rows={14}
              />
            </div>

            <div className="form-footer generation-footer">
              <span className="muted small">
                Requests may use API quota. Failed requests are not retried automatically.
              </span>
              <button
                type="submit"
                className="button button-primary button-generate"
                disabled={generating || !sourceCode.trim()}
              >
                {generating ? <><span className="spinner" /> Waiting for backend…</> : "Generate tests"}
              </button>
            </div>
          </form>
        </section>
      </div>
    );
  }

  function renderKnowledge() {
    return (
      <div className="page-stack">
        <div className="notice notice-warning">
          <span className="notice-mark">!</span>
          <p>
            Tests run before examples are saved. Indexing uses the configured embedding provider and may consume API quota.
          </p>
        </div>
        <section className="panel">
          <div className="section-heading">
            <div>
              <div className="eyebrow">POST /index/example</div>
              <h2>Add a test example</h2>
              <p className="section-description">
                Saved examples can be retrieved during test generation.
              </p>
            </div>
            <div className="knowledge-count">
              <span className="stat-label">Saved examples</span>
              <strong>{ragHealth.data?.indexed_examples ?? "—"}</strong>
              <span className="muted small">In the example store</span>
            </div>
          </div>

          <form className="index-form" onSubmit={(event) => void handleIndex(event)}>
            <div className="field-grid">
              <label className="field">
                <span>Function name</span>
                <input
                  required
                  value={indexForm.function_name}
                  onChange={(event) => setIndexForm({ ...indexForm, function_name: event.target.value })}
                  placeholder="calculate_total_price"
                />
              </label>
              <label className="field">
                <span>Function signature</span>
                <input
                  required
                  value={indexForm.function_signature}
                  onChange={(event) => setIndexForm({ ...indexForm, function_signature: event.target.value })}
                  placeholder="def calculate_total_price(price, quantity):"
                />
              </label>
              <label className="field">
                <span>Test type</span>
                <select
                  value={indexForm.test_type}
                  onChange={(event) => setIndexForm({ ...indexForm, test_type: event.target.value as TestType })}
                >
                  <option value="unit">Unit</option>
                  <option value="integration">Integration</option>
                  <option value="api">API</option>
                  <option value="edge_case">Edge case</option>
                </select>
              </label>
            </div>
            <label className="field">
              <span>Function code</span>
              <CodeEditor
                label="Function code for indexing"
                value={indexForm.function_code}
                onChange={(value) => setIndexForm({ ...indexForm, function_code: value })}
                placeholder="Paste the function implementation…"
                rows={9}
              />
            </label>
            <label className="field">
              <span>Associated pytest code</span>
              <CodeEditor
                label="Associated tests for indexing"
                value={indexForm.test_code}
                onChange={(value) => setIndexForm({ ...indexForm, test_code: value })}
                placeholder="Paste the tests you want to keep as a retrieval example…"
                rows={12}
              />
            </label>
            <div className="form-footer">
              <span className="muted small">Tests are validated before the example is saved.</span>
              <button type="submit" className="button button-primary" disabled={indexing}>
                {indexing ? <><span className="spinner" /> Indexing…</> : "Index example"}
              </button>
            </div>
          </form>
        </section>

        {indexResponse && (
          <section className="panel index-result">
            <div className="eyebrow">RESULT</div>
            <h2>Example saved</h2>
            <dl className="response-grid">
              <div><dt>status</dt><dd>{indexResponse.status}</dd></div>
              <div><dt>chunk_id</dt><dd className="mono-break">{indexResponse.chunk_id}</dd></div>
              <div><dt>total_indexed</dt><dd>{indexResponse.total_indexed}</dd></div>
            </dl>
          </section>
        )}
      </div>
    );
  }

  const copy = pageCopy[view];

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand-lockup">
          <div className="brand-symbol">TF</div>
          <div className="brand-text">
            <strong>TestForge <span>AI</span></strong>
            <small>PYTHON TEST WORKSPACE</small>
          </div>
        </div>
        <div className="sidebar-label">WORKSPACE</div>
        <nav className="sidebar-nav" aria-label="Main navigation">
          {navigation.map((item) => (
            <button
              type="button"
              className={`nav-item ${view === item.id ? "nav-item-active" : ""}`}
              key={item.id}
              onClick={() => setView(item.id)}
            >
              <span className="nav-number">{item.short}</span>
              <span>{item.label}</span>
              {item.id === "results" && result && <span className="nav-ready" />}
            </button>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <div className="sidebar-label">BACKEND CONNECTIONS</div>
          <StatusIndicator label="RAG API" service={ragHealth} />
          <StatusIndicator label="AST API" service={astHealth} />
          <p className="sidebar-footnote">
            Local services · 8100 / 8000
          </p>
        </div>
      </aside>

      <main className="main-shell">
        <header className="topbar">
          <div className="breadcrumb">
            <span>TestForge AI</span><span className="breadcrumb-divider">/</span><strong>{copy.title}</strong>
          </div>
          <div className="topbar-right">
            <span className="environment-badge"><span /> LOCAL ENVIRONMENT</span>
            <button
              type="button"
              className="avatar-button"
              aria-label="Open dashboard"
              onClick={() => setView("dashboard")}
            >
              SF
            </button>
          </div>
        </header>

        <div className="workspace">
          <div className="page-header">
            <div>
              <div className="eyebrow">{copy.eyebrow}</div>
              <h1>{copy.title}</h1>
              <p>{copy.subtitle}</p>
            </div>
            <div className="page-header-actions">
              {view !== "dashboard" && (
                <button type="button" className="button button-secondary" onClick={() => void refreshHealth()} disabled={refreshing}>
                  {refreshing ? "Checking…" : "Check services"}
                </button>
              )}
            </div>
          </div>

          {notice && (
            <div className={`notice notice-${notice.kind}`} role={notice.kind === "error" ? "alert" : "status"}>
              <span className="notice-mark">{notice.kind === "error" ? "!" : notice.kind === "success" ? "✓" : "i"}</span>
              <p>{notice.message}</p>
              <button type="button" className="notice-close" aria-label="Dismiss notification" onClick={() => setNotice(null)}>×</button>
            </div>
          )}

          {view === "dashboard" && renderDashboard()}
          {view === "analysis" && renderAnalysis()}
          {view === "generation" && renderGeneration()}
          {view === "results" && (
            result ? (
              <ResultsPanel result={result} onNotice={(message, kind) => notify(message, kind)} />
            ) : (
              <section className="panel empty-state">
                <div className="empty-icon">◎</div>
                <h2>No results yet</h2>
                <p>Generate tests to view the test code, execution results and coverage.</p>
                <button type="button" className="button button-primary" onClick={() => setView("generation")}>
                  Generate tests
                </button>
              </section>
            )
          )}
          {view === "knowledge" && renderKnowledge()}

          <footer className="workspace-footer">
            <span>TestForge AI <span className="footer-dot">·</span> Python test generation</span>
            <span>Local services</span>
          </footer>
        </div>
      </main>
    </div>
  );
}
