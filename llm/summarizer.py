"""
LLM summarization via the OpenAI-compatible chat completions API.

Works with any provider that speaks the OpenAI API spec:
  OpenAI, Azure OpenAI, Anthropic (compat layer), Ollama, vLLM,
  LiteLLM proxy, Groq, Together AI, etc.

Provider selection is entirely through config/settings.py (or .env) —
no code changes needed to switch models or providers.
"""

from __future__ import annotations
import json
from openai import OpenAI
from config.settings import LLM
from datahub.metadata import DatasetMetadata
from datahub.lineage import LineageGraph


def _client() -> OpenAI:
    """Build an OpenAI-compatible client from config."""
    return OpenAI(
        base_url=LLM.base_url,
        api_key=LLM.api_key,
        default_headers=LLM.extra_headers if LLM.extra_headers else None,
    )


def build_context_payload(
    metadata: DatasetMetadata,
    lineage: LineageGraph,
    dq_summary,        # pd.DataFrame — may be empty
    dq_rules,          # pd.DataFrame — may be empty
    dq_anomalies,      # pd.DataFrame — may be empty
    table_profile,     # pd.DataFrame — may be empty
    column_profiles,   # pd.DataFrame — may be empty
    pipeline_runs,     # pd.DataFrame — may be empty
) -> str:
    """Serialize all fetched data into a structured text block for the LLM."""

    def df_to_text(df, label: str, max_rows: int = 20) -> str:
        if df is None or df.empty:
            return f"### {label}\nNo data available.\n"
        return f"### {label}\n```\n{df.head(max_rows).to_string(index=False)}\n```\n"

    parts = [
        "# Data Product Context",
        "",
        f"**URN:** `{metadata.urn}`",
        f"**Name:** {metadata.name}",
        f"**Platform:** {metadata.platform}",
        f"**Domain:** {metadata.domain or 'Not set'}",
        f"**Container:** {metadata.container or 'Not set'}",
        f"**Sub-types:** {', '.join(metadata.sub_types) or 'None'}",
        f"**Deprecated:** {'Yes — ' + metadata.deprecation_note if metadata.is_deprecated else 'No'}",
        f"**DataHub URL:** {metadata.browser_url}",
        "",
        "## Description",
        metadata.description or "No description available.",
        "",
        "## Ownership & Classification",
        f"- Owners: {', '.join(metadata.owners) or 'None'}",
        f"- Tags: {', '.join(metadata.tags) or 'None'}",
        f"- Glossary Terms: {', '.join(metadata.glossary_terms) or 'None'}",
        "",
        "## Custom Properties",
        json.dumps(metadata.custom_properties, indent=2) if metadata.custom_properties else "None",
        "",
        "## Documentation Links",
    ]

    for link in metadata.docs_links:
        parts.append(f"- [{link['description']}]({link['url']}) (by {link['author']})")
    if not metadata.docs_links:
        parts.append("No documentation links.")

    # Schema columns
    parts += ["", "## Schema Columns"]
    if metadata.columns:
        col_lines = [
            "| Column | Type | Key | Nullable | Description |",
            "|--------|------|-----|----------|-------------|",
        ]
        for c in metadata.columns:
            key = "PK" if c.is_key else ""
            col_lines.append(
                f"| `{c.path}` | {c.data_type} | {key} | {c.nullable} | {c.description[:60]} |"
            )
        parts += col_lines
    else:
        parts.append("Schema not available.")

    # Lineage
    parts += ["", "## Lineage", lineage.summary()]

    # StarRocks sections
    parts += ["", "## Data Quality & Profiling (from StarRocks)"]
    parts.append(df_to_text(dq_summary,     "DQ Run Summary (last 10 runs)"))
    parts.append(df_to_text(dq_rules,       "DQ Rule Results (latest run — failures first)"))
    parts.append(df_to_text(dq_anomalies,   "Recent Anomalies"))
    parts.append(df_to_text(table_profile,  "Table Profile"))
    parts.append(df_to_text(column_profiles,"Column Statistics"))
    parts.append(df_to_text(pipeline_runs,  "Recent Pipeline Runs"))

    return "\n".join(parts)


def _user_message(context: str, user_question: str) -> str:
    """Assemble the full user turn: data context block + prompt template from config."""
    instructions = LLM.user_prompt_template.format(user_question=user_question)
    return f"{context}\n\n---\n\n{instructions}"


def summarize(context: str, user_question: str = "Tell me about this data product.") -> str:
    """
    Send context + user question to the configured LLM and return a markdown summary.

    The model, provider endpoint, and system prompt are all driven by
    config.settings.LLM — no changes needed here to switch providers.
    """
    response = _client().chat.completions.create(
        model=LLM.model,
        max_tokens=LLM.max_tokens,
        temperature=LLM.temperature,
        messages=[
            {"role": "system", "content": LLM.system_prompt},
            {"role": "user",   "content": _user_message(context, user_question)},
        ],
    )
    return response.choices[0].message.content


def summarize_search_intent(user_query: str) -> str:
    """
    Step-1 helper: extract the likely dataset name / keywords from a free-text
    query so a clean search term can be passed to DataHub.
    Uses a minimal token budget — no system prompt overhead needed here.
    """
    response = _client().chat.completions.create(
        model=LLM.model,
        max_tokens=100,
        temperature=0.0,       # deterministic keyword extraction
        messages=[{
            "role": "user",
            "content": (
                f"Extract only the dataset or data product name from this query as "
                f"a short search term (2-5 words). Query: \"{user_query}\"\n"
                f"Reply with only the search term, nothing else."
            ),
        }],
    )
    return response.choices[0].message.content.strip()
