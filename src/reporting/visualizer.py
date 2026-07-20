"""
Renders the dependency graph as an interactive, self-contained HTML page
using pyvis (a thin wrapper over vis.js). Clicking/dragging nodes, zooming,
and hovering for edge relationship type all work in a plain browser -
no server required.
"""
from pathlib import Path

from pyvis.network import Network

RELATIONSHIP_COLOR = {
    "READS_FROM": "#4C6EF5",
    "WRITES_TO": "#F03E3E",
    "CALLS": "#F59F00",
    "ORCHESTRATES": "#9C36B5",
}

SHAPE_BY_TYPE = {
    "STORED_PROCEDURE": "box",
    "SSIS_PACKAGE": "ellipse",
    "TABLE": "database",
    "FLAT_FILE": "diamond",
}


def render_html(graph, out_path: str, title: str = "Metadata Lineage Graph"):
    net = Network(
        height="850px", width="100%", directed=True,
        bgcolor="#0f1117", font_color="#e9ecef", cdn_resources="in_line",
    )
    net.barnes_hut(gravity=-4000, central_gravity=0.3, spring_length=140, spring_strength=0.02)

    for node, data in graph.nodes(data=True):
        obj_type = data.get("object_type", "UNKNOWN")
        net.add_node(
            node,
            label=node,
            title=f"{obj_type}: {node}",
            color=data.get("color", "#868E96"),
            shape=SHAPE_BY_TYPE.get(obj_type, "dot"),
            size=22 if obj_type in ("STORED_PROCEDURE", "SSIS_PACKAGE") else 14,
        )

    for source, target, data in graph.edges(data=True):
        rel = data.get("relationship_type", "")
        net.add_edge(
            source, target,
            title=rel,
            color=RELATIONSHIP_COLOR.get(rel, "#868E96"),
            arrows="to",
        )

    net.set_options("""
    {
      "physics": { "stabilization": { "iterations": 150 } },
      "interaction": { "hover": true, "tooltipDelay": 100 }
    }
    """)

    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    # 1. Generate the HTML string in memory
    html_content = net.generate_html(notebook=False)

    # 2. Open and write the file yourself with explicit UTF-8 encoding
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html_content)
