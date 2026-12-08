# Benchmark tasks

`agent_tasks.json` is a live-library fixture, not a portable one. Its
`source_keys` are Zotero item keys and its `expected_record_id` values are
curated records from the maintainer's local library and corpus. The keys are
opaque identifiers, not credentials, and resolve to nothing in another library.

Offline checks validate only the JSON schema and task shape.
`scripts/benchmark_wiki.py`, `scripts/agent_smoke.py`, and the `live`-marked
tests are tied to the maintainer's corpus (including hardcoded queries and
fixture paths) and are not portable to arbitrary libraries.
