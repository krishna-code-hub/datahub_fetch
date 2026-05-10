"""Low-level DataHub GraphQL client — all modules funnel through here."""

import requests
from typing import Any
from config.settings import DATAHUB


def run_query(query: str, variables: dict | None = None) -> dict[str, Any]:
    """Execute a GraphQL query against DataHub GMS and return the data block."""
    payload: dict[str, Any] = {"query": query}
    if variables:
        payload["variables"] = variables

    resp = requests.post(
        DATAHUB.graphql_url,
        headers=DATAHUB.headers,
        json=payload,
        timeout=DATAHUB.timeout_seconds,
    )
    resp.raise_for_status()

    body = resp.json()
    if "errors" in body:
        raise RuntimeError(f"DataHub GraphQL errors: {body['errors']}")

    return body.get("data", {})


def get_entity_url(urn: str) -> str:
    """Build a browser-clickable DataHub URL for a given URN."""
    encoded = urn.replace(":", "%3A").replace(",", "%2C")
    return f"{DATAHUB.frontend_url}/dataset/{encoded}"
