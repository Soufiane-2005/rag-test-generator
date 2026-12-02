export interface HealthResponse {
  status: string;
  ast_service_reachable?: boolean;
  llm_provider?: string;
  indexed_examples?: number;
}

export interface AstParameter {
  name: string;
  annotation?: string | null;
  default?: string | null;
}

export interface AstBranch {
  type: string;
  condition?: string | null;
  line: number;
}

export interface AstFunctionCall {
  name: string;
  line: number;
}

export interface AstFunction {
  name: string;
  parameters: AstParameter[];
  return_annotation?: string | null;
  docstring?: string | null;
  branches: AstBranch[];
  calls: AstFunctionCall[];
  key_tokens: string[];
  complexity: number;
  line_start: number;
  line_end: number;
}

export interface AstAnalysis {
  functions: AstFunction[];
  function_count: number;
}

export interface IterationResult {
  iteration: number;
  generated_test_code: string;
  tests_passed: number;
  tests_failed: number;
  test_output: string;
  coverage_percent: number;
  coverage_diagnostic: string;
  missing_branches: AstBranch[];
  executed_lines: number[];
  missing_lines: number[];
  branch_coverage_percent: number | null;
  covered_branches: number | null;
  total_branches: number | null;
  missing_coverage_branches: { from_line: number; to_line: number }[];
  test_counts_by_type: Record<string, number>;
  execution_error: string | null;
  duration_seconds: number | null;
}

export type TestType = "unit" | "integration" | "api" | "edge_case";

export interface SourceCapabilities {
  function_names: string[];
  routes: { method: string; path: string; handler: string; app_name: string | null }[];
  supported_test_types: TestType[];
  has_internal_calls: boolean;
  integration_functions: string[];
}

export interface GenerateTestsResponse {
  function_name: string;
  target_reached: boolean;
  final_coverage_percent: number;
  final_test_code: string;
  mutation_score: number | null;
  mutation_note: string;
  comparison_note: string;
  iterations: IterationResult[];
  test_types: TestType[];
  final_executed_lines: number[];
  final_missing_lines: number[];
  final_branch_coverage_percent: number | null;
  final_covered_branches: number | null;
  final_total_branches: number | null;
  mutation_total_mutants: number | null;
  mutation_killed_mutants: number | null;
  mutation_survived_mutants: number | null;
  mutation_other_statuses: Record<string, number>;
  mutation_results: { mutant: string; status: string }[];
}

export interface IndexExampleRequest {
  function_name: string;
  function_signature: string;
  function_code: string;
  test_code: string;
  test_type: TestType;
  metadata: Record<string, unknown>;
}

export interface IndexExampleResponse {
  status: string;
  chunk_id: string;
  total_indexed: number;
}

export interface ApiError {
  status: number;
  message: string;
}
