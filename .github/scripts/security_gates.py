#!/usr/bin/env python3
"""CI security gates. Standard library only; runs for every PR author.

Modes (all read the checked-out repo; none needs a secret or a token):

  lockfile-sync     Gate 1. Every lockfile must match its manifest. pnpm runs
                    "install --frozen-lockfile --lockfile-only --ignore-scripts"
                    with pnpm's own minimumReleaseAge set to 0 for that one
                    command (gate 2 owns the age rule, with the security-fix
                    exception pnpm lacks). npm runs "npm ci --dry-run
                    --ignore-scripts". uv runs "uv lock --check". A changed
                    package.json or pyproject.toml with no lockfile beside it
                    fails.
  release-age       Gate 2. Base vs head lockfiles. Routine versions under 14
                    days old fail; advisory-confirmed security fixes pass with
                    a warning; a proposed version hit by a CISA KEV CVE fails.
                    Any lookup failure fails.
  install-scripts   Gate 3. A package with an install/build script must be on
                    the allowlist (.github/security/install-script-allowlist.txt
                    plus pnpm's allowBuilds / onlyBuiltDependencies).
  allowed-packages  Gate 4. Every package in every lockfile must be listed in
                    .github/security/allowed-packages.txt.
  deny-list         Gate 5. No lockfile entry may match
                    .github/security/deny-list.txt.
  manifest          Helper, not a gate: print (or --write) allowed-packages.txt
                    from the current lockfiles, for a reviewed manifest change.

Environment: BASE_SHA and HEAD_SHA (release-age; install-scripts uses them to
limit registry lookups to new versions). Untrusted PR data is read as data and
never passed to a shell.
"""
import concurrent.futures as cf
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

MIN_AGE_DAYS = 14
KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
OSV_URL = "https://api.osv.dev/v1/query"
NPM = "https://registry.npmjs.org/"
UA = {"User-Agent": "ci-security-gates/1.0"}
SEC_DIR = ".github/security"
ALLOWED_FILE = SEC_DIR + "/allowed-packages.txt"
DENY_FILE = SEC_DIR + "/deny-list.txt"
SCRIPTS_FILE = SEC_DIR + "/install-script-allowlist.txt"
ZERO_SHA = "0" * 40
DEFAULT_PNPM = os.environ.get("GATES_DEFAULT_PNPM", "10.34.10")
UV_VERSION = os.environ.get("GATES_UV_VERSION", "")
SKIP_DIRS = re.compile(r"(^|/)(node_modules|\.venv|venv|vendor|dist|build|\.git|fixtures|__fixtures__|test-fixtures)/")
LOCK_NAMES = ("pnpm-lock.yaml", "package-lock.json", "npm-shrinkwrap.json", "uv.lock")
REQ_LOCK = re.compile(r"^requirements[^/]*\.(txt|lock)$")


# ------------------------------------------------------------------ helpers

def log(kind, msg):
    """GitHub annotation. kind: error | warning | notice | None."""
    msg = msg.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    print(f"::{kind}::{msg}" if kind else msg, flush=True)


_cache = {}


def http_json(url, data=None, retries=3):
    key = (url, json.dumps(data, sort_keys=True) if data is not None else None)
    if key in _cache:
        return _cache[key]
    body = json.dumps(data).encode() if data is not None else None
    hdrs = dict(UA)
    if body is not None:
        hdrs["Content-Type"] = "application/json"
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, data=body, headers=hdrs)
            with urllib.request.urlopen(req, timeout=60) as resp:
                out = json.loads(resp.read().decode() or "null")
            _cache[key] = out
            return out
        except urllib.error.HTTPError as exc:
            if exc.code in (404, 410):
                raise
            last = exc
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            last = exc
    raise last


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=False)


def file_at(sha, path):
    r = git("show", f"{sha}:{path}")
    return r.stdout if r.returncode == 0 else None


def tracked_files():
    r = git("ls-files", "-z")
    if r.returncode != 0:
        raise RuntimeError("git ls-files failed: " + r.stderr.strip())
    return [f for f in r.stdout.split("\0") if f and not SKIP_DIRS.search("/" + f)]


def dirname(path):
    return path.rsplit("/", 1)[0] if "/" in path else ""


def is_lockfile(path):
    base = path.rsplit("/", 1)[-1]
    return base in LOCK_NAMES or bool(REQ_LOCK.match(base))


def lockfiles(files=None):
    return sorted(f for f in (files or tracked_files()) if is_lockfile(f))


