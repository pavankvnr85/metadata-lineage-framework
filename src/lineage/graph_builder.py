"""
Builds a directed dependency / lineage graph from the metadata catalog.

Nodes   = objects (stored procedures, SSIS packages, tables, flat files)
Edges   = relationships (READS_FROM, WRITES_TO, CALLS, ORCHESTRATES)

The graph is the backbone for:
    - impact analysis ("if I change table X, what breaks?")
    - end-to-end lineage tracing (source -> ... -> report)
    - visual documentation
"""
import networkx as nx

NODE_COLOR = {
    "STORED_PROCEDURE": "#4C6EF5",
    "SSIS_PACKAGE": "#F76707",
    "TABLE": "#37B24D",
    "FLAT_FILE": "#AE3EC9",
}


def build_graph(repository) -> nx.DiGraph:
    graph = nx.DiGraph()

    for obj in repository.all_objects():
        graph.add_node(
            obj["object_name"],
            object_type=obj["object_type"],
            source_path=obj["source_path"],
            color=NODE_COLOR.get(obj["object_type"], "#868E96"),
        )

    for dep in repository.all_dependencies():
        graph.add_edge(
            dep["source_name"],
            dep["target_name"],
            relationship_type=dep["relationship_type"],
            evidence=dep["evidence"],
        )

    return graph


def upstream_dependencies(graph: nx.DiGraph, node: str):
    """Everything that (directly or indirectly) feeds into `node`."""
    if node not in graph:
        return set()
    return nx.ancestors(graph, node)


def downstream_dependencies(graph: nx.DiGraph, node: str):
    """Everything that (directly or indirectly) depends on `node` — i.e. impact analysis."""
    if node not in graph:
        return set()
    return nx.descendants(graph, node)


def graph_summary(graph: nx.DiGraph) -> dict:
    by_type = {}
    for _, data in graph.nodes(data=True):
        by_type[data.get("object_type", "UNKNOWN")] = by_type.get(data.get("object_type", "UNKNOWN"), 0) + 1

    by_rel = {}
    for _, _, data in graph.edges(data=True):
        rel = data.get("relationship_type", "UNKNOWN")
        by_rel[rel] = by_rel.get(rel, 0) + 1

    isolated = list(nx.isolates(graph))
    try:
        cycles = list(nx.simple_cycles(graph))
    except Exception:
        cycles = []

    return {
        "node_count": graph.number_of_nodes(),
        "edge_count": graph.number_of_edges(),
        "nodes_by_type": by_type,
        "edges_by_relationship": by_rel,
        "isolated_nodes": isolated,
        "cycles": cycles,
    }


def export_graphml(graph: nx.DiGraph, path: str):
    nx.write_graphml(graph, path)


def export_json(graph: nx.DiGraph, path: str):
    import json
    from networkx.readwrite import json_graph

    data = json_graph.node_link_data(graph, edges="edges")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
