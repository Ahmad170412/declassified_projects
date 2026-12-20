# Release assets

Large capture files are intentionally **not** committed. This folder is a
staging placeholder for artefacts that are distributed as GitHub release
assets rather than in git.

Nothing is required to reproduce the published scorecard: `data/sample.pcap`
is small, hand-built, and committed, and `benchmark/make_fixtures.py`
regenerates it byte-for-byte. If a larger real-world capture is ever added for
research, it must be anonymised, licensed for redistribution, and documented in
`docs/data-and-provenance.md` first.
