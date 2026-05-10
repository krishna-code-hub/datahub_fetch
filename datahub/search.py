"""
Step-1: Search DataHub for data products / datasets matching a natural-language
term and return a ranked list with URNs so the user can pick one.
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import Optional
from .client import run_query

# ---------------------------------------------------------------------------
# GraphQL query
# ---------------------------------------------------------------------------

_SEARCH_GQL = """
query searchAcrossEntities($input: SearchAcrossEntitiesInput!) {
  searchAcrossEntities(input: $input) {
    total
    searchResults {
      entity {
        urn
        type
        ... on Dataset {
          name
          platform { name }
          properties {
            name
            description
            customProperties { key value }
          }
          editableProperties { description }
          tags { tags { tag { urn properties { name } } } }
          glossaryTerms {
            terms { term { urn properties { name } } }
          }
          ownership {
            owners { owner { ... on CorpUser { username } } }
          }
        }
        ... on DataProduct {
          properties { name description }
        }
      }
      score
      matchedFields { name value }
    }
  }
}
"""


# ---------------------------------------------------------------------------
# Return types
# ---------------------------------------------------------------------------

@dataclass
class SearchResult:
    urn: str
    entity_type: str
    name: str
    platform: str
    description: str
    score: float
    matched_fields: list[str]
    tags: list[str]
    owners: list[str]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def search_data_products(
    query: str,
    entity_types: list[str] | None = None,
    limit: int = 10,
) -> list[SearchResult]:
    """
    Search DataHub and return a list of matching datasets / data products.

    Parameters
    ----------
    query        : natural-language search term, e.g. "CASA data product"
    entity_types : restrict to specific types; defaults to DATASET + DATA_PRODUCT
    limit        : max results to return
    """
    if entity_types is None:
        entity_types = ["DATASET", "DATA_PRODUCT"]

    variables = {
        "input": {
            "query": query,
            "types": entity_types,
            "start": 0,
            "count": limit,
        }
    }

    data = run_query(_SEARCH_GQL, variables)
    raw = data.get("searchAcrossEntities", {}).get("searchResults", [])
    return [_parse_result(r) for r in raw]


def _parse_result(raw: dict) -> SearchResult:
    entity = raw["entity"]
    etype = entity.get("type", "UNKNOWN")

    props = entity.get("properties") or {}
    editable = entity.get("editableProperties") or {}

    name = props.get("name") or entity.get("name") or entity["urn"].split(",")[-1]
    description = (
        editable.get("description")
        or props.get("description")
        or ""
    )

    platform_obj = entity.get("platform") or {}
    platform = platform_obj.get("name", "unknown")

    tags = [
        t["tag"]["properties"]["name"]
        for t in (entity.get("tags") or {}).get("tags", [])
        if t.get("tag", {}).get("properties")
    ]

    owners = [
        o["owner"]["username"]
        for o in (entity.get("ownership") or {}).get("owners", [])
        if o.get("owner", {}).get("username")
    ]

    matched = [f["name"] for f in raw.get("matchedFields", [])]

    return SearchResult(
        urn=entity["urn"],
        entity_type=etype,
        name=name,
        platform=platform,
        description=description,
        score=raw.get("score", 0.0),
        matched_fields=matched,
        tags=tags,
        owners=owners,
    )


def display_search_results(results: list[SearchResult]) -> None:
    """Pretty-print search results for notebook use."""
    if not results:
        print("No results found.")
        return

    print(f"{'#':<4} {'Name':<40} {'Platform':<15} {'Score':<8} URN")
    print("-" * 110)
    for i, r in enumerate(results, 1):
        short_urn = r.urn[:60] + "..." if len(r.urn) > 63 else r.urn
        print(f"{i:<4} {r.name:<40} {r.platform:<15} {r.score:<8.2f} {short_urn}")
        if r.description:
            print(f"     └─ {r.description[:100]}")
    print()
    print("Use the URN from above in Step-2:  fetch_data_product(urn='...')")
