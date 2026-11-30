from dataclasses import dataclass


@dataclass(frozen=True)
class GraphNode:
    agent: str
    deps: tuple[str, ...] = ()
    timeout_s: float = 60.0
    retries: int = 1


def build_graph(
    intent_types: set[str],
    has_documents: bool = False,
) -> list[GraphNode]:
    """Map classified intents to an execution DAG per Section 7.1."""
    if not intent_types:
        return []

    if intent_types == {"search_retrieval"}:
        return [GraphNode(agent="search")]

    if intent_types <= {"data_analysis", "visualization_request"}:
        return [GraphNode(agent="analyst")]

    if intent_types == {"research_benchmarking"}:
        return [GraphNode(agent="research")]

    if intent_types == {"strategy_generation"}:
        if has_documents:
            return [
                GraphNode(agent="search"),
                GraphNode(agent="strategy", deps=("search",)),
            ]
        return [GraphNode(agent="strategy")]

    # Combined data_analysis + strategy_generation (and optional search/research)
    nodes: list[GraphNode] = []
    analyst_deps: list[str] = []
    strategy_deps: list[str] = []

    if has_documents or "search_retrieval" in intent_types:
        nodes.append(GraphNode(agent="search"))
        analyst_deps.append("search")

    if "data_analysis" in intent_types or "visualization_request" in intent_types:
        nodes.append(GraphNode(agent="analyst", deps=tuple(analyst_deps)))
        strategy_deps.append("analyst")

    if "research_benchmarking" in intent_types:
        nodes.append(GraphNode(agent="research"))
        strategy_deps.append("research")

    if "strategy_generation" in intent_types:
        nodes.append(GraphNode(agent="strategy", deps=tuple(strategy_deps)))

    return nodes
