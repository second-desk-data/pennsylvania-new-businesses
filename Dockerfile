# Pennsylvania New Businesses: MCP server
# Builds a self-contained image that runs the server over stdio,
# exactly as the README specifies: python mcp_server.py
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

# Dependencies first, for layer caching. The API client is
# stdlib only; requirements.txt carries only the MCP SDK.
COPY requirements.txt ./
RUN python -m pip install --break-system-packages --no-cache-dir -r requirements.txt

COPY . .

# No secrets are baked into this image. The server is a thin
# wrapper over the hosted filings API and takes the caller's own
# key at runtime:
#   FILINGS_API_KEY   (env var for stdio; X-API-Key header for HTTP)
#   FILINGS_API_BASE  (optional API base URL override)
# Without a key the server still boots and lists its tools; tool
# calls report the missing key instead of failing to start.

# stdio is the server's default transport.
CMD python mcp_server.py
