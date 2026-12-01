#!/usr/bin/env python3
"""Tests for the Pennsylvania New Businesses MCP tools.

The live filings API needs a real key, so the API seam
(_api_get) is stubbed: these tests pin the wrapper's own
behavior, which parameters each tool sends (state always
fixed to PA), how bad input is rejected before any
call, and that a missing key is an error, never a silent
unauthenticated call. One live check runs only when
FILINGS_API_KEY is set in the environment.

Run: python3 -m unittest discover -s tests -v   (from the repo root)
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))))

import mcp_server as srv  # noqa: E402


class StubFetch:
    """Records (path, params, key); answers from a handler."""

    def __init__(self, handler):
        self.calls = []
        self.handler = handler

    def __call__(self, path, params, key):
        self.calls.append((path, dict(params), key))
        return self.handler(path, params)


PAGE = {"count": 7, "limit": 25, "offset": 0, "results": [],
        "scope": {"type": "state", "state": "PA"}}


class NewestBusinesses(unittest.TestCase):
    def test_params_carry_fixed_state(self):
        stub = StubFetch(lambda p, q: dict(PAGE))
        srv.newest_businesses_impl("k", days=30, limit=10,
                                   fetch=stub)
        path, params, key = stub.calls[0]
        self.assertEqual(path, "/v1/businesses")
        self.assertEqual(params, {"state": "PA",
                                  "age_days": 30, "limit": 10})

    def test_bad_days_rejected(self):
        stub = StubFetch(lambda p, q: {})
        out = srv.newest_businesses_impl("k", days=0, fetch=stub)
        self.assertEqual(out["error"], "bad_days")
        self.assertEqual(stub.calls, [])


class ByCategory(unittest.TestCase):
    def test_params_pass_through(self):
        stub = StubFetch(lambda p, q: dict(PAGE))
        srv.businesses_by_category_impl(
            "k", " Construction-and-Trades ", limit=5, fetch=stub)
        path, params, key = stub.calls[0]
        self.assertEqual(params, {"state": "PA",
                                  "category":
                                  "construction-and-trades",
                                  "age_days": None, "limit": 5})

    def test_blank_category_rejected(self):
        stub = StubFetch(lambda p, q: {})
        out = srv.businesses_by_category_impl("k", "  ",
                                              fetch=stub)
        self.assertEqual(out["error"], "bad_category")
        self.assertEqual(stub.calls, [])


class ByNeed(unittest.TestCase):
    def test_params_pass_through(self):
        stub = StubFetch(lambda p, q: dict(PAGE))
        srv.businesses_by_need_impl("k", "needs-bookkeeping",
                                    days=60, fetch=stub)
        path, params, key = stub.calls[0]
        self.assertEqual(params, {"state": "PA",
                                  "need": "needs-bookkeeping",
                                  "age_days": 60, "limit": 25})

    def test_blank_need_rejected(self):
        stub = StubFetch(lambda p, q: {})
        out = srv.businesses_by_need_impl("k", None, fetch=stub)
        self.assertEqual(out["error"], "bad_need")
        self.assertEqual(stub.calls, [])


class StateCount(unittest.TestCase):
    def test_count_read_from_page(self):
        stub = StubFetch(lambda p, q: {
            "count": 2386129, "limit": 1, "offset": 0,
            "results": [], "age_reference_date": "2026-11-20"})
        out = srv.state_count_impl("k", fetch=stub)
        self.assertEqual(out["state"], "PA")
        self.assertEqual(out["count"], 2386129)
        self.assertEqual(out["days"], "all")
        path, params, key = stub.calls[0]
        self.assertEqual(params["limit"], 1)

    def test_api_error_passes_through(self):
        stub = StubFetch(lambda p, q: {"error": "quota_exceeded"})
        out = srv.state_count_impl("k", fetch=stub)
        self.assertEqual(out["error"], "quota_exceeded")


class MissingKey(unittest.TestCase):
    def test_missing_key_message(self):
        os.environ.pop("FILINGS_API_KEY", None)
        key, err = srv._require_key(None)
        self.assertIsNone(key)
        self.assertEqual(err["error"], "missing_api_key")
        self.assertIn("Free keys are self serve", err["detail"])


@unittest.skipUnless(os.environ.get("FILINGS_API_KEY"),
                     "live check needs FILINGS_API_KEY")
class LiveCheck(unittest.TestCase):
    def test_state_count_live(self):
        out = srv.state_count_impl(os.environ["FILINGS_API_KEY"])
        self.assertEqual(out["state"], "PA")
        self.assertEqual(out["count"], 2386129)


if __name__ == "__main__":
    unittest.main()
