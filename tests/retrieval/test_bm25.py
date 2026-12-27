import math

import pytest

from data_rag_agent.models import Chunk, SearchFilters
from data_rag_agent.retrieval import BM25Index
from data_rag_agent.retrieval.bm25 import tokenize


def make_chunk(chunk_id: str, text: str, tags: tuple[str, ...] = ()) -> Chunk:
    return Chunk(
        id=chunk_id, doc_id=chunk_id.split(":")[0], title="", section="", text=text, position=0, tags=tags
    )


CHUNKS = [
    make_chunk("kafka:0", "Kafka transactions give exactly-once delivery between topics", ("streaming",)),
    make_chunk("kafka:1", "Consumer groups share the partitions of a topic", ("streaming",)),
    make_chunk("spark:0", "Set spark.sql.shuffle.partitions to tune the shuffle", ("batch", "tuning")),
    make_chunk("sql:0", "Join orders on customer_id before aggregating", ("sql",)),
]


def ids(index: BM25Index, query: str, filters: SearchFilters | None = None) -> list[str]:
    return [chunk_id for chunk_id, _ in index.search(query, 10, filters)]


def test_tokenize_keeps_compounds_and_parts() -> None:
    assert tokenize("Exactly-once, customer_id. v1.2!") == [
        *("exactly-once", "exactly", "once"),
        *("customer_id", "customer", "id"),
        *("v1.2", "v1", "2"),
    ]


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("exactly-once", "kafka:0"),
        ("exactly once semantics", "kafka:0"),
        ("customer_id", "sql:0"),
        ("customer", "sql:0"),
        ("spark.sql.shuffle.partitions", "spark:0"),
        ("CONSUMER groups", "kafka:1"),
    ],
)
def test_most_relevant_chunk_is_first(query: str, expected: str) -> None:
    assert ids(BM25Index(CHUNKS), query)[0] == expected


def test_title_and_section_are_searchable() -> None:
    chunk = CHUNKS[0].model_copy(update={"title": "Messaging", "section": "Guarantees"})
    index = BM25Index([chunk])
    assert ids(index, "messaging") == ids(index, "guarantees") == ["kafka:0"]


def test_score_matches_hand_computed_value() -> None:
    index = BM25Index([make_chunk("a:0", "x x y"), make_chunk("b:0", "y")], k1=1.5, b=0.75)
    # N=2, df=1 gives idf ln(2). tf=2, length 3, average 2: 2*2.5 / (2 + 1.5*(0.25 + 0.75*1.5)).
    assert index.search("x", 5) == [("a:0", pytest.approx(math.log(2) * 5 / 4.0625))]


def test_filters_apply_before_the_limit() -> None:
    index = BM25Index(CHUNKS)
    assert index.search("partitions", 1)[0][0] == "kafka:1"
    assert [i for i, _ in index.search("partitions", 1, SearchFilters(tags=["batch"]))] == ["spark:0"]


def test_filter_fields_combine_with_and_values_with_or() -> None:
    index = BM25Index(CHUNKS)
    query = "partitions topics customer"
    assert set(ids(index, query, SearchFilters(tags=["sql", "tuning"]))) == {"sql:0", "spark:0"}
    assert ids(index, query, SearchFilters(tags=["sql", "tuning"], doc_ids=["sql"])) == ["sql:0"]
    assert ids(index, query, SearchFilters(tags=["sql"], doc_ids=["kafka"])) == []


def test_ties_are_ordered_by_id() -> None:
    chunks = [make_chunk(name, "same text") for name in ("c:0", "a:0", "b:0")]
    assert ids(BM25Index(chunks), "same") == ["a:0", "b:0", "c:0"]


@pytest.mark.parametrize("query", ["", "?!", "unrelatedterm"])
def test_no_matching_term_gives_no_results(query: str) -> None:
    assert ids(BM25Index(CHUNKS), query) == []


def test_empty_corpus() -> None:
    assert ids(BM25Index([]), "kafka") == []


@pytest.mark.parametrize(("k1", "b"), [(-1.0, 0.5), (1.0, 1.5), (1.0, -0.1)])
def test_invalid_parameters(k1: float, b: float) -> None:
    with pytest.raises(ValueError, match="k1 must be"):
        BM25Index(CHUNKS, k1=k1, b=b)
