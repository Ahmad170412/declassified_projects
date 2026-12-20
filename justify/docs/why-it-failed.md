# Why it failed

JUSTIFY failed for three overlapping reasons: the detection problem was
technically unreliable, the modules that would have made it useful were never
built, and the central goal crossed an ethical line. This page records all three
without treating any one as the sole cause.

## 1. The technical problem does not hold up

The original goal assumed that observing network traffic in a room could reveal
which AI service someone was using. Ordinary network behaviour breaks that
assumption in ways a passive observer cannot fix:

| Condition | Effect on a passive capture |
|---|---|
| VPNs and proxies | The visible destination is the tunnel endpoint, not the AI service |
| DNS-over-HTTPS / DNS-over-TLS | No hostname to inspect, even if hostnames were meaningful |
| Encrypted Client Hello | The TLS server name is not on the wire |
| Personal hotspot / cellular | Traffic never crosses the observed segment |
| Shared NAT / CDN endpoints | An address does not identify one service or one person |
| Endpoint churn | Service IPs and domains change, invalidating static lists |
| Multiple segments / VLANs | One interface sees only its own broadcast domain |
| Capture privileges | Promiscuous mode depends on host permissions and platform support |

Even with perfect decoding, these are not edge cases to be patched later — they
are the normal state of modern networks. The original `GOAL.md` admitted all of
them under "Limits and non-goals," which is itself a sign that the central claim
was never defensible.

## 2. The ambitious modules were never built

What shipped is P0: file replay, decode, events, sinks, health, CLI. Everything
that would have made the tool serve its stated purpose was left as a reference
in code comments and configuration fields:

| Intended component | Status | Evidence |
|---|---|---|
| Live libpcap backend (P1) | Not built | `run()` raises a `CaptureError` pointing at P1 for `--iface` |
| BPF filtering | Not built | `bpf` field exists; never read |
| `/filter` AI-service detection | Not built | Referred to in `__init__.py`; no module exists |
| `/mapping` device/person attribution | Not built | Referred to in `__init__.py`; no module exists |
| Roster matching, confidence scoring, manual override | Not built | Only in the original goal text |
| Flask process and UI | Not built | Env vars exist "so the eventual Flask process can pass settings through" |
| Promiscuous/read-timeout/buffer settings | Dead placeholders | Fields validated or stored, never applied |

A project whose purpose is "identify who is using AI" and whose implementation
stops at "decode an Ethernet frame" has not delivered its purpose. Calling the
engine a success would be counting the easy half and ignoring the missing half.

## 3. The ethical problem was the real blocker

Detecting traffic is one thing; turning it into a shortlist of people is
another. The original goal framed the output as "triage-level" and insisted it
was "a tool, not a verdict." That framing is not sufficient:

- In a supervised room, being flagged *is* the consequence. The shortlist is
  the harm, whether or not a human later overrules it.
- Attribution is probabilistic, so the people most likely to be wrongly flagged
  are those whose traffic merely resembles the pattern — students using
  security-tools documentation, shared devices, or unusual networks.
- Consent and notification were assumed rather than established. Passive
  monitoring of people who have not agreed to it is not made acceptable by
  calling the result a signal.
- The power asymmetry between an examiner and a student makes "manual override"
  a weak safeguard. A flagged person must prove a negative.
- The deployment framing — exams, classrooms, single rooms — is exactly a
  setting where a false positive has lasting consequences.

These are reasons not to build the second half, not reasons to build it more
carefully. See [Ethics](ethics.md) for the full analysis.

## What was actually reliable

Kept as the artifact, with their measured results:

- The classic pcap reader, including both byte orders and both timestamp
  resolutions, with strict rejection of formats it cannot decode.
- The never-raises decoder across Ethernet/VLAN/QinQ, IPv4, IPv6, TCP, UDP,
  fragments, and malformed input.
- Frozen, serialisable events with deterministic replay.
- Sink isolation and health counters with no silent loss.
- The CLI and the one-command scorecard.

These are enough for network debugging, teaching, and reproducibility research.
They are not enough for the original purpose, and were never presented as such.

## What to take from the failure

1. Separate "can I observe this" from "may I act on it" early, before building
   infrastructure whose existence pressures someone to finish the job.
2. A plan with `/filter` and `/mapping` as future modules is not a near-term
   roadmap if those modules are the whole point.
3. Publish the negative result with the same care as the positive one. The code
   without this page would read as an unfinished detector rather than a
   deliberate stop.
