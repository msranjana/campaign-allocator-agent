"""Pydantic models for the plan the LLM submits, and the final output row."""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ScopeRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scope_id: str


class Allocation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ad_variant_id: str
    scope: ScopeRef
    allocation_usd: float = Field(ge=0)


class CreativeRec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ad_variant_id: Optional[str] = Field(description="Base ad, or null for a brand-new creative")
    element: str = Field(description="e.g. 'video opening', 'headline', 'second sentence of the copy', 'image'")
    proposed_change: str = Field(description="keep / edit / make, stated concretely")
    reference: Optional[str] = Field(None, description="Exact timestamp (00:03–00:04), image detail or copy line")
    reason: Optional[str] = None
    source_id: Optional[str] = Field(None, description="Record behind the reference: video-segment_x, ad_x, ...")


class Comparison(BaseModel):
    model_config = ConfigDict(extra="allow")
    status: Literal["analyzed", "proposed"]
    comparison_id: Optional[str] = Field(description="Recorded ab-test id for analyzed; null for proposed")
    arms: list[str]
    varied: list[str]
    held_fixed: list[str]
    finding: Optional[str] = Field(None, description="analyzed only: what both arms showed on primary and secondary")
    decision_rule: Optional[str] = Field(None, description="proposed only: the result that would change the plan")
    estimated_cost_usd: Optional[float] = None
    available_for_test_usd: Optional[float] = None
    fits_budget: Optional[bool] = None
    fits_deadline: Optional[bool] = None

    @field_validator("arms", "varied", "held_fixed")
    @classmethod
    def non_empty(cls, v: list[str]) -> list[str]:
        if not v:
            raise ValueError("must list at least one item")
        return v


class EvidenceRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: str
    detail: str


class SubmittedPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    allocations: list[Allocation]
    creative_recommendations: list[CreativeRec] = []
    comparisons: list[Comparison] = []
    evidence_refs: list[EvidenceRef]
    rationale: str = Field(min_length=10)


def inline_schema(model: type[BaseModel]) -> dict[str, Any]:
    """JSON schema with $defs inlined (simpler for tool input_schema)."""
    schema = model.model_json_schema()
    defs = schema.pop("$defs", {})

    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                return walk(defs[node["$ref"].split("/")[-1]])
            return {k: walk(v) for k, v in node.items() if k != "title"}
        if isinstance(node, list):
            return [walk(x) for x in node]
        return node

    return walk(schema)


OUTPUT_COLUMNS = ["case_id", "allocations_json", "unallocated_budget_usd", "decision_metrics_json",
                  "creative_recommendations_json", "comparisons_json", "evidence_refs_json", "rationale"]
