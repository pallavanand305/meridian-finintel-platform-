from ml.evaluation.retrieval_eval import run


async def test_graph_expansion_beats_vector_only_on_multihop():
    result = await run(k=1)
    assert result["num_cases"] >= 2
    assert result["graph_expanded"]["recall@1"] > result["vector_only"]["recall@1"]
    assert result["graph_expanded"]["recall@1"] == 1.0
    assert result["delta"]["recall@1"] > 0
