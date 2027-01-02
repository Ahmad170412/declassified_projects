# Why it failed

WIRETAP was originally built to answer a personal need: a single‑command macOS proxy
that lets you pause, edit, and forward any HTTP(S) request from a browser without
touching the terminal. The goal was “zero‑friction, single‑file reproducibility”.

---

## Technical limits

1. **macOS‑only.** The dedicated Chrome profile, keychain CA trust, and `os.execv` venv
   re‑execution are macOS specifics. No portable path exists for Linux or Windows.
2. **Chrome profile isolation.** Launching Chrome with `--user-data-dir` and a dedicated
   profile works on the author’s machine, but fails if Chrome is not installed, the
   profile directory is locked, or the user’s macOS version blocks the launch.
3. **Port 5000 contention.** macOS AirPlay Receiver (and other system services) often
   bind port 5000. The tool reports the conflict and suggests `--gui-port <other>`,
   but this is not discoverable for first‑time users.
4. **mitmproxy API stability.** The addon API (`InterceptAddon`, `runner.start()`)
   has had breaking changes between minor versions; the tool pins `mitmproxy>=12.0,<13`
   but the ecosystem moves quickly.
5. **Keychain trust flow.** `--setup-ca` generates the CA and adds it to the login
   keychain, but some corporate macOS images restrict keychain modifications, so the
   proxy cannot intercept HTTPS on those machines.

---

## Design decisions that became bottlenecks

- **Single‑file entry point (`main.py`).** The promise that `python3 main.py` does everything
  forced the code to inline CA generation, venv switching, Chrome launching, and Flask
  startup. This made the code hard to reason about and to test in isolation.
- **No external build step.** The console is a vanilla‑JS single‑page app served by Flask.
  While this removes a build dependency, it also means the UI is tightly coupled to the
  Flask server’s file‑watching behaviour (or lack thereof). Any front‑end change requires
  a manual copy‑paste.
- **Thread‑boundary isolation.** Attempting to keep mitmproxy objects completely out of the
  Flask thread introduced a complex scheduler (`runner.resume_flow` / `runner.drop_flow`)
  that is fragile when exceptions propagate.

---

## Portability takeaway

The code works on the author’s macOS machine with the specified software stack, but
the combination of macOS keychain behaviour, Chrome profile handling, and mitmproxy
version coupling makes it non‑portable. The project is therefore published as an
**engineering artifact** — a reproducible record of what was built, measured, and
learned, rather than a maintained product.

If you need a similar workflow cross‑platform, consider using `mitmproxy` directly
with its built‑in `web UI` and configuring your own script to drive resume/drop
actions, or use tools like `mitmweb` + `mitmproxy`'s `script` API.