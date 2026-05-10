"""
Jupyter magic commands for DataHub exploration.

Usage in a notebook cell:
    %load_ext magic.datahub_magic

Then:
    %%datahub search
    Tell me about CASA data product

    %%datahub fetch
    urn:li:dataset:(urn:li:dataPlatform:starrocks,casa.accounts,PROD)

    %%datahub summarize
    urn:li:dataset:(urn:li:dataPlatform:starrocks,casa.accounts,PROD)
"""

from __future__ import annotations
import sys
import textwrap
from IPython.core.magic import register_cell_magic, register_line_magic
from IPython.display import display, Markdown, HTML
import pandas as pd

# Lazy imports so the magic loads fast even if some deps are optional
def _import_modules():
    import importlib, sys
    # ensure the project root is importable
    import os
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if project_root not in sys.path:
        sys.path.insert(0, project_root)

    from datahub.search import search_data_products, display_search_results
    from datahub.metadata import fetch_metadata
    from datahub.lineage import fetch_lineage
    from starrocks.data_quality import get_dq_summary, get_dq_rule_results, get_dq_anomalies
    from starrocks.profiling import get_latest_table_profile, get_column_profiles, get_pipeline_runs
    from llm.summarizer import build_context_payload, summarize, summarize_search_intent
    return (
        search_data_products, display_search_results,
        fetch_metadata, fetch_lineage,
        get_dq_summary, get_dq_rule_results, get_dq_anomalies,
        get_latest_table_profile, get_column_profiles, get_pipeline_runs,
        build_context_payload, summarize, summarize_search_intent,
    )


# ---------------------------------------------------------------------------
# %%datahub  cell magic
# ---------------------------------------------------------------------------

def _parse_cell(line: str, cell: str):
    """Split %%datahub <subcommand> \n <body>."""
    subcommand = line.strip().lower()
    body = cell.strip()
    return subcommand, body


@register_cell_magic
def datahub(line: str, cell: str):
    """
    %%datahub <subcommand>
    <body>

    Subcommands:
      search   — search DataHub for a data product by natural language
      fetch    — show structured metadata for a URN (no LLM)
      summarize — full fetch + LLM summary
    """
    subcommand, body = _parse_cell(line, cell)

    if subcommand == "search":
        _cmd_search(body)
    elif subcommand == "fetch":
        _cmd_fetch(body)
    elif subcommand == "summarize":
        _cmd_summarize(body)
    else:
        display(Markdown(
            f"> **Unknown subcommand:** `{subcommand}`\n"
            "> Available: `search`, `fetch`, `summarize`"
        ))


# ---------------------------------------------------------------------------
# Line magic for quick URN lookup
# ---------------------------------------------------------------------------

@register_line_magic
def dh_search(line: str):
    """%dh_search <natural language query>"""
    _cmd_search(line.strip())


@register_line_magic
def dh_summarize(line: str):
    """%dh_summarize <urn>"""
    _cmd_summarize(line.strip())


# ---------------------------------------------------------------------------
# Command implementations
# ---------------------------------------------------------------------------

def _cmd_search(user_query: str):
    (search_data_products, display_search_results,
     *_, summarize_search_intent) = _import_modules()[-1], *_import_modules()

    # Re-import cleanly
    mods = _import_modules()
    search_data_products = mods[0]
    display_search_results = mods[1]
    summarize_search_intent = mods[-1]

    display(Markdown(f"**Searching DataHub for:** _{user_query}_"))

    try:
        search_term = summarize_search_intent(user_query)
        display(Markdown(f"_Extracted search term: `{search_term}`_"))
    except Exception:
        search_term = user_query

    try:
        results = search_data_products(search_term, limit=10)
    except Exception as e:
        display(Markdown(f"> **DataHub search error:** {e}"))
        return

    if not results:
        display(Markdown("> No results found. Try a different search term."))
        return

    # Build a nice HTML table
    rows = []
    for i, r in enumerate(results, 1):
        rows.append({
            "#": i,
            "Name": r.name,
            "Platform": r.platform,
            "Score": f"{r.score:.2f}",
            "Description": (r.description or "")[:80],
            "URN": f"<code style='font-size:11px'>{r.urn}</code>",
        })

    df = pd.DataFrame(rows)
    display(HTML(df.to_html(escape=False, index=False)))
    display(Markdown(
        "\n**Next step:** Copy the URN and run:\n"
        "```\n%%datahub summarize\n<paste-urn-here>\n```"
    ))


def _cmd_fetch(urn_or_query: str):
    mods = _import_modules()
    fetch_metadata, fetch_lineage = mods[2], mods[3]

    urn = urn_or_query.strip()
    display(Markdown(f"**Fetching metadata for:** `{urn}`"))

    try:
        meta = fetch_metadata(urn)
    except Exception as e:
        display(Markdown(f"> **Metadata error:** {e}"))
        return

    try:
        lineage = fetch_lineage(urn)
    except Exception as e:
        lineage = None
        display(Markdown(f"> **Lineage warning:** {e}"))

    # Display metadata card
    _render_metadata_card(meta)
    if lineage:
        _render_lineage_card(lineage)


