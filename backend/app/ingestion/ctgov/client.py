"""ClinicalTrials.gov API v2 client: token-based pagination over /studies.

Verified against the live API (2026-12-25): pageSize up to 1000, ``nextPageToken`` cursor,
invalid tokens -> HTTP 400, ``fields=`` projection, and ``filter.advanced`` with
``AREA[LastUpdatePostDate]RANGE[YYYY-MM-DD,MAX]`` for incremental sync.
"""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Any

from app.ingestion.http import RetryingClient, SourceHTTPError

# Only the sections we normalize: excludes resultsSection (large; not used for search).
STUDY_FIELDS = "protocolSection,derivedSection,hasResults"
MAX_PAGE_SIZE = 1000


@dataclass
class Page:
    studies: list[Any]
    next_token: str | None
    total_count: int | None


class InvalidPageToken(Exception):
    pass


class CTGovClient:
    def __init__(self, http: RetryingClient):
        self.http = http

    def data_version(self) -> str | None:
        info = self.http.get_json("/version")
        return info.get("dataTimestamp") if isinstance(info, dict) else None

    def fetch_page(self, params: Mapping[str, Any], page_size: int, token: str | None) -> Page:
        query: dict[str, Any] = {
            **params,
            "pageSize": min(page_size, MAX_PAGE_SIZE),
            "fields": STUDY_FIELDS,
            "format": "json",
        }
        if token:
            query["pageToken"] = token
        else:
            query["countTotal"] = "true"
        try:
            data = self.http.get_json("/studies", params=query)
        except SourceHTTPError as exc:
            if token and exc.status_code == 400:
                raise InvalidPageToken(str(exc)) from exc
            raise
        if not isinstance(data, dict) or not isinstance(data.get("studies"), list):
            raise SourceHTTPError("unexpected /studies response shape")
        return Page(data["studies"], data.get("nextPageToken"), data.get("totalCount"))

    def iter_pages(
        self,
        params: Mapping[str, Any],
        page_size: int = MAX_PAGE_SIZE,
        start_token: str | None = None,
    ) -> Iterator[Page]:
        token = start_token
        while True:
            page = self.fetch_page(params, page_size, token)
            yield page
            if not page.next_token:
                return
            token = page.next_token
