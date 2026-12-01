#!/usr/bin/env python3
"""
Pennsylvania New Businesses: MCP server (Model Context Protocol).

The Pennsylvania slice of the Second Desk New Business Filings API:
2,386,129 business filings from Secretary of State
records in Pennsylvania, one state out of the nine the full dataset
covers (AK, CO, CT, FL, IA, LA, NY, OR, PA; 5,827,957 records,
data generated 2026-11-26). The tools slice this state's
filings the way a lead list is actually cut:

    newest_businesses     the newest filings in Pennsylvania, from
                          the last N days of filings
    businesses_by_category  newest filings in one industry
                          category (a slug from the API's
                          /v1/categories taxonomy)
    businesses_by_need    newest filings in one likely need
                          segment (the things a new business is
                          likely to buy next)
    state_count           how many Pennsylvania filings match a
                          filing age window, before spending
                          quota on the full list

This server is a thin, honest wrapper: it holds no data and no
keys of its own. Every tool call is one call to the live
filings API (GET /v1/businesses, state fixed to PA) with
the caller's own API key, and the API's scope and daily quota
rules apply exactly as they do to a direct REST call.
Industry category is inferred from the business name by the
API's classifier, and need segments are likely need
inferences. Both are labeled as such in the API's responses
and neither is a verified fact about a business.

API key: supply your own filings API key:
    * stdio transport: set the FILINGS_API_KEY environment
      variable.
    * streamable-http transport: send the key in the X-API-Key
      header of the MCP HTTP requests (read per-request);
      FILINGS_API_KEY is the fallback when no header is present.
Free keys are self serve at the API site (POST /v1/keys on the
API base URL below). The API base URL defaults to the hosted
service and can be overridden with FILINGS_API_BASE.

With no key set, the server still boots and lists its tools;
tool calls return a clear message that a key is needed.

age_days semantics are the API's: filed within the last N days
of the dataset's newest Pennsylvania filing. The dataset is
refreshed from the state sources; it is not a real time feed.

Requirements: the official Python MCP SDK:

    pip install -r requirements.txt        # pins mcp>=1.2,<2

Run:
    python3 mcp_server.py                          # stdio (default)
    python3 mcp_server.py --transport streamable-http --port 8801
The streamable-http transport also serves a plain GET /health
for host health checks alongside the MCP endpoint at /mcp.
"""

import argparse
import http.client
import json
import os
import sys
import urllib.parse
from typing import Optional

from mcp.server.fastmcp import Context, FastMCP

API_BASE = os.environ.get(
    "FILINGS_API_BASE",
    "https://la-new-business-filings-api.onrender.com").rstrip("/")
API_SITE = "https://la-new-business-filings-api.onrender.com"
STATE = "PA"
STATE_NAME = "Pennsylvania"
STATE_RECORDS = 2386129
DATASET_RECORDS = 5827957
DATASET_GENERATED_AT = "2026-11-26"

mcp = FastMCP(
    "Pennsylvania New Businesses",
    instructions=(
        "New business filings in Pennsylvania from Secretary of "
        "State records: 2,386,129 filings, one state "
        "slice of the 5,827,957 record filings dataset. Slice "
        "the newest filings by filing age, industry category, "
        "or likely need segment, or count the pool first. "
        "Every call uses the caller's own filings API key and "
        "counts against its daily quota, exactly like the REST "
        "API. Industry is inferred from the business name and "
        "need segments are likely need inferences, never "
        "verified facts."),
)


# ---------------------------------------------------------------------------
# Auth: the caller's own key, same rule as the other Second Desk servers
# ---------------------------------------------------------------------------


def _caller_key(ctx):
    """X-API-Key header (HTTP transport) or FILINGS_API_KEY env (stdio)."""
    if ctx is not None:
        try:
            request = ctx.request_context.request
            if request is not None:
                key = request.headers.get("X-API-Key")
                if key:
                    return key
        except Exception:
            pass  # stdio transport has no HTTP request: env fallback
    return os.environ.get("FILINGS_API_KEY")


def _require_key(ctx):
    key = _caller_key(ctx)
    if not key:
        return None, {
            "error": "missing_api_key",
            "detail": "A filings API key is needed for this call. "
                      "Set the FILINGS_API_KEY environment variable "
                      "(stdio) or send the X-API-Key header "
                      "(streamable-http). Free keys are self serve "
                      f"at {API_SITE}: POST /v1/keys with your "
                      "email and the key is issued at once.",
        }
    return key, None


