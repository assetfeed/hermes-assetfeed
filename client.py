"""HTTP client for the AssetFeed API (standard library only)."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
import uuid
from typing import Any

API_BASE_URL = "https://api.assetfeed.com"
MODELS_URL = f"{API_BASE_URL}/api/v1/models"
DETECTOR_URL = f"{API_BASE_URL}/api/v1/ai-detector/checks"
CLASSIFIER_URL = f"{API_BASE_URL}/api/v1/classifier/classify"
KEY_ENV = "ASSETFEED_API_KEY"
# Cloudflare rejects the default Python-urllib agent (403, error 1010); keep in sync with plugin.yaml.
USER_AGENT = "hermes-assetfeed/0.1.0"
TIMEOUT_SECONDS = 60
_DETAIL_LIMIT = 300
_STATUS_LABELS = {
    401: "AssetFeed rejected the API key (401)",
    402: "Not enough AssetFeed credits (402)",
    429: "AssetFeed rate limit exceeded (429)",
}


class AssetFeedError(Exception):
    """A request failed; the message is safe to show to the model."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse every redirect so the Authorization header never reaches another host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, msg, headers, fp)


# The API never redirects; a 3xx is reported as an API error instead of being followed.
_OPENER = urllib.request.build_opener(_NoRedirect)


def api_key() -> str:
    try:
        from agent.secret_scope import get_secret  # provided by Hermes

        value = get_secret(KEY_ENV)
    except ImportError:  # running outside Hermes (tests, scripts)
        value = os.environ.get(KEY_ENV)
    return (value or "").strip()


def _detail(body: Any) -> str:
    if not isinstance(body, dict):
        return ""
    error = body.get("error")
    if isinstance(error, dict):
        return str(error.get("message") or error.get("code") or error.get("type") or "")
    return str(body.get("message") or body.get("detail") or error or "")


def _http_error(exc: urllib.error.HTTPError, key: str) -> AssetFeedError:
    raw = exc.read().decode("utf-8", "replace")
    try:
        detail = _detail(json.loads(raw))
    except ValueError:
        detail = raw.strip()
    # Redact before truncating so a key cut at the limit cannot leak in part.
    detail = detail.replace(key, "***")[:_DETAIL_LIMIT]
    label = _STATUS_LABELS.get(exc.code, f"AssetFeed API error ({exc.code})")
    return AssetFeedError(f"{label}: {detail}" if detail else label)


def post(url: str, *, json_body: dict | None = None, multipart: dict | None = None) -> dict:
    """POST JSON (or a multipart form of text fields) and return the JSON object answered."""
    key = api_key()
    if not key:
        raise AssetFeedError(f"Set {KEY_ENV} to an AssetFeed API key (https://assetfeed.com/api-keys).")
    headers = {"Authorization": f"Bearer {key}", "Accept": "application/json", "User-Agent": USER_AGENT}
    if multipart is not None:
        boundary = uuid.uuid4().hex
        data = b"".join(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
            for name, value in multipart.items()
        ) + f"--{boundary}--\r\n".encode()
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    else:
        data = json.dumps(json_body).encode()
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with _OPENER.open(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310 (fixed https host)
            body = json.loads(response.read())
    except urllib.error.HTTPError as exc:
        raise _http_error(exc, key) from exc
    except TimeoutError as exc:
        raise AssetFeedError(f"AssetFeed request timed out after {TIMEOUT_SECONDS} seconds.") from exc
    except (urllib.error.URLError, OSError) as exc:
        raise AssetFeedError(f"Could not reach the AssetFeed API: {type(exc).__name__}.") from exc
    except ValueError as exc:
        raise AssetFeedError("AssetFeed API returned a response that is not JSON.") from exc
    if not isinstance(body, dict):
        raise AssetFeedError("AssetFeed API returned an unexpected response shape.")
    return body
