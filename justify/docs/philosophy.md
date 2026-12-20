# Philosophy

This page explains the reasoning behind JUSTIFY's design and, more importantly,
behind the decision to publish a goal that was not achieved. The code is small;
most of the interesting decisions are about what to trust, what to admit, and
what not to build.

## Why this exists

JUSTIFY started as an attempt to reduce the need for a person to physically
monitor everyone in a supervised room: passively observe network traffic, flag
probable contact with an AI service, and hand a human a shortlist of where to
look. It quickly became clear that the two halves of that sentence have very
different properties.

The capture half was tractable and got built. The flag-and-shortlist half
depended on seeing traffic that is routinely encrypted, tunnelled, or off-segment,
and on turning an IP-level observation into an accusation about a person. That
half was never built. It is published here as a failure with reasons, not as a
capability with a disclaimer.

## Principles

### 1. One number, honestly reproduced

There is exactly one result set: `benchmark/scorecard_results.json`, from one
command. If a number cannot be reproduced, it does not belong in the repository.
`tests/test_scorecard.py` checks that the prose and the JSON agree so this is a
mechanical rule, not a matter of discipline.

### 2. A clean benchmark can still measure the wrong thing

10/10 packets decoded and byte-identical replay are real results. They say
nothing about whether AI use can be detected or attributed, because no such
logic exists. TETRA's lesson — that recall measured on the index's own training
data is memorisation — has a sharper form here: a perfect score on a task the
project was *not* asked to do. The original-goal row sits in the same table as
the decode results for exactly that reason.

### 3. Cheapest layer first — and stop at the honest boundary

Decoding costs microseconds and is deterministic; any hypothetical detection
would cost more and be statistical. The intended order was decode → detect →
attribute. Only decode was built. The boundary is not a delay: it is where the
work stopped, and the [ethics](ethics.md) page explains why.

### 4. Fail closed, but know the cost

A guard that cannot see should not silently become an allow-all. For this
engine the equivalent is strict input validation: pcapng, modified pcap, wrong
linktype, and truncated records are rejected with a specific error rather than
parsed into nonsense. The cost is that some legitimate capture formats are not
supported. That tradeoff is named in [Limitations](limitations.md), not buried.

### 5. Data over code

Almost all detection logic in related systems lives in readable rule files, so
a reviewer can diff it without reading Python. JUSTIFY never acquired such
rules. Its `data/` folder contains a deterministic pcap fixture instead — the
honest residue of that principle: what remains tunable is test input, not
policy.

### 6. Corroborate weak evidence

A single signal should not decide anything consequential. The unbuilt detection
layer was intended to require two kinds of evidence before flagging. Since no
flag is emitted at all, the engine cannot produce a false accusation — a
property worth preserving rather than engineering past.

### 7. False positives are a first-class failure

A flag that prioritises a human for investigation is already a harm to that
person, even if a later human "clears" them. TETRA's 3.9% benign false-positive
rate is a warning about what happens when a statistical layer meets ordinary
vocabulary. For a tool aimed at people rather than prompts, there is no
acceptable false-positive rate that would justify automated triage.

### 8. Publish the failure

The README lists what was not achieved: no live capture, no detection, no
attribution, no UI, and an original purpose that was abandoned. An artifact
that reports only successes is marketing, not a record.

### 9. Capability is not authorization

Even if detecting and attributing AI use were technically reliable, that would
not answer whether it should be done. Observing a network and naming a person
are different acts with different ethical weights. The engine implements the
first and refuses to implement the second.

### 10. A triage flag is itself the harm

The original goal document says the tool is "not a verdict" and leaves outcomes
to humans. That framing does not neutralise the harm: in a classroom or exam,
being singled out *is* the consequence, regardless of who eventually decides
what to do with the flag. This principle is the reason the project stopped.

## Design tensions

| Tension | Choice in JUSTIFY | Consequence |
|---|---|---|
| Recall vs false positives | No detector at all | No misses, no accusations, no utility for the original goal |
| Local vs hosted | No external service, no dependencies | Nothing to leak, nothing to buy, no model to trust |
| Explainability vs coverage | Fields only, no inference | Every event is fully explainable; nothing is classified |
| Availability vs safety | Reject unsupported input strictly | Some capture formats cannot be read |
| Breadth vs honesty | P0 file replay only | Live capture deferred to a P1 that never arrived |

## Two lessons worth keeping

**A deterministic engine is easier to trust than a clever one.** Because
timestamps come from the capture record and events are frozen, replay is
byte-identical. That property made every later claim checkable and is the main
reason the code is worth preserving.

**The hardest part of a surveillance tool is the ethics, not the code.** The
engineering here took days; the question of whether to name a person took much
longer and ended the project. Publishing that reasoning is more useful than
publishing a detector nobody should run.

## What success means here

Not adoption, and not a benchmark win. Success is a reader being able to answer:
what does it do, how was it measured, where does it fail, why did it stop, and
what was learned. The documentation is written to that standard.
