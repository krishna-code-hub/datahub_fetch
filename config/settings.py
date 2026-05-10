"""
Central configuration — update this file to change endpoints, table names,
LLM provider, and the system prompt used for all summaries.
All other modules import from here; nothing is hard-coded elsewhere.
"""

from dataclasses import dataclass, field
from typing import Optional
import os


# ---------------------------------------------------------------------------
# DataHub connection
# ---------------------------------------------------------------------------

@dataclass
class DataHubConfig:
    gms_url: str = os.getenv("DATAHUB_GMS_URL", "http://datahub-gms:8080")
    frontend_url: str = os.getenv("DATAHUB_FRONTEND_URL", "http://datahub-frontend:9002")
    token: Optional[str] = os.getenv("DATAHUB_TOKEN")          # PAT from DataHub
    graphql_endpoint: str = "/api/graphql"
    timeout_seconds: int = 30

    @property
    def graphql_url(self) -> str:
        return f"{self.gms_url}{self.graphql_endpoint}"

    @property
    def headers(self) -> dict:
        h = {"Content-Type": "application/json"}
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        return h


# ---------------------------------------------------------------------------
# StarRocks connection
# ---------------------------------------------------------------------------

@dataclass
class StarRocksConfig:
    host: str = os.getenv("STARROCKS_HOST", "starrocks-fe")
    port: int = int(os.getenv("STARROCKS_PORT", "9030"))
    user: str = os.getenv("STARROCKS_USER", "root")
    password: str = os.getenv("STARROCKS_PASSWORD", "")
    database: str = os.getenv("STARROCKS_DATABASE", "data_governance")


# ---------------------------------------------------------------------------
# StarRocks table names — edit here when tables are renamed / moved
# ---------------------------------------------------------------------------

@dataclass
class StarRocksTableConfig:
    # Data quality
    dq_summary_table: str = "data_governance.dq_run_summary"
    dq_rule_results_table: str = "data_governance.dq_rule_results"
    dq_anomaly_table: str = "data_governance.dq_anomaly_log"

    # Profiling
    profiling_runs_table: str = "data_governance.profiling_runs"
    column_stats_table: str = "data_governance.column_statistics"
    table_stats_table: str = "data_governance.table_statistics"

    # Pipeline / run metadata
    pipeline_runs_table: str = "data_governance.pipeline_run_log"


# ---------------------------------------------------------------------------
# LLM — OpenAI-compatible API (works with OpenAI, Azure OpenAI, Anthropic,
#        Ollama, vLLM, LiteLLM proxy, Groq, Together AI, etc.)
#
# To switch providers, change base_url + api_key + model in your .env:
#
#   OpenAI:          LLM_BASE_URL=https://api.openai.com/v1
#   Anthropic compat: LLM_BASE_URL=https://api.anthropic.com/v1
#   Azure OpenAI:    LLM_BASE_URL=https://<resource>.openai.azure.com/openai/deployments/<deploy>
#   Ollama (local):  LLM_BASE_URL=http://localhost:11434/v1   LLM_API_KEY=ollama
#   vLLM (local):    LLM_BASE_URL=http://localhost:8000/v1    LLM_API_KEY=EMPTY
#   LiteLLM proxy:   LLM_BASE_URL=http://localhost:4000/v1
# ---------------------------------------------------------------------------

@dataclass
class LLMConfig:
    base_url: str   = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")
    api_key: str    = os.getenv("LLM_API_KEY", "")
    model: str      = os.getenv("LLM_MODEL", "gpt-4o")
    max_tokens: int = int(os.getenv("LLM_MAX_TOKENS", "4096"))
    temperature: float = float(os.getenv("LLM_TEMPERATURE", "0.3"))

    # -----------------------------------------------------------------------
    # System prompt — controls the persona and output style.
    # Override via LLM_SYSTEM_PROMPT in .env without touching code.
    # -----------------------------------------------------------------------
    system_prompt: str = os.getenv(
        "LLM_SYSTEM_PROMPT",
        "\n".join([
            "You are a senior data platform engineer explaining a data product to a business analyst.",
            "Your summaries must be:",
            "- Written in plain English, avoiding unnecessary jargon",
            "- Structured with clear markdown headings",
            "- Honest about gaps or missing information",
            "- Focused on what the data contains, how trustworthy it is, and how it flows",
            "",
            "Never invent details that are not present in the provided context.",
        ]),
    )

    # -----------------------------------------------------------------------
    # User prompt template — the question + instructions appended after the
    # data context block in every summarize() call.
    #
    # Supported placeholders:
    #   {user_question}  — the natural-language query from the notebook cell
    #
    # Override via LLM_USER_PROMPT_TEMPLATE in .env to change the requested
    # output sections without touching code.
    # -----------------------------------------------------------------------
    user_prompt_template: str = os.getenv(
        "LLM_USER_PROMPT_TEMPLATE",
        "\n".join([
            "**User question:** {user_question}",
            "",
            "Please provide a comprehensive summary covering:",
            "1. What this data product is and its business purpose",
            "2. Data freshness and pipeline health",
            "3. Schema highlights — key columns and their meaning",
            "4. Data quality health (score, critical failures, anomalies)",
            "5. Lineage — where data comes from and where it flows",
            "6. Any warnings, deprecations, or gaps in documentation",
        ]),
    )

    # Optional: extra headers forwarded to the HTTP client (e.g. Azure api-version)
    # Set as a JSON string in the env var, e.g.:
    #   LLM_EXTRA_HEADERS={"api-key": "...", "x-ms-version": "2024-02-01"}
    _extra_headers_raw: str = os.getenv("LLM_EXTRA_HEADERS", "{}")

    @property
    def extra_headers(self) -> dict:
        import json
        try:
            return json.loads(self._extra_headers_raw)
        except Exception:
            return {}


# ---------------------------------------------------------------------------
# Singleton accessors
# ---------------------------------------------------------------------------

DATAHUB = DataHubConfig()
STARROCKS = StarRocksConfig()
TABLES = StarRocksTableConfig()
LLM = LLMConfig()
