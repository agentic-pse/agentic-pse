# Benchmark tasks

`agent_tasks.json` is a live-library fixture, not a portable one. Its
`source_keys` are Zotero item keys and its `expected_record_id` values are
curated records from the maintainer's local library and corpus. The keys are
opaque identifiers, not credentials, and resolve to nothing in another library.

Offline checks only validate the task shape. `scripts/benchmark_wiki.py`,
`scripts/agent_smoke.py`, and the `live`-marked tests need a matching corpus; to
run them against your own, pass `--tasks` with your own keys and record IDs.
