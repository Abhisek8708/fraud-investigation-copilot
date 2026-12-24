from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Action = Literal["close_genuine", "monitor", "block_card"]


class Triage(BaseModel):
    priority: Literal["low", "medium", "high"]
    requires_supervisor: bool
    reason: str


class RiskVerdict(BaseModel):
    action: Action = Field(description="close_genuine, monitor or block_card")
    confidence: float = Field(ge=0, le=1)
    ring_suspected: bool = Field(description="True if the card looks part of a coordinated fraud ring")
    key_evidence: list[str] = Field(description="3-5 short facts from the evidence that drove the decision")
    rationale: str = Field(description="Two or three sentences explaining the decision")


class CaseNote(BaseModel):
    summary: str = Field(description="Case note for the audit file, 80-140 words, facts from the evidence only")


class Decision(BaseModel):
    decision: Literal["approve", "reject"]
    user: str
    role: Literal["analyst", "supervisor"]
    note: str | None = None
    reason: str | None = None