def norm_py(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


# ------------------------------------------------------------------ parsers
# Each parser returns {(ecosystem, name): set(versions)}; a non-registry entry
# (git, tarball URL, local file) gets a version of the form "source:<kind>".

_SEMVER = re.compile(r"^\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.\-+]+)?$")


def parse_package_lock(text):
    out = {}
    data = json.loads(text)
    pkgs = data.get("packages")
    if isinstance(pkgs, dict):
        for key, meta in pkgs.items():
            if not key or "node_modules/" not in key or not isinstance(meta, dict):
                continue
            if meta.get("link"):
                continue
            name = meta.get("name") or key.rsplit("node_modules/", 1)[1]
            resolved = meta.get("resolved") or ""
            ver = meta.get("version")
            if resolved and not resolved.startswith(("https://registry.npmjs.org/", "https://registry.yarnpkg.com/")):
                ver = "source:" + ("git" if resolved.startswith("git") else "url" if "://" in resolved else "file")
            if ver:
                out.setdefault(("npm", name), set()).add(ver)
        return out

    def walk(deps):
        for name, meta in (deps or {}).items():
            if isinstance(meta, dict) and meta.get("version"):
                out.setdefault(("npm", name), set()).add(meta["version"])
                walk(meta.get("dependencies"))

    walk(data.get("dependencies"))
    return out


def _pnpm_key(key):
    key = key.strip().strip("'\"").lstrip("/")
    key = key.split("(", 1)[0]
    at = key.find("@", 1)
    if at > 0:
        name, ver = key[:at], key[at + 1:]
    else:  # lockfile v5: name/version
        parts = key.rsplit("/", 1)
        if len(parts) != 2:
            return None, None
        name, ver = parts
    if not _SEMVER.match(ver):
        kind = "git" if ("git" in ver or "github" in ver) else "url" if "://" in ver else "file"
        ver = "source:" + kind
    return name, ver


def parse_pnpm_lock(text):
    out = {}
    section = None
    for line in text.splitlines():
        if line and not line.startswith(" "):
            section = line.rstrip().rstrip(":")
            continue
        if section != "packages":
            continue
        m = re.match(r"^  (['\"]?)(/?[^\s'\"].*?)\1:\s*$", line)
        if not m:
            continue
        name, ver = _pnpm_key(m.group(2))
        if name and not ver.startswith("source:file"):
            out.setdefault(("npm", name), set()).add(ver)
    return out


def parse_uv_lock(text):
    out = {}
    data = tomllib.loads(text)
    for pkg in data.get("package", []):
        src = pkg.get("source") or {}
        name, ver = pkg.get("name"), pkg.get("version")
        if not name or not isinstance(src, dict):
            continue
        if "registry" in src:
            if ver:
                out.setdefault(("PyPI", norm_py(name)), set()).add(ver)
        elif "git" in src or "url" in src:
            out.setdefault(("PyPI", norm_py(name)), set()).add("source:" + ("git" if "git" in src else "url"))
        elif "path" in src and str(src["path"]).endswith((".whl", ".tar.gz", ".zip")):
            out.setdefault(("PyPI", norm_py(name)), set()).add("source:file")
        # editable / virtual / directory entries are this repo's own code
    return out


_REQ = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._\-]*)(?:\[[^\]]*\])?\s*(===?|>=|~=|<=|!=|<|>)?\s*([^\s;#\\,]*)")


def parse_requirements(text):
    out = {}
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith(("#", "-", "--")) or "://" in s.split("#")[0] and " @ " not in s:
            continue
        m = _REQ.match(line)
        if not m:
            continue
        name = norm_py(m.group(1))
        ver = m.group(3) if m.group(2) in ("==", "===") and m.group(3) else "unpinned"
        if " @ " in s:
            ver = "source:url"
        out.setdefault(("PyPI", name), set()).add(ver)
    return out


def parse_package_json(text):
    out = {}
    data = json.loads(text)
    for section in ("dependencies", "devDependencies", "optionalDependencies"):
        for name, spec in (data.get(section) or {}).items():
            if not isinstance(spec, str):
                continue
            v = re.sub(r"^[\^~>=v\s]+", "", spec.strip())
            if _SEMVER.match(v):
                out.setdefault(("npm", name), set()).add(v)
    return out


def parse_pyproject(text):
    out = {}
    data = tomllib.loads(text)
    specs = list((data.get("project") or {}).get("dependencies") or [])
    for group in ((data.get("project") or {}).get("optional-dependencies") or {}).values():
        specs.extend(group)
    for group in (data.get("dependency-groups") or {}).values():
        specs.extend(s for s in group if isinstance(s, str))
    for spec in specs:
        m = re.match(r"^\s*([A-Za-z0-9][A-Za-z0-9._\-]*)(?:\[[^\]]*\])?\s*(?:==|>=|~=)\s*([0-9][^\s,;]*)", spec)
        if m:
            out.setdefault(("PyPI", norm_py(m.group(1))), set()).add(m.group(2))
    return out


def parser_for(path):
    base = path.rsplit("/", 1)[-1]
    if base in ("package-lock.json", "npm-shrinkwrap.json"):
        return parse_package_lock
    if base == "pnpm-lock.yaml":
        return parse_pnpm_lock
    if base == "uv.lock":
        return parse_uv_lock
    if REQ_LOCK.match(base):
        return parse_requirements
    if base == "package.json":
        return parse_package_json
    if base == "pyproject.toml":
        return parse_pyproject
    return None


def resolved_packages(read_fn=read, files=None):
    """{(eco, name): {"versions": set, "files": set}} over all lockfiles."""
    out = {}
    for path in lockfiles(files):
        text = read_fn(path)
        if text is None:
            continue
        try:
            parsed = parser_for(path)(text)
        except Exception as exc:
            raise RuntimeError(f"could not parse {path}: {exc}")
        for key, vers in parsed.items():
            e = out.setdefault(key, {"versions": set(), "files": set()})
            e["versions"] |= vers
            e["files"].add(path)
    return out


def changed_paths(base, head):
    r = git("diff", "--name-only", base, head)
    if r.returncode != 0:
        raise RuntimeError("git diff failed: " + r.stderr.strip())
    return [f for f in r.stdout.splitlines() if f]


def changed_versions(base, head):
    """{(eco, name): {"old", "new", "files"}} for versions added in head."""
    files = [f for f in changed_paths(base, head) if parser_for(f) and not SKIP_DIRS.search("/" + f)]
    dirs_with_lock = {dirname(f) for f in files if is_lockfile(f)}
    head_locks = {dirname(f) for f in lockfiles()}
    changes = {}
    for path in files:
        parse = parser_for(path)
        d = dirname(path)
        if parse in (parse_package_json, parse_pyproject) and (d in dirs_with_lock or d in head_locks):
            continue  # the lockfile is the better source
        old_t, new_t = file_at(base, path), file_at(head, path)
        try:
            old = parse(old_t) if old_t else {}
            new = parse(new_t) if new_t else {}
        except Exception as exc:
            raise RuntimeError(f"could not parse {path}: {exc}")
        for key, versions in new.items():
            added = versions - old.get(key, set())
            if added:
                e = changes.setdefault(key, {"old": set(), "new": set(), "files": set()})
                e["old"] |= old.get(key, set())
                e["new"] |= added
                e["files"].add(path)
    return changes


def resolve_base(base, head):
    """Usable base commit, or None (first push of a branch with no parent)."""
    if not base or base == ZERO_SHA:
        r = git("rev-parse", "--verify", "--quiet", f"{head}^")
        return r.stdout.strip() if r.returncode == 0 else None
    if git("cat-file", "-e", f"{base}^{{commit}}").returncode != 0:
        raise RuntimeError(f"base commit {base} is not available; fetch it before running")
    return base


# ------------------------------------------------------------------ gate 1

def _run(cmd, cwd, env=None):
    log(None, f"$ (cd {cwd or '.'} && {' '.join(cmd)})")
    p = subprocess.run(cmd, cwd=cwd or None, env=env, capture_output=True, text=True)
    tail = "\n".join((p.stdout + p.stderr).strip().splitlines()[-25:])
    if tail:
        print(tail)
    return p.returncode


def _pnpm_version(lock_dir):
    d = lock_dir
    while True:
        pj = os.path.join(d, "package.json") if d else "package.json"
        if os.path.exists(pj):
            try:
                pm = json.loads(read(pj)).get("packageManager") or ""
            except ValueError:
                pm = ""
            m = re.match(r"^pnpm@(\d+\.\d+\.\d+)", pm)
            if m:
                return m.group(1), pj
        if not d:
            return DEFAULT_PNPM, None
        d = dirname(d)


def _provision_pnpm(version, tmp):
    prefix = os.path.join(tmp, "pnpm-" + version)
    entry = os.path.join(prefix, "node_modules", "pnpm", "bin", "pnpm.cjs")
    if not os.path.exists(entry):
        os.makedirs(prefix, exist_ok=True)
        rc = _run(["npm", "install", "--prefix", prefix, "--ignore-scripts", "--no-audit", "--no-fund",
                   "--no-save", f"pnpm@{version}"], "")
        if rc != 0 or not os.path.exists(entry):
            raise RuntimeError(f"could not install pnpm {version}")
    return ["node", entry]


def lockfile_sync(base=None, head=None):
    files = tracked_files()
    locks = lockfiles(files)
    failures = 0
    tmp = tempfile.mkdtemp(prefix="gates-")
    env = dict(os.environ)
    # pnpm 11 re-checks locked versions against minimumReleaseAge even with
    # --frozen-lockfile. Gate 2 owns the age rule (it lets confirmed security
    # fixes through, pnpm can't), so the age policy is off for this check only.
    env["pnpm_config_minimum_release_age"] = "0"
    env["npm_config_minimum_release_age"] = "0"
    env["CI"] = "true"
    env.setdefault("UV_PYTHON_DOWNLOADS", "automatic")  # uv lock may need the project's Python
    lock_dirs = {}
    for lf in locks:
        lock_dirs.setdefault(dirname(lf), set()).add(lf.rsplit("/", 1)[-1])
    pnpm_roots = sorted(d for d, names in lock_dirs.items() if "pnpm-lock.yaml" in names)
    for d in pnpm_roots:
        version, src = _pnpm_version(d)
        log(None, f"pnpm {version} for {d or '.'} (from {src or 'default'})")
        try:
            pnpm = _provision_pnpm(version, tmp)
        except RuntimeError as exc:
            log("error", str(exc)); failures += 1; continue
        # engine-strict is off for this step only: it checks the runner's Node
        # version, not whether the lockfile matches the manifests.
        rc = _run(pnpm + ["install", "--frozen-lockfile", "--lockfile-only", "--ignore-scripts",
                          "--config.minimum-release-age=0", "--config.engine-strict=false"], d, env)
        if rc != 0:
            log("error", f"{d or '.'}/pnpm-lock.yaml is out of sync with its package.json files (or pnpm refused it). Run pnpm install and commit the lockfile.")
            failures += 1
    for d, names in sorted(lock_dirs.items()):
        for n in ("package-lock.json", "npm-shrinkwrap.json"):
            if n in names:
                rc = _run(["npm", "ci", "--dry-run", "--ignore-scripts", "--no-audit", "--no-fund", "--engine-strict=false"], d, env)
                if rc != 0:
                    log("error", f"{d or '.'}/{n} is out of sync with package.json. Run npm install and commit the lockfile.")
                    failures += 1
                break
    uv_dirs = sorted(d for d, names in lock_dirs.items() if "uv.lock" in names)
    if uv_dirs:
        uv = shutil.which("uv")
        if not uv:
            log("error", "uv.lock present but uv is not installed on the runner"); failures += 1
        for d in uv_dirs if uv else []:
            rc = _run([uv, "lock", "--check"], d, env)
            if rc != 0:
                log("error", f"{d or '.'}/uv.lock is out of sync with pyproject.toml. Run uv lock and commit the lockfile.")
                failures += 1
    # A manifest change with no lockfile next to it (or above it, for workspaces).
    covered = set(lock_dirs)
    if base and head:
        b = resolve_base(base, head)
        changed = changed_paths(b, head) if b else []
        for f in changed:
            leaf = f.rsplit("/", 1)[-1]
            if leaf not in ("package.json", "pyproject.toml") or SKIP_DIRS.search("/" + f):
                continue
            d = dirname(f)
            anc, ok = d, False
            while True:
                if anc in covered:
                    ok = True; break
                if not anc:
                    break
                anc = dirname(anc)
            if not ok:
                old_t, new_t = file_at(b, f), file_at(head, f)
                try:
                    p = parser_for(f)
                    deps_changed = (p(old_t) if old_t else {}) != (p(new_t) if new_t else {}) or _raw_deps(old_t, leaf) != _raw_deps(new_t, leaf)
                except Exception:
                    deps_changed = True
                if deps_changed:
                    log("error", f"{f} changes dependencies but has no lockfile. Commit a lockfile for {d or 'the repo root'}.")
                    failures += 1
    else:
        for d in sorted({dirname(f) for f in files if f.endswith(("/package.json", "/pyproject.toml")) or f in ("package.json", "pyproject.toml")}):
            if not any(d == c or d.startswith(c + "/") or c == "" for c in covered):
                log("notice", f"{d or '.'} has a manifest but no lockfile; dependency changes there will fail this gate.")
    shutil.rmtree(tmp, ignore_errors=True)
    if not locks:
        log("notice", "No lockfiles in this repo.")
    return 1 if failures else 0


def _raw_deps(text, leaf):
    if not text:
        return None
    if leaf == "package.json":
        d = json.loads(text)
        return {k: d.get(k) for k in ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies", "overrides", "pnpm")}
    d = tomllib.loads(text)
    p = d.get("project") or {}
    return [p.get("dependencies"), p.get("optional-dependencies"), d.get("dependency-groups"), (d.get("tool") or {}).get("uv")]


# ------------------------------------------------------------------ gate 2

def publish_time(eco, name, version):
    if eco == "npm":
        doc = http_json(NPM + urllib.parse.quote(name, safe="@").replace("/", "%2f"))
        t = (doc.get("time") or {}).get(version)
        return datetime.fromisoformat(t.replace("Z", "+00:00")) if t else None
    doc = http_json(f"https://pypi.org/pypi/{urllib.parse.quote(name)}/{urllib.parse.quote(version)}/json")
    times = [u.get("upload_time_iso_8601") for u in doc.get("urls") or [] if u.get("upload_time_iso_8601")]
    return min(datetime.fromisoformat(t.replace("Z", "+00:00")) for t in times) if times else None


def osv_vulns(eco, name, version):
    q = {"package": {"name": name, "ecosystem": eco}, "version": version}
    res = http_json(OSV_URL, data=q)
    vulns = list((res or {}).get("vulns") or [])
    token = (res or {}).get("next_page_token")
    while token:
        res = http_json(OSV_URL, data=dict(q, page_token=token))
        vulns += (res or {}).get("vulns") or []
        token = (res or {}).get("next_page_token")
    return {v["id"]: v for v in vulns}


def cves(vuln):
    ids = [vuln.get("id", "")] + list(vuln.get("aliases") or [])
    return {i for i in ids if i.startswith("CVE-")}


def load_kev():
    data = http_json(KEV_URL)
    ids = {v["cveID"] for v in data.get("vulnerabilities", []) if v.get("cveID")}
    if not ids:
        raise RuntimeError("CISA KEV catalog came back empty")
    return ids


def analyse(base, head, now=None, kev=None, changes=None):
    now = now or datetime.now(timezone.utc)
    changes = changed_versions(base, head) if changes is None else changes
    work = []
    for (eco, name), ch in sorted(changes.items()):
        for ver in sorted(ch["new"]):
            work.append((eco, name, ch, ver))
    if not work:
        return []
    kev = load_kev() if kev is None else kev

    def one(item):
        eco, name, ch, ver = item
        if ver.startswith("source:") or ver == "unpinned":
            return {"ecosystem": eco, "name": name, "new": ver, "old": sorted(ch["old"]), "files": sorted(ch["files"]),
                    "age_days": None, "fixed": [], "kev": [], "nonregistry": True}
        old_vulns = {}
        for v in ch["old"]:
            if not v.startswith("source:") and v != "unpinned":
                old_vulns.update(osv_vulns(eco, name, v))
        new_vulns = osv_vulns(eco, name, ver)
        fixed = {k: v for k, v in old_vulns.items() if k not in new_vulns}
        kev_hits = sorted(c for v in new_vulns.values() for c in cves(v) if c in kev)
        published = publish_time(eco, name, ver)
        age = (now - published).total_seconds() / 86400 if published else None
        return {"ecosystem": eco, "name": name, "old": sorted(ch["old"]), "new": ver, "files": sorted(ch["files"]),
                "age_days": round(age, 1) if age is not None else None,
                "fixed": sorted(fixed), "kev": kev_hits, "nonregistry": False}

    with cf.ThreadPoolExecutor(max_workers=8) as pool:
        return list(pool.map(one, work))


def age_gate(results):
    if not results:
        log("notice", "No npm or PyPI package versions changed; nothing to age-check.")
        return 0
    failures = 0
    for r in results:
        label = f"{r['name']} {r['new']} ({r['ecosystem']})"
        if r["nonregistry"]:
            log("error", f"{label} in {', '.join(r['files'])} is not a pinned registry version, so its age cannot be checked.")
            failures += 1
            continue
        if r["kev"]:
            log("error", f"{label} is affected by a CISA Known Exploited Vulnerability: {', '.join(r['kev'])}. Hard block, no bypass.")
            failures += 1
            continue
        if r["age_days"] is None:
            if r["fixed"]:
                log("warning", f"{label}: publish time unknown; allowed because it fixes {', '.join(r['fixed'])}.")
            else:
                log("error", f"{label}: publish time unknown, so the {MIN_AGE_DAYS}-day rule cannot be checked.")
                failures += 1
        elif r["age_days"] < MIN_AGE_DAYS:
            if r["fixed"]:
                log("warning", f"{label} is {r['age_days']} days old (under {MIN_AGE_DAYS}); allowed because it fixes {', '.join(r['fixed'])}.")
            else:
                log("error", f"{label} is {r['age_days']} days old. Routine version changes must wait {MIN_AGE_DAYS} days after release.")
                failures += 1
        else:
            log(None, f"{label}: {r['age_days']} days old, OK.")
    return 1 if failures else 0


def release_age(base, head):
    b = resolve_base(base, head)
    if b is None:
        log("notice", "No parent commit to compare against; nothing to age-check.")
        return 0
    return age_gate(analyse(b, head))


# ------------------------------------------------------------------ gate 3

def _yaml_top(text):
    """Tiny reader for top-level keys of pnpm-workspace.yaml: scalars, simple
    maps (key: value) and simple lists (- item). Enough for build settings."""
    out, key, items = {}, None, None
    for raw in text.splitlines():
        line = raw.split(" #", 1)[0].rstrip() if not raw.lstrip().startswith("#") else ""
        if not line.strip():
            continue
        if not line.startswith((" ", "\t", "-")):
            if key is not None:
                out[key] = items
            k, _, v = line.partition(":")
            key, v = k.strip().strip("'\""), v.strip()
            if v in ("", "|", ">"):
                items = None
            else:
                out[key] = _scalar(v); key = None
            continue
        if key is None:
            continue
        s = line.strip()
        if s.startswith("- "):
            items = items if isinstance(items, list) else []
            items.append(_scalar(s[2:].strip()))
        elif ":" in s:
            items = items if isinstance(items, dict) else {}
            k, _, v = s.rpartition(":") if s.startswith(("'", '"')) and s.count(":") > 1 else s.partition(":")
            items[k.strip().strip("'\"")] = _scalar(v.strip())
    if key is not None:
        out[key] = items
    return out


def _scalar(v):
    v = v.strip()
    if v.startswith("[") and v.endswith("]"):
        return [_scalar(x) for x in v[1:-1].split(",") if x.strip()]
    v = v.strip("'\"")
    return {"true": True, "false": False}.get(v, v)


def _strip_ver(spec):
    """'esbuild@0.25.0' or '@scope/x@1 || 2' -> package name."""
    spec = str(spec).strip()
    at = spec.find("@", 1)
    return spec[:at] if at > 0 else spec


def pnpm_build_policy(lock_dir):
    """(allowed, blocked, problems) from pnpm-workspace.yaml and package.json."""
    allowed, blocked, problems = set(), set(), []
    ver, _ = _pnpm_version(lock_dir)
    major = int(ver.split(".")[0])
    ws = os.path.join(lock_dir, "pnpm-workspace.yaml") if lock_dir else "pnpm-workspace.yaml"
    cfg = _yaml_top(read(ws)) if os.path.exists(ws) else {}
    pj = os.path.join(lock_dir, "package.json") if lock_dir else "package.json"
    pcfg = {}
    if os.path.exists(pj) and major < 11:
        try:
            pcfg = json.loads(read(pj)).get("pnpm") or {}
        except ValueError:
            pcfg = {}
    for src in (cfg, pcfg):
        ab = src.get("allowBuilds")
        if isinstance(ab, dict):
            for k, v in ab.items():
                (allowed if v is True else blocked).add(_strip_ver(k))
        for k in src.get("onlyBuiltDependencies") or []:
            if major >= 11:
                problems.append(f"onlyBuiltDependencies is ignored by pnpm {major}; move {k} to allowBuilds")
            else:
                allowed.add(_strip_ver(k))
        for k in (src.get("ignoredBuiltDependencies") or []) + (src.get("neverBuiltDependencies") or []):
            blocked.add(_strip_ver(k))
        if src.get("dangerouslyAllowAllBuilds") in (True, "true"):
            problems.append("dangerouslyAllowAllBuilds is set; every dependency may run scripts")
    if major < 10 and not allowed and not cfg.get("onlyBuiltDependencies") and not pcfg.get("onlyBuiltDependencies"):
        problems.append(f"pnpm {major} runs every dependency's install script unless onlyBuiltDependencies is set; "
                        "the gate therefore requires every scripted package to be on the repo allowlist")
    return allowed, blocked, problems, major


def read_list(path):
    """Lines of 'ecosystem:name [status]'; '#' starts a comment."""
    out = {}
    if not os.path.exists(path):
        return None
    for raw in read(path).splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        eco, _, name = parts[0].partition(":")
        eco = {"pypi": "PyPI", "npm": "npm"}.get(eco.lower(), eco)
        name = norm_py(name) if eco == "PyPI" else name
        out[(eco, name)] = parts[1].lower() if len(parts) > 1 else "allow"
    return out


def npm_has_script(name, version):
    doc = http_json(NPM + name.replace("/", "%2f") + "/" + urllib.parse.quote(version))
    s = doc.get("scripts") or {}
    hooks = [h for h in ("preinstall", "install", "postinstall") if s.get(h)]
    if doc.get("gypfile") and "install" not in hooks:
        hooks.append("install (node-gyp)")
    return hooks


def uv_build_required(text):
    """Names in uv.lock that will be built from source (sdist only, git, url)."""
    out = {}
    for pkg in tomllib.loads(text).get("package", []):
        src = pkg.get("source") or {}
        name = norm_py(pkg.get("name", ""))
        if "git" in src or "url" in src:
            out[name] = "git/url source is built locally"
        elif "registry" in src and pkg.get("sdist") and not pkg.get("wheels"):
            out[name] = "sdist only, no wheel: its build backend runs at install"
    return out


def install_script_findings(base=None, head=None, full=False):
    """[(key, version, reason, lockfile, kind)] where kind is npm-lock | pnpm | uv."""
    files = tracked_files()
    locks = lockfiles(files)
    findings, problems = [], []
    pnpm_policy = {}
    new_versions = None
    if base and head and not full:
        b = resolve_base(base, head)
        if b:
            cp = changed_paths(b, head)
            if any(p.endswith(("pnpm-workspace.yaml", "package.json", SCRIPTS_FILE)) for p in cp):
                full = True  # policy changed: re-check everything
            else:
                new_versions = {(k, v) for k, ch in changed_versions(b, head).items() for v in ch["new"]}
    lookups = []
    for lf in locks:
        leaf = lf.rsplit("/", 1)[-1]
        text = read(lf)
        if leaf in ("package-lock.json", "npm-shrinkwrap.json"):
            data = json.loads(text)
            for key, meta in (data.get("packages") or {}).items():
                if "node_modules/" in key and isinstance(meta, dict) and meta.get("hasInstallScript"):
                    name = meta.get("name") or key.rsplit("node_modules/", 1)[1]
                    findings.append((("npm", name), meta.get("version"), "hasInstallScript in lockfile", lf, "npm-lock"))
            for (eco, name), vers in parse_package_lock(text).items():
                for v in vers:
                    if not v.startswith("source:") and (new_versions is not None and ((eco, name), v) in new_versions):
                        lookups.append((("npm", name), v, lf, "npm-lock"))
                    elif v.startswith("source:"):
                        findings.append((("npm", name), v, "non-registry package (git/url/file) may run prepare/install scripts", lf, "npm-lock"))
        elif leaf == "pnpm-lock.yaml":
            d = dirname(lf)
            pnpm_policy[d] = pnpm_build_policy(d)
            problems += [f"{lf}: {p}" for p in pnpm_policy[d][2]]
            for (eco, name), vers in parse_pnpm_lock(text).items():
                for v in vers:
                    if v.startswith("source:"):
                        findings.append((("npm", name), v, "non-registry package (git/url) may run prepare/install scripts", lf, "pnpm"))
                    elif new_versions is None or ((eco, name), v) in new_versions:
                        lookups.append((("npm", name), v, lf, "pnpm"))
        elif leaf == "uv.lock":
            for name, why in uv_build_required(text).items():
                findings.append((("PyPI", name), None, why, lf, "uv"))

    def look(item):
        key, v, lf, kind = item
        hooks = npm_has_script(key[1], v)
        return (key, v, "install script: " + ", ".join(hooks), lf, kind) if hooks else None

    with cf.ThreadPoolExecutor(max_workers=16) as pool:
        for res in pool.map(look, sorted(set(lookups))):
            if res:
                findings.append(res)
    return findings, problems, pnpm_policy


def install_scripts(base=None, head=None, full=False):
    repo_list = read_list(SCRIPTS_FILE)
    if repo_list is None:
        log("error", f"{SCRIPTS_FILE} is missing.")
        return 1
    findings, problems, pnpm_policy = install_script_findings(base, head, full)
    failures = 0
    for p in problems:
        if "dangerouslyAllowAllBuilds" in p or "ignored by pnpm" in p:
            log("error", p); failures += 1
        else:
            log("notice", p)
    seen = set()
    for key, ver, why, lf, kind in sorted(findings, key=lambda x: (x[0], str(x[1]), x[3])):
        if (key, lf) in seen:
            continue
        seen.add((key, lf))
        label = f"{tag(*key)}{'@' + ver if ver else ''} ({lf})"
        status = repo_list.get(key)
        if kind == "pnpm":
            allowed, blocked, _, major = pnpm_policy[dirname(lf)]
            if key[1] in allowed or status == "allow":
                if key[1] not in allowed and major >= 10:
                    log("notice", f"{label}: allowed by the repo list but not by pnpm's allowBuilds, so pnpm will still skip its script.")
                continue
            if key[1] in blocked or status == "blocked":
                continue  # reviewed: pnpm will not run it
        elif status in ("allow", "blocked"):
            if status == "blocked" and kind == "npm-lock":
                log("notice", f"{label}: listed as blocked; npm only skips it when installs use --ignore-scripts.")
            continue
        log("error", f"{label}: {why}, and it is not on the install-script allowlist ({SCRIPTS_FILE} or pnpm allowBuilds).")
        failures += 1
    if not failures:
        log(None, f"Install-script gate: {len(seen)} scripted or build-from-source package(s) checked, all reviewed.")
    return 1 if failures else 0


# ------------------------------------------------------------------ gate 4

def tag(eco, name):
    """Spelling used in the .github/security files: npm:<name>, pypi:<name>."""
    return f"{'pypi' if eco == 'PyPI' else eco}:{name}"


def manifest_lines(pkgs):
    return sorted({tag(eco, name) for (eco, name) in pkgs})


GATE_PATHS = (SEC_DIR + "/", ".github/workflows/security-gates.yml", ".github/scripts/security_gates.py",
              "pnpm-workspace.yaml", ".npmrc", "uv.toml")


def flag_policy_changes(base, head):
    """Warn (not fail) when a PR edits the gates' own config, so a reviewer looks."""
    b = resolve_base(base, head) if base and head else None
    if not b:
        return
    for f in changed_paths(b, head):
        if f.startswith(GATE_PATHS[0]) or f in GATE_PATHS[1:3] or f.rsplit("/", 1)[-1] in GATE_PATHS[3:]:
            log("warning", f"{f} changed: this edits security-gate policy or package-manager settings and needs human review before merge.")


def allowed_packages(base=None, head=None):
    flag_policy_changes(base, head)
    allow = read_list(ALLOWED_FILE)
    if allow is None:
        log("error", f"{ALLOWED_FILE} is missing.")
        return 1
    pkgs = resolved_packages()
    failures = 0
    for (eco, name), meta in sorted(pkgs.items()):
        if (eco, name) not in allow:
            log("error", f"{tag(eco, name)} ({', '.join(sorted(meta['versions']))}) in {', '.join(sorted(meta['files']))} is not in {ALLOWED_FILE}. New packages need a reviewed manifest change.")
            failures += 1
    unused = sorted(k for k in allow if k not in pkgs)
    if unused:
        log("notice", f"{len(unused)} allowlisted package(s) are no longer in any lockfile; they can be removed in a later cleanup.")
    if not failures:
        log(None, f"Allowed-packages gate: all {len(pkgs)} resolved packages are listed.")
    return 1 if failures else 0


MANIFEST_HEADER = """# Committed allowlist of packages that may appear in this repo's lockfiles.
# One "ecosystem:name" per line (npm:<name>, pypi:<normalized-name>).
# The security-gate-allowed-packages CI check fails on any lockfile package
# not listed here. Adding a line is a security change: review it like code.
# Regenerate candidates with: python3 .github/scripts/security_gates.py manifest
"""


def manifest(write=False):
    lines = manifest_lines(resolved_packages())
    text = MANIFEST_HEADER + "\n".join(lines) + "\n"
    if write:
        os.makedirs(SEC_DIR, exist_ok=True)
        with open(ALLOWED_FILE, "w", encoding="utf-8") as fh:
            fh.write(text)
        log(None, f"wrote {ALLOWED_FILE} ({len(lines)} packages)")
    else:
        sys.stdout.write(text)
    return 0


# ------------------------------------------------------------------ gate 5

def _vkey(v):
    """Comparable key for npm semver and common PEP 440 versions."""
    v = v.strip().lstrip("vV=")
    m = re.match(r"^(\d+(?:\.\d+)*)(.*)$", v)
    if not m:
        return ((), (1, v))
    rel = tuple(int(x) for x in m.group(1).split("."))
    rel = rel + (0,) * (6 - len(rel))
    rest = m.group(2).lstrip("-+.")
    if not rest or rest.startswith("post"):
        return (rel, (2, rest))
    return (rel, (0, rest))  # pre-release / dev sorts before the release


def version_matches(version, spec):
    spec = spec.strip()
    if spec in ("*", "any", ""):
        return True
    if version.startswith("source:") or version == "unpinned":
        return False
    vk = _vkey(version)
    for alt in spec.split("||"):
        ok = True
        for comp in alt.split():
            m = re.match(r"^(>=|<=|==|=|>|<|!=)?(.+)$", comp)
            op, target = m.group(1) or "=", m.group(2)
            tk = _vkey(target)
            ok = ok and {"=": vk == tk, "==": vk == tk, ">=": vk >= tk, "<=": vk <= tk,
                         ">": vk > tk, "<": vk < tk, "!=": vk != tk}[op]
        if ok:
            return True
    return False


def read_deny():
    if not os.path.exists(DENY_FILE):
        return None
    entries = []
    for n, raw in enumerate(read(DENY_FILE).splitlines(), 1):
        line, _, note = raw.partition("#")
        line = line.strip()
        if not line:
            continue
        target, _, spec = line.partition(" ")
        eco, _, name = target.partition(":")
        eco = {"pypi": "PyPI", "npm": "npm"}.get(eco.lower())
        if not eco or not name:
            raise RuntimeError(f"{DENY_FILE}:{n}: expected 'npm:<name> <range>' or 'pypi:<name> <range>'")
        name = norm_py(name) if eco == "PyPI" else name
        entries.append((eco, name, spec.strip() or "*", note.strip(), n))
    return entries


def deny_list():
    try:
        entries = read_deny()
    except RuntimeError as exc:
        log("error", str(exc)); return 1
    if entries is None:
        log("error", f"{DENY_FILE} is missing.")
        return 1
    pkgs = resolved_packages()
    failures = 0
    for eco, name, spec, note, n in entries:
        hits = [(k, meta) for k, meta in pkgs.items() if k[0] == eco and fnmatch.fnmatchcase(k[1], name)]
        for (e, nm), meta in hits:
            for v in sorted(meta["versions"]):
                if version_matches(v, spec):
                    log("error", f"{tag(e, nm)} {v} in {', '.join(sorted(meta['files']))} matches deny-list line {n} ({spec}). {note}")
                    failures += 1
    if not failures:
        log(None, f"Deny-list gate: {len(entries)} entr{'y' if len(entries) == 1 else 'ies'} checked against {len(pkgs)} packages, no match.")
    return 1 if failures else 0


# ------------------------------------------------------------------ main

def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    base, head = os.environ.get("BASE_SHA") or None, os.environ.get("HEAD_SHA") or None
    if head is None and mode in ("release-age",):
        head = git("rev-parse", "HEAD").stdout.strip()
    try:
        if mode == "lockfile-sync":
            return lockfile_sync(base, head)
        if mode == "release-age":
            return release_age(base, head)
        if mode == "install-scripts":
            return install_scripts(base, head, full="--full" in sys.argv)
        if mode == "allowed-packages":
            return allowed_packages(base, head)
        if mode == "deny-list":
            return deny_list()
        if mode == "manifest":
            return manifest(write="--write" in sys.argv)
    except Exception as exc:  # lookup or parse failure: fail closed
        log("error", f"Security gate '{mode}' could not finish: {type(exc).__name__}: {exc}")
        return 1
    print("usage: security_gates.py lockfile-sync|release-age|install-scripts [--full]|allowed-packages|deny-list|manifest [--write]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
