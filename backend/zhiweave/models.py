from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ArtifactModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


ResponseData = TypeVar("ResponseData")


class ApiResponse(ArtifactModel, Generic[ResponseData]):
    code: int = 0
    msg: str = "success"
    data: ResponseData


ARTIFACT_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$"


class HealthStatus(ArtifactModel):
    service: Literal["ZhiWeave"] = "ZhiWeave"
    status: Literal["ok"] = "ok"
    version: str = "0.1.0"


class ReviewStatus(str, Enum):
    DRAFT = "draft"
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class KnowledgeNodeKind(str, Enum):
    CONCEPT = "concept"
    PRINCIPLE = "principle"
    FORMULA = "formula"
    EXAMPLE = "example"


class RelationType(str, Enum):
    PART_OF = "part_of"
    PREREQUISITE_OF = "prerequisite_of"
    EXPLAINS = "explains"
    EXAMPLE_OF = "example_of"
    CONTRASTS_WITH = "contrasts_with"
    OFTEN_CONFUSED_WITH = "often_confused_with"


class ReviewAction(str, Enum):
    SUBMIT = "submit"
    APPROVE = "approve"
    REJECT = "reject"
    REVISE = "revise"


class ReviewEntityType(str, Enum):
    TEXTBOOK = "textbook"
    SECTION = "section"
    NODE = "node"
    RELATION = "relation"
    EVIDENCE = "evidence"
    GRAPH = "graph"


class Textbook(ArtifactModel):
    id: str = Field(pattern=r"^[0-9a-f]{64}$")
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    filename: str = Field(min_length=1)
    title: str = Field(min_length=1)
    subject: str | None = None
    grade: str | None = None
    page_count: int = Field(ge=1)
    text_page_count: int = Field(ge=0)
    text_char_count: int = Field(ge=0)
    requires_ocr: bool
    ocr_reason: Literal[
        "no_extractable_text", "very_little_extractable_text"
    ] | None = None
    created_at: datetime

    @model_validator(mode="after")
    def validate_identity_and_ocr_state(self) -> Textbook:
        if self.id != self.sha256:
            raise ValueError("textbook id must equal its SHA256 digest")
        if self.requires_ocr and self.ocr_reason is None:
            raise ValueError("requires_ocr textbooks must include an ocr_reason")
        if not self.requires_ocr and self.ocr_reason is not None:
            raise ValueError("ocr_reason is only valid when requires_ocr is true")
        if self.text_page_count > self.page_count:
            raise ValueError("text_page_count cannot exceed page_count")
        return self


class Section(ArtifactModel):
    id: str = Field(pattern=ARTIFACT_ID_PATTERN)
    textbook_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    title: str = Field(min_length=1)
    level: int = Field(ge=1)
    start_page: int = Field(ge=1)
    end_page: int = Field(ge=1)

    @model_validator(mode="after")
    def validate_page_range(self) -> Section:
        if self.end_page < self.start_page:
            raise ValueError("section end_page cannot precede start_page")
        return self


class KnowledgeNode(ArtifactModel):
    id: str = Field(pattern=ARTIFACT_ID_PATTERN)
    textbook_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    section_id: str | None = Field(default=None, pattern=ARTIFACT_ID_PATTERN)
    kind: KnowledgeNodeKind
    title: str = Field(min_length=1)
    content: str = Field(min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)
    review_status: ReviewStatus = ReviewStatus.DRAFT


class Relation(ArtifactModel):
    id: str = Field(pattern=ARTIFACT_ID_PATTERN)
    textbook_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_node_id: str = Field(pattern=ARTIFACT_ID_PATTERN)
    target_node_id: str = Field(pattern=ARTIFACT_ID_PATTERN)
    type: RelationType
    evidence_ids: list[str] = Field(default_factory=list)
    review_status: ReviewStatus = ReviewStatus.DRAFT


class EvidenceSpan(ArtifactModel):
    id: str = Field(pattern=ARTIFACT_ID_PATTERN)
    textbook_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    page_number: int = Field(ge=1)
    quote: str = Field(min_length=1)
    start_char: int | None = Field(default=None, ge=0)
    end_char: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_offsets(self) -> EvidenceSpan:
        if (self.start_char is None) != (self.end_char is None):
            raise ValueError("evidence offsets must be provided together")
        if (
            self.start_char is not None
            and self.end_char is not None
            and self.end_char <= self.start_char
        ):
            raise ValueError("evidence end_char must be greater than start_char")
        return self