# ---------------------------------------------------------------------------
# API client (stdlib only). One seam: tests stub _api_get.
#
# Built on http.client rather than urllib on purpose: urllib's
# default request headers (Connection: close, Accept-Encoding:
# identity) make the hosted API's proxy drop long responses.
# Measured on the live API, a plain http.client request with
# clean headers answered where urllib failed with
# IncompleteRead. One retry covers the host's occasional 502
# while it cycles.
# ---------------------------------------------------------------------------


def _api_get(path, params, key):
    qs = urllib.parse.urlencode(
        {k: v for k, v in params.items() if v is not None})
    url = f"{API_BASE}{path}?{qs}" if qs else f"{API_BASE}{path}"
    parts = urllib.parse.urlparse(url)
    target = parts.path + (f"?{parts.query}" if parts.query else "")
    conn_cls = (http.client.HTTPSConnection
                if parts.scheme == "https"
                else http.client.HTTPConnection)
    last_error = None
    for _attempt in range(2):
        con = conn_cls(parts.hostname, parts.port, timeout=120)
        try:
            con.putrequest("GET", target, skip_accept_encoding=1)
            con.putheader("Accept", "application/json")
            con.putheader("User-Agent", "pennsylvania-new-businesses-mcp/1.0")
            con.putheader("X-API-Key", key)
            con.endheaders()
            resp = con.getresponse()
            status = resp.status
            raw = resp.read()
        except Exception as exc:  # network down, DNS, timeout,
            last_error = {"error": "api_unreachable",  # dropped read
                          "detail": f"The filings API did not "
                                    f"answer: {exc}"}
            continue
        finally:
            con.close()
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            body = None
        if status == 502:
            last_error = body or {
                "error": "http_502",
                "detail": "The filings API returned an error "
                          "with no readable body."}
            continue
        if body is None:
            return {"error": f"http_{status}",
                    "detail": "The filings API returned an error "
                              "with no readable body."}
        return body
    return last_error


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------


def _check_days(days):
    if days is None:
        return None, None
    if int(days) < 1:
        return None, {"error": "bad_days",
                      "detail": "days must be a positive integer."}
    return int(days), None


def _clamp_limit(limit):
    return min(max(int(limit), 1), 100)


# ---------------------------------------------------------------------------
# Tool implementations (plain functions; the MCP tools wrap these)
# ---------------------------------------------------------------------------


def newest_businesses_impl(key, days=90, limit=25, fetch=None):
    fetch = fetch or _api_get
    d, err = _check_days(days)
    if err:
        return err
    return fetch("/v1/businesses",
                 {"state": STATE, "age_days": d,
                  "limit": _clamp_limit(limit)}, key)


def businesses_by_category_impl(key, category=None, days=None,
                                limit=25, fetch=None):
    fetch = fetch or _api_get
    cat = (category or "").strip().lower()
    if not cat:
        return {"error": "bad_category",
                "detail": "category is required: an industry slug "
                          "from the filings API's /v1/categories "
                          "taxonomy, e.g. 'food-and-restaurants' "
                          "or 'construction-and-trades'."}
    d, err = _check_days(days)
    if err:
        return err
    return fetch("/v1/businesses",
                 {"state": STATE, "category": cat, "age_days": d,
                  "limit": _clamp_limit(limit)}, key)


def businesses_by_need_impl(key, need=None, days=None, limit=25,
                            fetch=None):
    fetch = fetch or _api_get
    nd = (need or "").strip().lower()
    if not nd:
        return {"error": "bad_need",
                "detail": "need is required: a likely need segment "
                          "slug from the filings API's "
                          "/v1/categories taxonomy, e.g. "
                          "'needs-bookkeeping' or "
                          "'needs-commercial-insurance'."}
    d, err = _check_days(days)
    if err:
        return err
    return fetch("/v1/businesses",
                 {"state": STATE, "need": nd, "age_days": d,
                  "limit": _clamp_limit(limit)}, key)


