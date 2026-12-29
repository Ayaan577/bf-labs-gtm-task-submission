from __future__ import annotations

import logging
from typing import Any

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .config import (
    PHASE_FILTER_QUERY,
    CONDITION_QUERY,
    MAX_RETRIES,
    PAGE_SIZE,
    REQUEST_TIMEOUT_SECONDS,
    STUDIES_ENDPOINT,
    VERSION_ENDPOINT,
)

LOGGER = logging.getLogger(__name__)


def build_session() -> requests.Session:
    """Create a requests session with retries for transient GET failures."""
    retry = Retry(
        total=MAX_RETRIES,
        connect=MAX_RETRIES,
        read=MAX_RETRIES,
        status=MAX_RETRIES,
        backoff_factor=0.7,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
        respect_retry_after_header=True,
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session = requests.Session()
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update({
        "User-Agent": "BF-Labs-Clinical-Trial-Sponsor-Intelligence/1.1",
        "Accept": "application/json",
    })
    return session


def fetch_all_studies(
    session: requests.Session | None = None,
    page_size: int = PAGE_SIZE,
    timeout: int = REQUEST_TIMEOUT_SECONDS,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Fetch all matching records, following every nextPageToken.

    The same search filters are sent on every page. A repeated token or a
    response shorter than the API's reported totalCount raises an error rather
    than silently producing an incomplete ranking.
    """
    if not 1 <= page_size <= 1000:
        raise ValueError("page_size must be between 1 and 1000")

    session = session or build_session()
    base_params = {
        "query.cond": CONDITION_QUERY,
        "filter.advanced": PHASE_FILTER_QUERY,
        "pageSize": page_size,
        "countTotal": "true",
        "format": "json",
    }

    all_studies: list[dict[str, Any]] = []
    next_page_token: str | None = None
    seen_tokens: set[str] = set()
    total_count: int | None = None
    page_count = 0

    while True:
        params = dict(base_params)
        if next_page_token:
            params["pageToken"] = next_page_token

        response = session.get(STUDIES_ENDPOINT, params=params, timeout=timeout)
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError("Unexpected API response: top-level JSON payload is not an object")

        if page_count == 0:
            raw_total = payload.get("totalCount")
            if isinstance(raw_total, bool) or not isinstance(raw_total, int) or raw_total < 0:
                raise ValueError(
                    f"Unexpected API response: 'totalCount' must be a non-negative integer, got {raw_total!r}"
                )
            total_count = raw_total

        studies_on_page = payload.get("studies", [])
        if not isinstance(studies_on_page, list):
            raise ValueError("Unexpected API response: 'studies' is not a list")

        all_studies.extend(studies_on_page)
        page_count += 1

        token = payload.get("nextPageToken")
        if not token:
            break
        if token in seen_tokens:
            raise RuntimeError(
                "ClinicalTrials.gov returned a repeated page token; "
                "stopping to avoid an infinite loop."
            )
        seen_tokens.add(token)
        next_page_token = token

    if len(all_studies) != total_count:
        raise RuntimeError(
            f"Incomplete API retrieval: API totalCount={total_count}, "
            f"but {len(all_studies)} records were retrieved."
        )

    metadata = {
        "api_total_count": total_count,
        "records_retrieved": len(all_studies),
        "pages_retrieved": page_count,
        "page_size": page_size,
        "query_parameters": base_params,
    }
    LOGGER.info(
        "Retrieved %s study records across %s page(s).",
        len(all_studies), page_count,
    )
    return all_studies, metadata


def fetch_api_version(session: requests.Session | None = None) -> dict[str, Any]:
    """Retrieve the API version and registry data timestamp when available."""
    session = session or build_session()
    response = session.get(VERSION_ENDPOINT, timeout=REQUEST_TIMEOUT_SECONDS)
    response.raise_for_status()
    payload = response.json()
    return {
        "api_version": payload.get("apiVersion"),
        "data_timestamp": payload.get("dataTimestamp"),
    }