class ReviewEvent(ArtifactModel):
    id: str = Field(pattern=ARTIFACT_ID_PATTERN)
    entity_type: ReviewEntityType
    entity_id: str = Field(pattern=ARTIFACT_ID_PATTERN)
    action: ReviewAction
    reviewer: str = Field(min_length=1)
    notes: str | None = None
    created_at: datetime


class GraphVersion(ArtifactModel):
    id: str = Field(pattern=ARTIFACT_ID_PATTERN)
    textbook_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    version: int = Field(ge=1)
    sections: list[Section] = Field(default_factory=list)
    nodes: list[KnowledgeNode] = Field(default_factory=list)
    relations: list[Relation] = Field(default_factory=list)
    evidences: list[EvidenceSpan] = Field(default_factory=list)
    review_events: list[ReviewEvent] = Field(default_factory=list)
    created_at: datetime

    @model_validator(mode="after")
    def validate_graph_references(self) -> GraphVersion:
        section_ids = self._unique_ids(self.sections, "section")
        node_ids = self._unique_ids(self.nodes, "node")
        relation_ids = self._unique_ids(self.relations, "relation")
        evidence_ids = self._unique_ids(self.evidences, "evidence")
        self._unique_ids(self.review_events, "review event")

        for section in self.sections:
            self._require_textbook(section.textbook_id, "section", section.id)
        for evidence in self.evidences:
            self._require_textbook(evidence.textbook_id, "evidence", evidence.id)
        for node in self.nodes:
            self._require_textbook(node.textbook_id, "node", node.id)
            if node.section_id is not None and node.section_id not in section_ids:
                raise ValueError(
                    f"node {node.id!r} references missing section {node.section_id!r}"
                )
            self._require_evidence(node.evidence_ids, evidence_ids, "node", node.id)

        edge_keys: set[tuple[str, str, RelationType]] = set()
        for relation in self.relations:
            self._require_textbook(relation.textbook_id, "relation", relation.id)
            if relation.source_node_id == relation.target_node_id:
                raise ValueError(f"relation {relation.id!r} cannot be a self-loop")
            if relation.source_node_id not in node_ids:
                raise ValueError(
                    f"relation {relation.id!r} has missing source node "
                    f"{relation.source_node_id!r}"
                )
            if relation.target_node_id not in node_ids:
                raise ValueError(
                    f"relation {relation.id!r} has missing target node "
                    f"{relation.target_node_id!r}"
                )
            self._require_evidence(
                relation.evidence_ids, evidence_ids, "relation", relation.id
            )
            edge_key = (
                relation.source_node_id,
                relation.target_node_id,
                relation.type,
            )
            if edge_key in edge_keys:
                raise ValueError(
                    "duplicate graph relation for source, target, and relation type"
                )
            edge_keys.add(edge_key)

        valid_review_targets = {
            ReviewEntityType.TEXTBOOK: {self.textbook_id},
            ReviewEntityType.SECTION: section_ids,
            ReviewEntityType.NODE: node_ids,
            ReviewEntityType.RELATION: relation_ids,
            ReviewEntityType.EVIDENCE: evidence_ids,
            ReviewEntityType.GRAPH: {self.id},
        }
        for event in self.review_events:
            if event.entity_id not in valid_review_targets[event.entity_type]:
                raise ValueError(
                    f"review event {event.id!r} references missing "
                    f"{event.entity_type.value} {event.entity_id!r}"
                )
        return self

    @staticmethod
    def _unique_ids(items: list[ArtifactModel], label: str) -> set[str]:
        identifiers = [getattr(item, "id") for item in items]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError(f"duplicate {label} id")
        return set(identifiers)

    def _require_textbook(self, textbook_id: str, label: str, item_id: str) -> None:
        if textbook_id != self.textbook_id:
            raise ValueError(
                f"{label} {item_id!r} belongs to a different textbook"
            )

    @staticmethod
    def _require_evidence(
        references: list[str], evidence_ids: set[str], label: str, item_id: str
    ) -> None:
        missing = set(references) - evidence_ids
        if missing:
            missing_ids = ", ".join(sorted(missing))
            raise ValueError(
                f"{label} {item_id!r} references missing evidence: {missing_ids}"
            )


class PageText(ArtifactModel):
    textbook_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    page_number: int = Field(ge=1)
    text: str
    char_count: int = Field(ge=0)


class TextbookDetail(ArtifactModel):
    textbook: Textbook
    sections: list[Section]


class TextbookListResponse(ArtifactModel):
    items: list[Textbook]
    total: int = Field(ge=0)

    @model_validator(mode="after")
    def validate_total(self) -> TextbookListResponse:
        if self.total != len(self.items):
            raise ValueError("total must equal the number of items")
        return self
