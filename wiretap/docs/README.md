# Documentation index

WIRETAP is published as an engineering artifact. These pages are written so a
reader can answer four questions: what does it do, how was it measured, where
does it fail, and what was learned.

| Page | Question it answers |
|---|---|
| [Architecture](architecture.md) | What is under the hood: modules, state machine, thread boundary |
| [Usage](usage.md) | How to run, the console keys, the JSON API, replay, CA trust |
| [Configuration](configuration.md) | Environment variables, default paths, filtering knobs |
| [Results](results.md) | What the tests show, and what they do not |
| [Why it failed](why-it-failed.md) | Why the original goal was not achieved |
| [Limitations](limitations.md) | What is not supported or not robust |

## Snapshot history

There is exactly **one** result set in this repository: the test suite
run with `python -m pytest -q`. It is the authoritative result set for this
project. If the code changes, the tests are re-run; the numbers are not
quoted unless they are reproducible.

No earlier result set existed; no retired numbers are carried forward.
If the code, fixtures, or environment change, the tests must be re-run and
this table updated in the same commit. A second, contradictory result set
is not acceptable.