from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from zhiweave.models import (
    EvidenceSpan,
    GraphVersion,
    KnowledgeNode,
    KnowledgeNodeKind,
    Relation,
    RelationType,
    ReviewAction,
    ReviewEntityType,
    ReviewEvent,
    Section,
)


TEXTBOOK_ID = "a" * 64
NOW = datetime.now(timezone.utc)


def make_graph() -> GraphVersion:
    section = Section(
        id="section_1",
        textbook_id=TEXTBOOK_ID,
        title="集合",
        level=1,
        start_page=1,
        end_page=8,
    )
    evidence = EvidenceSpan(
        id="evidence_1",
        textbook_id=TEXTBOOK_ID,
        page_number=2,
        quote="元素与集合之间用属于关系表示。",
        start_char=0,
        end_char=15,
    )
    element = KnowledgeNode(
        id="node_element",
        textbook_id=TEXTBOOK_ID,
        section_id=section.id,
        kind=KnowledgeNodeKind.CONCEPT,
        title="元素",
        content="集合中的研究对象。",
        evidence_ids=[evidence.id],
    )
    set_node = KnowledgeNode(
        id="node_set",
        textbook_id=TEXTBOOK_ID,
        section_id=section.id,
        kind=KnowledgeNodeKind.CONCEPT,
        title="集合",
        content="确定对象组成的整体。",
        evidence_ids=[evidence.id],
    )
    relation = Relation(
        id="relation_1",
        textbook_id=TEXTBOOK_ID,
        source_node_id=element.id,
        target_node_id=set_node.id,
        type=RelationType.PART_OF,
        evidence_ids=[evidence.id],
    )
    review = ReviewEvent(
        id="review_1",
        entity_type=ReviewEntityType.RELATION,
        entity_id=relation.id,
        action=ReviewAction.APPROVE,
        reviewer="teacher",
        created_at=NOW,
    )
    return GraphVersion(
        id="graph_1",
        textbook_id=TEXTBOOK_ID,
        version=1,
        sections=[section],
        nodes=[element, set_node],
        relations=[relation],
        evidences=[evidence],
        review_events=[review],
        created_at=NOW,
    )


def test_graph_accepts_consistent_relationships_evidence_and_reviews():
    graph = make_graph()

    assert graph.relations[0].source_node_id == "node_element"
    assert graph.review_events[0].entity_id == "relation_1"


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("source_node_id", "missing_node", "missing source node"),
        ("target_node_id", "node_element", "self-loop"),
    ],
)
def test_graph_rejects_invalid_relation_references(field, value, message):
    payload = make_graph().model_dump()
    payload["relations"][0][field] = value

    with pytest.raises(ValidationError, match=message):
        GraphVersion.model_validate(payload)


def test_graph_rejects_missing_evidence_reference():
    payload = make_graph().model_dump()
    payload["nodes"][0]["evidence_ids"] = ["missing_evidence"]

    with pytest.raises(ValidationError, match="references missing evidence"):
        GraphVersion.model_validate(payload)


def test_graph_rejects_duplicate_semantic_edge():
    payload = make_graph().model_dump()
    duplicate = dict(payload["relations"][0])
    duplicate["id"] = "relation_2"
    payload["relations"].append(duplicate)

    with pytest.raises(ValidationError, match="duplicate graph relation"):
        GraphVersion.model_validate(payload)


def test_graph_rejects_review_of_missing_entity():
    payload = make_graph().model_dump()
    payload["review_events"][0]["entity_id"] = "missing_relation"

    with pytest.raises(ValidationError, match="references missing relation"):
        GraphVersion.model_validate(payload)
