"""
Fetch documentation, schema columns, and custom properties for a DataHub entity.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from .client import run_query, get_entity_url

# ---------------------------------------------------------------------------
# GraphQL query — single round-trip for all metadata
# ---------------------------------------------------------------------------

_METADATA_GQL = """
query getDatasetMetadata($urn: String!) {
  dataset(urn: $urn) {
    urn
    type
    name
    platform { name urn }
    properties {
      name
      description
      externalUrl
      customProperties { key value }
      created { time actor }
      lastModified { time actor }
    }
    editableProperties { description }
    schemaMetadata {
      schemaName
      version
      fields {
        fieldPath
        nativeDataType
        description
        nullable
        isPartOfKey
        tags { tags { tag { properties { name } } } }
        glossaryTerms { terms { term { properties { name definition } } } }
      }
    }
    institutionalMemory {
      elements {
        url
        description
        author { username }
        created { time }
      }
    }
    tags { tags { tag { urn properties { name description } } } }
    glossaryTerms {
      terms {
        term { urn properties { name definition } }
      }
    }
    ownership {
      owners {
        owner {
          ... on CorpUser { username info { displayName email } }
          ... on CorpGroup { name }
        }
        type
      }
    }
    status { removed }
    deprecation { deprecated note actor decommissionTime }
    datasetProfiles(limit: 1) {
      timestampMillis
      rowCount
      columnCount
      sizeInBytes
    }
    subTypes { typeNames }
    container { urn properties { name } }
    domain { domain { urn properties { name } } }
  }
}
"""


# ---------------------------------------------------------------------------
# Return types
# ---------------------------------------------------------------------------

@dataclass
class ColumnInfo:
    path: str
    data_type: str
    description: str
    nullable: bool
    is_key: bool
    tags: list[str]
    glossary_terms: list[str]


@dataclass
class DatasetMetadata:
    urn: str
    name: str
    platform: str
    description: str
    custom_properties: dict[str, str]
    columns: list[ColumnInfo]
    owners: list[str]
    tags: list[str]
    glossary_terms: list[str]
    docs_links: list[dict]          # institutional memory links
    row_count: int | None
    column_count: int | None
    size_bytes: int | None
    last_profiled_at: int | None    # epoch ms
    sub_types: list[str]
    container: str
    domain: str
    is_deprecated: bool
    deprecation_note: str
    browser_url: str = field(default="")

    def __post_init__(self):
        self.browser_url = get_entity_url(self.urn)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def fetch_metadata(urn: str) -> DatasetMetadata:
    """Fetch all documentation and schema metadata for a DataHub dataset URN."""
    data = run_query(_METADATA_GQL, {"urn": urn})
    raw = data.get("dataset")
    if not raw:
        raise ValueError(f"No dataset found for URN: {urn}")
    return _parse_metadata(raw)


def _parse_metadata(raw: dict) -> DatasetMetadata:
    props = raw.get("properties") or {}
    editable = raw.get("editableProperties") or {}

    description = editable.get("description") or props.get("description") or ""
    platform = (raw.get("platform") or {}).get("name", "unknown")

    custom_props = {
        p["key"]: p["value"]
        for p in props.get("customProperties", [])
    }

    # Schema columns
    schema = raw.get("schemaMetadata") or {}
    columns = [_parse_column(f) for f in schema.get("fields", [])]

    # Owners
    owners = []
    for o in (raw.get("ownership") or {}).get("owners", []):
        owner = o.get("owner", {})
        owners.append(
            owner.get("username")
            or owner.get("name")
            or str(owner)
        )

    # Tags
    tags = [
        t["tag"]["properties"]["name"]
        for t in (raw.get("tags") or {}).get("tags", [])
        if t.get("tag", {}).get("properties")
    ]

    # Glossary terms
    terms = [
        t["term"]["properties"]["name"]
        for t in (raw.get("glossaryTerms") or {}).get("terms", [])
        if t.get("term", {}).get("properties")
    ]

    # Institutional memory / docs links
    docs = [
        {
            "url": e.get("url"),
            "description": e.get("description"),
            "author": e.get("author", {}).get("username"),
        }
        for e in (raw.get("institutionalMemory") or {}).get("elements", [])
    ]

    # Last profile stats
    profiles = raw.get("datasetProfiles") or []
    last_profile = profiles[0] if profiles else {}

    # Deprecation
    dep = raw.get("deprecation") or {}

    # Container / domain
    container_obj = raw.get("container") or {}
    container = (container_obj.get("properties") or {}).get("name", "")

    domain_obj = ((raw.get("domain") or {}).get("domain") or {})
    domain = (domain_obj.get("properties") or {}).get("name", "")

    sub_types = (raw.get("subTypes") or {}).get("typeNames", [])

    return DatasetMetadata(
        urn=raw["urn"],
        name=props.get("name") or raw.get("name") or "",
        platform=platform,
        description=description,
        custom_properties=custom_props,
        columns=columns,
        owners=owners,
        tags=tags,
        glossary_terms=terms,
        docs_links=docs,
        row_count=last_profile.get("rowCount"),
        column_count=last_profile.get("columnCount"),
        size_bytes=last_profile.get("sizeInBytes"),
        last_profiled_at=last_profile.get("timestampMillis"),
        sub_types=sub_types,
        container=container,
        domain=domain,
        is_deprecated=dep.get("deprecated", False),
        deprecation_note=dep.get("note", ""),
    )


def _parse_column(f: dict) -> ColumnInfo:
    col_tags = [
        t["tag"]["properties"]["name"]
        for t in (f.get("tags") or {}).get("tags", [])
        if t.get("tag", {}).get("properties")
    ]
    col_terms = [
        t["term"]["properties"]["name"]
        for t in (f.get("glossaryTerms") or {}).get("terms", [])
        if t.get("term", {}).get("properties")
    ]
    return ColumnInfo(
        path=f.get("fieldPath", ""),
        data_type=f.get("nativeDataType", ""),
        description=f.get("description") or "",
        nullable=f.get("nullable", True),
        is_key=f.get("isPartOfKey", False),
        tags=col_tags,
        glossary_terms=col_terms,
    )
