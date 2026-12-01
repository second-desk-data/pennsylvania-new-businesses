# Pennsylvania New Businesses: MCP Server

I collect new business filings from Secretary of State
records in nine states, and this is the Pennsylvania slice of that
collection. When I work one state, I want its newest filings
first, cut by industry or by what a new business is likely to
need next, and I want the size of the pool before I spend
quota pulling the list. That is exactly what these four tools
do, with the state fixed to Pennsylvania so nothing from the other
eight states ever leaks into an answer.

**2,386,129 filings in Pennsylvania · part of 5,827,957
filings across 9 states · my own live filings API**
(dataset generated 2026-11-26, refreshed from the state
sources).

## Tools

| Tool | What it does |
|---|---|
| `newest_businesses(days, limit)` | The newest filings in Pennsylvania: business name, entity type, filing date, city and region, industry category, likely need segments, and the state charter number. days means filed within the last N days of the dataset's newest Pennsylvania filing. |
| `businesses_by_category(category, days, limit)` | New Pennsylvania filings in one industry category, named by a slug from the filings API taxonomy: every new restaurant, trucking company or salon filed in the state. |
| `businesses_by_need(need, days, limit)` | New Pennsylvania filings in one likely need segment: businesses likely to need bookkeeping, a website, commercial insurance and the like. |
| `state_count(days)` | How many Pennsylvania filings are in the dataset, in total or within a filing age window, without pulling the list. |

Every filing row is a real record from a Secretary of State
source: name as filed, entity type, filing date, city,
county or parish, and the charter number that identifies it.

## This slice

| | |
|---|---|
| Filings in Pennsylvania | 2,386,129 |
| Filed in the last 90 days of the dataset | 29,431 |
| Largest classified industry | Construction & Trades, 139,516 |
| Flagged as likely to need bookkeeping | 1,925,126 |

Top classified industries in Pennsylvania (the rest of the taxonomy
is in the API's `/v1/categories` answer for the state):

| Industry | Filings |
|---|---|
| Construction & Trades | 139,516 |
| Real Estate & Property | 130,809 |
| Professional Services | 93,124 |

## Run it

1. Install the one dependency, the official Python MCP SDK:

   ```bash
   pip install -r requirements.txt
   ```

2. Get a free key from my filings API. Keys are self serve:
   send a POST to `/v1/keys` with your email and the key is
   issued at once, 50 calls a day on the free tier.

   ```bash
   curl -X POST https://la-new-business-filings-api.onrender.com/v1/keys \
     -H 'Content-Type: application/json' \
     -d '{"email": "you@example.com"}'
   ```

3. Set the key and start the server over stdio, the default
   transport:

   ```bash
   export FILINGS_API_KEY=<redacted>
   python3 mcp_server.py
   ```

For a hosted setup, the HTTP transport answers on `/mcp`,
takes the key in the `X-API-Key` header, and serves a plain
`GET /health`:

```bash
python3 mcp_server.py --transport streamable-http
```

With no key set, the server still boots and lists its tools;
a tool call answers with a plain message that a key is
needed and where to get a free one. The API base URL can be
overridden with `FILINGS_API_BASE`. Tests:
`python3 -m unittest discover -s tests -v`.

## Worked example

Asking for the newest Pennsylvania filings from the last 90 days
of the dataset, five at a time (trimmed here to the fields
that identify a filing; the real answer carries the full
record):

```json
{
 "count": 29431,
 "limit": 5,
 "offset": 0,
 "age_reference_date": "2026-10-31",
 "results": [
  {
   "name": "Powerhouse Grp Llc",
   "state": "PA",
   "city": "Upper Darby",
   "filing_date": "2026-10-31",
   "entity_type": "LLC",
   "charter_number": "0016050112",
   "category": "Other / Unclassified"
  },
  {
   "name": "Harp Creative Llc",
   "state": "PA",
   "city": "Gibsonia",
   "filing_date": "2026-10-30",
   "entity_type": "LLC",
   "charter_number": "0016050104",
   "category": "Other / Unclassified"
  }
 ]
}
```

Read it the way I do: 29,431 Pennsylvania filings landed
in the last 90 days of the dataset, the newest dated
2026-10-31, and the first of them is Powerhouse Grp Llc,
filed 2026-10-31 in Upper Darby.
That is a lead list with the ink still wet, straight from
the state source.

## Honest limits

- **Industry category is inferred from the business name**
  by my classifier. A filing lands in a category when its
  name signals it; generic names land in Other /
  Unclassified (1,594,877 of the 2,386,129
  Pennsylvania filings). Treat a category as a strong signal, not
  a registry fact.
- **Need segments are likely need inferences.** Every new
  business needs a website and a phone setup in this data,
  and 1,925,126 of the Pennsylvania filings are flagged
  as likely to need bookkeeping. A segment is a reason to
  call, never a verified requirement.
- **Filtered queries are the fast path on this API.** State,
  category and need filters are indexed and answered in
  seconds during testing. The slow path on the hosted API
  is a free text name search, about a minute a page, and
  this server never runs one. The host is a free tier and
  can answer 502 while it cycles; the client retries once.
- **Dates are as the state source publishes them.** The
  dataset's newest Pennsylvania filing is dated 2026-10-31, and
  the age windows anchor to that date, not to today. A few
  records across the dataset carry future dates exactly as
  the source printed them. The dataset is refreshed from
  the state sources; it is not a real time feed.
- **Coverage is Pennsylvania only.** The other eight states live
  in their own slice servers and in the full filings API.
  This server cannot return another state's filings.
- **Your key, your quota.** Every tool call is a call to my
  filings API under your own key, with the same scope and
  daily limits as a direct REST call.

## License

MIT: see `LICENSE`. The filings data is compiled from public
Secretary of State records and served by my New Business
Filings API.
