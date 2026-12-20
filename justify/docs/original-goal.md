> **PROVENANCE DOCUMENT — SUPERSEDED.** This is the project's original
> `GOAL.md`, reproduced verbatim below. None of the detection or attribution
> capability it describes was implemented. It is kept so a reader can see the
> original ambition and judge the reasons it was abandoned; see
> [Why it failed](why-it-failed.md) and [Ethics](ethics.md). The authoritative
> description of what shipped is the project [README](../README.md).

---

# Project Justice — Goal

## Purpose

Project Justice provides a tool to help identify **who is likely using AI services** on a network during situations where AI use is restricted (e.g., single rooms, classrooms, exams, or similar supervised settings). Its purpose is to **attribute probable AI-service usage to a person or device for further human investigation**, reducing the need for someone to physically monitor everyone in the room.

## What the tool provides

- **Detection signal:** Best-effort detection of network activity associated with known AI services/endpoints, based on traffic that can be observed by passive network sniffing.
- **Attribution (triage-level):** Best-effort attribution to a probable person/device using available network signals (e.g., passive discovery, hostname/probe information where available), with **confidence scoring, roster matching, and manual override**. This is intended to prioritize where humans should look, not to produce certainty on its own.
- **A tool, not a verdict:** We hand operators a tool to detect who is likely using AI. What they do with that information — investigation process, policy decisions, evidence handling, and any outcomes — is up to them, not us.

## Deployment assumptions

- Designed for environments such as **single rooms and classrooms**.
- **Do not assume Wi‑Fi or network control.** The tool should be deployable on any device that supports **passive network sniffing**, subject to the host's permissions/capabilities and the traffic visible to that device.
- Effectiveness depends on what traffic is actually observable from the deployment point (e.g., the device's network segment/interface and capture privileges).

## Limits and non-goals

- **Best-effort triage signal, not proof.** A flag indicates probable contact with an AI-related service; it does not prove cheating, intent, or the content of any interaction.
- **Not exhaustive.** Detection and attribution can miss or misattribute activity due to factors such as VPNs/proxies, personal hotspots/cellular data, DNS-over-HTTPS/DoT, Encrypted Client Hello (ECH), unseen network segments, shared NAT/CDN endpoints, endpoint changes, device/network behavior, or lack of capture visibility.
- **Attribution is probabilistic.** Hostnames, probe responses, roster matching, and manual assignments improve triage but do not guarantee correct identification.
- **No automated enforcement implied.** The tool supports human-led investigation; it is not positioned as an automatic punitive system.
- **Authorized use only.** Deployment and monitoring must comply with applicable laws, institutional policies, and authorization/consent requirements.

---

## Assessment

The "Limits and non-goals" section already concedes that detection and
attribution are unreliable under the ordinary conditions listed there. Those
are not residual edge cases; they are the normal state of encrypted, mobile,
multi-segment networks. The capability described in "What the tool provides"
was never built, and the reason to stop was ethical rather than a matter of
getting the thresholds right. See [Why it failed](why-it-failed.md) and
[Ethics](ethics.md).
