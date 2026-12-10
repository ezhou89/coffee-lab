# Security gates

These files drive the `security-gates.yml` workflow. It runs on every pull
request to the default branch and every push to it, whoever the author is
(Cursor Agent, Dependabot, Eugene, anyone). It needs no secrets.

| Check name | What fails it |
|---|---|
| `security-gate-lockfile-sync` | A lockfile that does not match its manifest (pnpm `--frozen-lockfile`, `npm ci --dry-run`, `uv lock --check`), or a dependency change in a manifest with no lockfile. |
| `security-gate-release-age` | A routine package version under 14 days old. A confirmed security fix passes with a warning. A proposed version hit by a CISA KEV CVE always fails. Lookup failures fail. |
| `security-gate-install-scripts` | A package with an install or build script that is not on `install-script-allowlist.txt` or pnpm `allowBuilds`. |
| `security-gate-allowed-packages` | A lockfile package not listed in `allowed-packages.txt`. |
| `security-gate-deny-list` | A lockfile entry matching `deny-list.txt`. |

Files here:
- `allowed-packages.txt`: one `npm:<name>` or `pypi:<name>` per line. Seeded from the default branch's lockfiles on Dec 10, 2026. Adding a package means adding its line in the same PR, and that line gets reviewed.
- `install-script-allowlist.txt`: packages whose install/build scripts were reviewed. `allow` means it may run; `blocked` means it has a script that must not run (pnpm skips it).
- `deny-list.txt`: banned names and versions, each with its advisory link.

Regenerate allowlist candidates locally with
`python3 .github/scripts/security_gates.py manifest` and review the diff.
Any change to these files is a security change.
