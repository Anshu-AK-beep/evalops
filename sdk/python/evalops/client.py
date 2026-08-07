"""Thin HTTP client for the EvalOps API."""
import logging
import os
from concurrent.futures import ThreadPoolExecutor

import requests

logger = logging.getLogger("evalops")

DEFAULT_API_URL = "http://localhost:8000"
# Phase 1 scoring is synchronous server-side (judge calls are rate-limited),
# so a single /trace request can legitimately take several seconds -- this
# timeout is generous on purpose, not a sign something's wrong.
DEFAULT_TIMEOUT = 30.0


class EvalOpsClient:
    """Sends traces to the EvalOps API. Background thread submission by
    default so instrumented calls don't block on network/scoring latency --
    set background=False only for tests/scripts where you want to wait for
    the actual response (e.g. to inspect returned scores)."""

    def __init__(
        self,
        base_url: str | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        background: bool = True,
    ):
        self.base_url = (base_url or os.environ.get("EVALOPS_API_URL", DEFAULT_API_URL)).rstrip("/")
        self.timeout = timeout
        self.background = background
        self._executor = (
            ThreadPoolExecutor(max_workers=4, thread_name_prefix="evalops-trace") if background else None
        )

    def send_trace(self, payload: dict) -> None:
        if self.background:
            self._executor.submit(self._post, payload)
        else:
            self._post(payload)

    def _post(self, payload: dict) -> dict | None:
        try:
            resp = requests.post(f"{self.base_url}/trace", json=payload, timeout=self.timeout)
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            # Instrumentation should never be able to break the app it's
            # instrumenting -- log and move on, never raise into the caller.
            logger.warning("Failed to send trace to EvalOps API at %s: %s", self.base_url, e)
            return None


_default_client: EvalOpsClient | None = None


def get_default_client() -> EvalOpsClient:
    global _default_client
    if _default_client is None:
        _default_client = EvalOpsClient()
    return _default_client