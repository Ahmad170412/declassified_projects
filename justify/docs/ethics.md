# Ethics

This page explains why JUSTIFY's original goal was not pursued. It is written
as part of the engineering record: the decision to stop is a design decision,
and leaving it undocumented would make the repository look like an unfinished
surveillance tool waiting to be completed.

## The original goal, restated plainly

The project set out to identify who was *likely* using an AI service on a
network in a supervised setting, so that a human would know where to look. The
output was explicitly triage-level: confidence scoring, roster matching, and
manual override, with the claim that the tool was "not a verdict."

That framing is accurate as far as it goes, but it omits the main ethical fact:
**the tool's output is a person selected for scrutiny**. In an exam or classroom,
selection is not a neutral input to a later decision. It is itself an adverse
event — it consumes the examiner's attention, marks the student, and can affect
how that student is treated from that moment on.

## Why "tool, not verdict" does not resolve it

- **Triage is an accusation with a lower standard of proof.** A detector that
  only "prioritises" still names someone, and humans anchor on the name they
  are given.
- **False positives cannot be harmless here.** A 3.9% false-positive rate is a
  known hazard even for prompt filters where the "subject" is text. Applied to
  people, it means routine, predictable wrongful suspicion.
- **The burden is asymmetric.** A flagged person has to explain that they were
  using a VPN, a hotspot, a shared device, or a security-research site. They
  usually cannot prove the negative.
- **Manual override is a weak safeguard under authority.** In a supervised
  setting the person reviewing the flag often has power over the person flagged.
  Safeguards that depend on that reviewer's goodwill are not structural.
- **Passive collection still needs legitimacy.** "We only observed traffic"
  does not answer whether the people observed knew, consented, or had a
  meaningful choice.

## Technical uncertainty compounds the ethical problem

The signal is probabilistic at every step: encrypted DNS hides hostnames, ECH
hides SNI, VPNs hide destinations, hotspots hide traffic altogether, and shared
CDN endpoints make any single address ambiguous. The original goal document
lists these limits itself.

A tool that is both **unreliable** and **aimed at people** is worse than either
problem alone: unreliability generates false targets, and the human-facing
framing makes those targets consequential. Improving the detector would not
remove the ethical issue; it would only make the harm more efficient.

## What was done instead

The ethically neutral layer was kept and polished:

- The engine decodes packets into immutable events. It never classifies a
  service, never checks a domain against a list, and never outputs a person's
  name, identity, or roster position.
- There is no `/filter` and no `/mapping`. Those modules were not stubbed,
  deferred, or left as an easy next commit — they are absent by decision.
- Configuration fields for live capture and BPF are labelled as P1 placeholders
  and do nothing, so nobody can accidentally believe the tool is deployable.
- The documentation states the purpose that was abandoned, in
  [original-goal.md](original-goal.md), alongside the reasons in
  [why-it-failed.md](why-it-failed.md). Hiding the old goal would let a future
  reader reconstruct it as a "missing feature."

## Legitimate uses of what remains

A passive decoder with no inference layer is useful for: network debugging,
traffic accounting, teaching protocol anatomy, reproducible-pipeline research,
and as a test fixture generator. These uses observe infrastructure rather than
target individuals, and the engine gives them no capability to do the latter.

## Publication rationale

Publishing the code and the failure together serves three purposes:

1. It records that a technically competent implementation can still be the
   wrong thing to build.
2. It gives anyone considering a similar tool the argument against it in a
   form they can cite, including the limits that make it unreliable.
3. It preserves the parts that are genuinely reusable, without presenting them
   as a surveillance capability.

If a reader takes one thing from this project, it should be the distinction at
the centre of it: **capability is not authorization**. Knowing how to observe a
network does not settle whether naming a person is acceptable.
