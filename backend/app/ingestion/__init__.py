"""Job ingestion from permitted sources only (official APIs, licensed or partner feeds).

Rules enforced in code, not just documented:
* sources come from a fixed catalogue (`catalog.py`): no user-supplied URLs;
* nothing is fetched until staff approve a source after reviewing its terms;
* robots.txt is honoured, requests are spaced out, and a 401/403 pauses the source;
* listings are stored as plain text, pass the same quality gate as posted jobs, and link back to
  the original with the source's attribution;
* every run records counts, timings and structured events for observability.
"""
