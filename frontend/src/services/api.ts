import type {
  AstAnalysis,
  GenerateTestsResponse,
  HealthResponse,
  IndexExampleRequest,
  IndexExampleResponse,
  SourceCapabilities,
  TestType,
} from "../types/api";

const ragBaseUrl = (import.meta.env.VITE_RAG_API_URL || "http://localhost:8100").replace(/\/+$/, "");
const astBaseUrl = (import.meta.env.VITE_AST_API_URL || "http://localhost:8000").replace(/\/+$/, "");

export class ApiRequestError extends Error {
  readonly status?: number;

  constructor(message: string, status?: number) {
    super(message);
    this.name = "ApiRequestError";
    this.status = status;
  }
}

function formatDetail(detail: unknown): string {
  if (typeof detail === "string") {
    return detail;
  }
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        if (typeof item === "object" && item !== null && "msg" in item) {
          const entry = item as { loc?: unknown[]; msg: unknown };
          const location = Array.isArray(entry.loc) ? `${entry.loc.join(".")}: ` : "";
          return `${location}${String(entry.msg)}`;
        }
        return JSON.stringify(item);
      })
      .join("; ");
  }
  return detail === undefined ? "" : JSON.stringify(detail);
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, init);
  } catch {
    throw new ApiRequestError(
      `Connexion impossible à ${new URL(url).host}. Vérifie que le service est démarré et accessible depuis le navigateur (CORS).`,
    );
  }

  const rawBody = await response.text();
  let body: unknown;
  try {
    body = rawBody ? JSON.parse(rawBody) : undefined;
  } catch {
    body = rawBody;
  }

  if (!response.ok) {
    const detail =
      typeof body === "object" && body !== null && "detail" in body
        ? formatDetail((body as { detail: unknown }).detail)
        : typeof body === "string"
          ? body
          : "";
    throw new ApiRequestError(
      detail || `La requête a échoué avec le statut HTTP ${response.status}.`,
      response.status,
    );
  }

  return body as T;
}

export async function getRagHealth(): Promise<HealthResponse> {
  return requestJson<HealthResponse>(`${ragBaseUrl}/health`);
}

export async function getAstHealth(): Promise<HealthResponse> {
  return requestJson<HealthResponse>(`${astBaseUrl}/health`);
}

export async function analyzeText(code: string): Promise<AstAnalysis> {
  return requestJson<AstAnalysis>(`${astBaseUrl}/analyze/text`, {
    method: "POST",
    headers: { "Content-Type": "text/plain" },
    body: code,
  });
}

export async function analyzeCapabilities(code: string): Promise<SourceCapabilities> {
  return requestJson<SourceCapabilities>(`${ragBaseUrl}/analyze/capabilities`, {
    method: "POST",
    headers: { "Content-Type": "text/plain" },
    body: code,
  });
}

export async function analyzeFile(file: File): Promise<AstAnalysis> {
  const form = new FormData();
  form.append("file", file);
  return requestJson<AstAnalysis>(`${astBaseUrl}/analyze/file`, {
    method: "POST",
    body: form,
  });
}

export async function generateFromText(
  code: string,
  functionName: string,
  maxIterations: number,
  runMutation: boolean,
  testTypes: TestType[] = ["unit"],
): Promise<GenerateTestsResponse> {
  const query = new URLSearchParams({
    function_name: functionName,
    max_iterations: String(maxIterations),
    run_mutation: String(runMutation),
  });
  testTypes.forEach((testType) => query.append("test_types", testType));
  return requestJson<GenerateTestsResponse>(`${ragBaseUrl}/generate-tests/text?${query}`, {
    method: "POST",
    headers: { "Content-Type": "text/plain" },
    body: code,
  });
}

export async function generateFromFile(
  file: File,
  functionName: string,
  maxIterations: number,
  runMutation: boolean,
  testTypes: TestType[] = ["unit"],
): Promise<GenerateTestsResponse> {
  const query = new URLSearchParams({
    function_name: functionName,
    max_iterations: String(maxIterations),
    run_mutation: String(runMutation),
  });
  testTypes.forEach((testType) => query.append("test_types", testType));
  const form = new FormData();
  form.append("file", file);
  return requestJson<GenerateTestsResponse>(
    `${ragBaseUrl}/generate-tests/file?${query}`,
    {
      method: "POST",
      body: form,
    },
  );
}

export async function indexExample(
  payload: IndexExampleRequest,
): Promise<IndexExampleResponse> {
  return requestJson<IndexExampleResponse>(`${ragBaseUrl}/index/example`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}