def _cmd_summarize(urn_or_query: str):
    mods = _import_modules()
    (search_data_products, display_search_results,
     fetch_metadata, fetch_lineage,
     get_dq_summary, get_dq_rule_results, get_dq_anomalies,
     get_latest_table_profile, get_column_profiles, get_pipeline_runs,
     build_context_payload, summarize, summarize_search_intent) = mods

    urn = urn_or_query.strip()
    original_query = urn  # used as the question if it looks like prose

    # If it looks like a DataHub URN, use it directly; otherwise search first
    if not urn.startswith("urn:li:"):
        display(Markdown(f"**No URN provided — searching for:** _{urn}_"))
        try:
            search_term = summarize_search_intent(urn)
            results = search_data_products(search_term, limit=5)
        except Exception as e:
            display(Markdown(f"> **Search error:** {e}"))
            return
        if not results:
            display(Markdown("> No results found."))
            return
        urn = results[0].urn
        display(Markdown(f"_Using top result:_ `{urn}`"))

    display(Markdown(f"**Fetching all details for:** `{urn}`  \n_This may take a few seconds..._"))

    # Fetch from DataHub
    try:
        meta = fetch_metadata(urn)
    except Exception as e:
        display(Markdown(f"> **Metadata error:** {e}"))
        return

    try:
        lineage = fetch_lineage(urn)
    except Exception as e:
        lineage_err = str(e)
        from datahub.lineage import LineageGraph
        lineage = LineageGraph(root_urn=urn)

    # Fetch from StarRocks (failures are non-fatal)
    def safe(fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except Exception as exc:
            display(Markdown(f"> _StarRocks warning ({fn.__name__}): {exc}_"))
            return pd.DataFrame()

    dq_summary = safe(get_dq_summary, urn)
    dq_rules = safe(get_dq_rule_results, urn)
    dq_anomalies = safe(get_dq_anomalies, urn)
    table_profile = safe(get_latest_table_profile, urn)
    col_profiles = safe(get_column_profiles, urn)
    pipeline_runs = safe(get_pipeline_runs, urn)

    # Build context and call LLM
    context = build_context_payload(
        meta, lineage,
        dq_summary, dq_rules, dq_anomalies,
        table_profile, col_profiles, pipeline_runs,
    )

    display(Markdown("**Asking Claude to summarize...**"))
    try:
        summary = summarize(context, user_question=original_query)
    except Exception as e:
        display(Markdown(f"> **LLM error:** {e}"))
        display(Markdown("---\n**Raw context:**\n```\n" + context[:3000] + "\n```"))
        return

    display(Markdown("---"))
    display(Markdown(summary))
    display(Markdown(f"---\n_Source: [{meta.name}]({meta.browser_url})_"))


# ---------------------------------------------------------------------------
# Rendering helpers
# ---------------------------------------------------------------------------

def _render_metadata_card(meta):
    from datahub.metadata import DatasetMetadata
    lines = [
        f"## {meta.name}",
        f"**Platform:** {meta.platform} | **Domain:** {meta.domain or 'N/A'} | "
        f"**Container:** {meta.container or 'N/A'}",
        f"**Deprecated:** {'⚠ Yes — ' + meta.deprecation_note if meta.is_deprecated else 'No'}",
        "",
        f"**Description:** {meta.description or '_No description_'}",
        "",
        f"**Owners:** {', '.join(meta.owners) or 'None'}",
        f"**Tags:** {', '.join(meta.tags) or 'None'}",
        f"**Glossary Terms:** {', '.join(meta.glossary_terms) or 'None'}",
    ]
    if meta.row_count is not None:
        lines.append(f"**Rows:** {meta.row_count:,} | **Columns:** {meta.column_count}")
    if meta.size_bytes:
        lines.append(f"**Size:** {meta.size_bytes / 1e9:.2f} GB")

    if meta.columns:
        lines += ["", "### Schema"]
        col_rows = [{"Column": c.path, "Type": c.data_type, "Key": "PK" if c.is_key else "",
                     "Nullable": c.nullable, "Description": c.description[:60]}
                    for c in meta.columns]
        display(Markdown("\n".join(lines)))
        display(pd.DataFrame(col_rows))
    else:
        display(Markdown("\n".join(lines)))


def _render_lineage_card(lineage):
    display(Markdown(f"### Lineage\n```\n{lineage.summary()}\n```"))


# ---------------------------------------------------------------------------
# Extension loader
# ---------------------------------------------------------------------------

def load_ipython_extension(ipython):
    """Called by %load_ext magic.datahub_magic"""
    # magics are registered at import time via decorators, nothing extra needed
    print("DataHub magic loaded. Available commands:")
    print("  %%datahub search   — search by natural language")
    print("  %%datahub fetch    — show raw metadata for a URN")
    print("  %%datahub summarize — full AI summary")
    print("  %dh_search <query>")
    print("  %dh_summarize <urn>")
