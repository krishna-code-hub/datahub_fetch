"""
Fetch upstream and downstream lineage for a DataHub dataset URN.
Returns a structured graph that can be displayed as a tree or passed to the LLM.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from .client import run_query

# ---------------------------------------------------------------------------
# GraphQL — separate queries for upstream / downstream to keep payloads small
# ---------------------------------------------------------------------------

_LINEAGE_GQL = """
query getLineage($urn: String!, $direction: LineageDirection!, $depth: Int!) {
  searchAcrossLineage(
    input: {
      urn: $urn
      direction: $direction
      count: 100
      maxHops: $depth
    }
  ) {
    searchResults {
      entity {
        urn
        type
        ... on Dataset {
          name
          platform { name }
          properties { name description }
          editableProperties { description }
        }
        ... on DataJob {
          jobId
          dataFlow { orchestrator cluster flowId }
          info { name description }
        }
        ... on DataFlow {
          orchestrator
          flowId
          info { name description }
        }
      }
      paths {
        path { urn type }
      }
      degree
    }
  }
}
"""


# ---------------------------------------------------------------------------
# Return types
# ---------------------------------------------------------------------------

@dataclass
class LineageNode:
    urn: str
    entity_type: str
    name: str
    platform: str
    description: str
    degree: int                     # hops from the root node


@dataclass
class LineageGraph:
    root_urn: str
    upstream: list[LineageNode] = field(default_factory=list)
    downstream: list[LineageNode] = field(default_factory=list)

    def summary(self) -> str:
        lines = [f"Lineage for: {self.root_urn}", ""]
        lines.append(f"Upstream ({len(self.upstream)} nodes):")
        for n in sorted(self.upstream, key=lambda x: x.degree):
            indent = "  " * n.degree
            lines.append(f"  {indent}[{n.entity_type}] {n.name} ({n.platform})")

        lines.append("")
        lines.append(f"Downstream ({len(self.downstream)} nodes):")
        for n in sorted(self.downstream, key=lambda x: x.degree):
            indent = "  " * n.degree
            lines.append(f"  {indent}[{n.entity_type}] {n.name} ({n.platform})")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def fetch_lineage(urn: str, depth: int = 3) -> LineageGraph:
    """
    Fetch upstream and downstream lineage for a dataset URN.

    Parameters
    ----------
    urn   : DataHub entity URN
    depth : number of hops to traverse (default 3)
    """
    upstream = _fetch_direction(urn, "UPSTREAM", depth)
    downstream = _fetch_direction(urn, "DOWNSTREAM", depth)
    return LineageGraph(root_urn=urn, upstream=upstream, downstream=downstream)


def _fetch_direction(urn: str, direction: str, depth: int) -> list[LineageNode]:
    data = run_query(_LINEAGE_GQL, {"urn": urn, "direction": direction, "depth": depth})
    results = data.get("searchAcrossLineage", {}).get("searchResults", [])
    nodes = []
    for r in results:
        entity = r.get("entity", {})
        nodes.append(_parse_node(entity, r.get("degree", 1)))
    return nodes


def _parse_node(entity: dict, degree: int) -> LineageNode:
    etype = entity.get("type", "UNKNOWN")
    props = entity.get("properties") or entity.get("info") or {}
    editable = entity.get("editableProperties") or {}

    name = (
        props.get("name")
        or entity.get("name")
        or entity.get("jobId")
        or entity.get("flowId")
        or entity.get("urn", "")
    )
    platform = (entity.get("platform") or {}).get("name", "")
    if not platform and entity.get("orchestrator"):
        platform = entity["orchestrator"]

    description = editable.get("description") or props.get("description") or ""

    return LineageNode(
        urn=entity.get("urn", ""),
        entity_type=etype,
        name=name,
        platform=platform,
        description=description,
        degree=degree,
    )
