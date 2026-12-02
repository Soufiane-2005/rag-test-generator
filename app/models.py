"""Modèles de requête et de réponse de l'API."""

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class TestType(str, Enum):
    __test__ = False

    UNIT = "unit"
    INTEGRATION = "integration"
    API = "api"
    EDGE_CASE = "edge_case"


class IterationOut(BaseModel):
    iteration: int
    generated_test_code: str
    tests_passed: int
    tests_failed: int
    test_output: str
    coverage_percent: float
    coverage_diagnostic: str
    missing_branches: list[dict]
    executed_lines: list[int] = Field(default_factory=list)
    missing_lines: list[int] = Field(default_factory=list)
    branch_coverage_percent: Optional[float] = None
    covered_branches: Optional[int] = None
    total_branches: Optional[int] = None
    missing_coverage_branches: list[dict] = Field(default_factory=list)
    test_counts_by_type: dict[str, int] = Field(default_factory=dict)
    execution_error: Optional[str] = None
    duration_seconds: Optional[float] = None


class GenerateTestsResponse(BaseModel):
    function_name: str
    target_reached: bool
    final_coverage_percent: float
    final_test_code: str
    mutation_score: Optional[float] = None
    mutation_note: str = ""
    comparison_note: str = ""
    iterations: list[IterationOut]
    test_types: list[TestType] = Field(default_factory=lambda: [TestType.UNIT])
    final_executed_lines: list[int] = Field(default_factory=list)
    final_missing_lines: list[int] = Field(default_factory=list)
    final_branch_coverage_percent: Optional[float] = None
    final_covered_branches: Optional[int] = None
    final_total_branches: Optional[int] = None
    mutation_total_mutants: Optional[int] = None
    mutation_killed_mutants: Optional[int] = None
    mutation_survived_mutants: Optional[int] = None
    mutation_other_statuses: dict[str, int] = Field(default_factory=dict)
    mutation_results: list[dict] = Field(default_factory=list)


class IndexExampleRequest(BaseModel):
    function_name: str
    function_signature: str
    function_code: str
    test_code: str = Field(..., description="Le test pytest validé pour cette fonction.")
    test_type: TestType = TestType.UNIT
    metadata: dict = Field(default_factory=dict)