def state_count_impl(key, days=None, fetch=None):
    fetch = fetch or _api_get
    d, err = _check_days(days)
    if err:
        return err
    body = fetch("/v1/businesses",
                 {"state": STATE, "age_days": d, "limit": 1}, key)
    if "error" in body:
        return body
    out = {"state": STATE, "state_name": STATE_NAME,
           "count": body.get("count"),
           "days": d if d is not None else "all"}
    if body.get("age_reference_date"):
        out["age_reference_date"] = body["age_reference_date"]
    return out


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------


@mcp.tool()
def newest_businesses(
    ctx: Context,
    days: int = 90,
    limit: int = 25,
) -> dict:
    """The newest business filings in Pennsylvania: the freshest
    leads in this state's slice. days means filed within the
    last N days of the dataset's newest Pennsylvania filing.
    Returns the API's {count, limit, offset, results, scope}
    page, newest first: business name, entity type, filing
    date, city and region, industry category, likely need
    segments, and the state charter number. Uses your own
    filings API key; counts against its daily quota."""
    key, err = _require_key(ctx)
    if err:
        return err
    return newest_businesses_impl(key, days=days, limit=limit)


@mcp.tool()
def businesses_by_category(
    ctx: Context,
    category: str,
    days: Optional[int] = None,
    limit: int = 25,
) -> dict:
    """New Pennsylvania filings in one industry category: every new
    restaurant, trucking company or salon filed in the state,
    by the category you name. The category is a slug from the
    filings API's /v1/categories taxonomy and is required; it
    is inferred from the business name by the API's
    classifier, so it is a strong signal, not a registry fact.
    Optional days narrows to filings from the last N days of
    the dataset. Uses your own filings API key."""
    key, err = _require_key(ctx)
    if err:
        return err
    return businesses_by_category_impl(key, category=category,
                                       days=days, limit=limit)


@mcp.tool()
def businesses_by_need(
    ctx: Context,
    need: str,
    days: Optional[int] = None,
    limit: int = 25,
) -> dict:
    """New Pennsylvania filings in one likely need segment:
    businesses likely to need bookkeeping, a website,
    commercial insurance and the like. The need is a slug from
    the filings API's /v1/categories taxonomy and is required.
    Segments are likely need inferences from the filing,
    labeled as such: a reason to call, not a verified
    requirement. Optional days narrows to the last N days of
    the dataset. Uses your own filings API key."""
    key, err = _require_key(ctx)
    if err:
        return err
    return businesses_by_need_impl(key, need=need, days=days,
                                   limit=limit)


@mcp.tool()
def state_count(
    ctx: Context,
    days: Optional[int] = None,
) -> dict:
    """How many Pennsylvania filings are in the dataset, in total
    or within a filing age window, without pulling the list:
    the size of the pool before you spend quota on it. Omit
    days for the state's full total. Uses your own filings API
    key (one lightweight call)."""
    key, err = _require_key(ctx)
    if err:
        return err
    return state_count_impl(key, days=days)


try:
    from starlette.responses import JSONResponse

    @mcp.custom_route("/health", methods=["GET"])
    async def _health(request):  # hosted health check (HTTP transport)
        return JSONResponse({
            "status": "ok", "service": "pennsylvania-new-businesses-mcp",
            "api_base": API_BASE, "state": STATE,
            "state_records": STATE_RECORDS,
            "dataset_records": DATASET_RECORDS,
            "dataset_generated_at": DATASET_GENERATED_AT})
except Exception:  # older SDK without custom_route: hosted check
    pass               # falls back to /mcp; stdio is unaffected


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--transport", choices=["stdio", "streamable-http"],
                    default="stdio")
    try:
        default_port = int(os.environ.get("PORT", "8801"))
    except ValueError:
        default_port = 8801
    ap.add_argument("--port", type=int, default=default_port,
                    help="streamable-http listen port "
                         "(default: PORT env var, else 8801)")
    ap.add_argument("--host", default="127.0.0.1",
                    help="streamable-http bind address")
    args = ap.parse_args()
    if args.transport == "streamable-http":
        mcp.settings.host = args.host
        mcp.settings.port = args.port
    print(f"Pennsylvania New Businesses MCP server: {STATE_RECORDS} "
          f"records in {STATE} via {API_BASE}, "
          f"transport={args.transport}", file=sys.stderr)
    mcp.run(transport=args.transport)


if __name__ == "__main__":
    main()
