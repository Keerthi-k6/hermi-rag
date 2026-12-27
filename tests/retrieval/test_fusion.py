import pytest

from data_rag_agent.retrieval import reciprocal_rank_fusion


def test_hand_computed_scores() -> None:
    fused = reciprocal_rank_fusion([["a", "b", "c"], ["b", "d"]], k=60)
    assert fused == [
        ("b", pytest.approx(0.0325224749)),  # 1/62 + 1/61
        ("a", pytest.approx(0.0163934426)),  # 1/61
        ("d", pytest.approx(0.0161290323)),  # 1/62
        ("c", pytest.approx(0.0158730159)),  # 1/63
    ]


def test_k_changes_the_order() -> None:
    rankings = [["a", "x", "b"], ["y", "z", "b"]]
    # k=0: a = 1, b = 2/3. k=60: a = 1/61, b = 2/63.
    assert reciprocal_rank_fusion(rankings, k=0)[0] == ("a", 1.0)
    assert reciprocal_rank_fusion(rankings, k=60)[0] == ("b", pytest.approx(2 / 63))


def test_ties_are_ordered_by_id() -> None:
    assert [item for item, _ in reciprocal_rank_fusion([["b", "a"], ["a", "b"]])] == ["a", "b"]
    assert [item for item, _ in reciprocal_rank_fusion([["z"], ["y"]])] == ["y", "z"]


def test_empty_rankings() -> None:
    assert reciprocal_rank_fusion([]) == []
    assert [item for item, _ in reciprocal_rank_fusion([[], ["a"]])] == ["a"]


def test_negative_k() -> None:
    with pytest.raises(ValueError, match="k must be"):
        reciprocal_rank_fusion([["a"]], k=-1)
