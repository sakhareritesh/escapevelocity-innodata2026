"""Push analysis results to the EscapeVelocity web dashboard."""

from __future__ import annotations

import httpx

from escapevelocity.config import get_dashboard_url, get_api_token


class PushError(Exception):
    pass


def push_results(project_name: str, project_path: str, result: dict) -> dict:
    """Push analysis results to the dashboard API.

    Returns the response dict with project_id and view URL.
    """
    url = get_dashboard_url()
    token = get_api_token()

    if not url or not token:
        raise PushError(
            "Not connected to a dashboard. Run 'ev login' first."
        )

    endpoint = f"{url}/api/v1/cli/push"

    payload = {
        "project_name": project_name,
        "project_path": project_path,
        "api_token": token,
        "result": result,
    }

    try:
        response = httpx.post(
            endpoint,
            json=payload,
            timeout=30.0,
        )
        if response.status_code == 401:
            raise PushError("Invalid API token. Run 'ev login' to update credentials.")
        if response.status_code != 201:
            detail = response.json().get("detail", response.text)
            raise PushError(f"Server returned {response.status_code}: {detail}")
        return response.json()
    except httpx.ConnectError:
        raise PushError(f"Cannot connect to dashboard at {url}. Is the server running?")
    except httpx.TimeoutException:
        raise PushError(f"Request to {url} timed out.")
    except Exception as exc:
        if isinstance(exc, PushError):
            raise
        raise PushError(f"Unexpected error: {exc}")
