"""API contracts for document evidence retrieval."""
from typing import Any
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictStr

class RetrievalQueryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: StrictStr = Field(min_length=2, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)
    include_unverified: StrictBool = False
    scheme_id: StrictStr | None = Field(default=None, min_length=3, max_length=64)

class RetrievalQueryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str
    results: list[dict[str, Any]]
    result_count: int
    retrieval_method: str
    eligibility_decision_made: bool
    governance_warnings: list[dict[str, Any]]
