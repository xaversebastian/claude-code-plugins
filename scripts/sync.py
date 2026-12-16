#!/usr/bin/env python3
"""sync.py: engine behind scripts/sync.sh. Generic on purpose: sources, rewrite rules and the list of private
markers come from a map module (see scripts/sync.sh), so this file carries none of them.

Map contract (module attributes):
  erzeuge()            -> ({relative path: (bytes, mode)}, [skipped sources])
  MARKER               -> [(name, compiled regex)] that must not occur anywhere in the repository
  OHNE_MARKER          -> [glob] of repository paths exempt from the marker scan (licence files)
  VOLLSTAENDIG         -> [relative dir] whose files are all generated (a file there without a source is stale)
  pruefungen(root, erzeugt) -> [error text] for drift checks that need more than a file comparison
Exit 0 when green or when nothing could be checked, 1 on any difference, marker, leak or failed drift check.
"""
import difflib
import fnmatch
import importlib.util
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))


def lade_karte():
    pfad = os.environ.get("PLUGINS_SYNC_MAP", "")
    if not pfad:
        r = subprocess.run(["git", "-C", ROOT, "config", "--get", "plugins.syncmap"], capture_output=True, text=True)
        pfad = r.stdout.strip() if r.returncode == 0 else ""
    pfad = os.path.expanduser(pfad)
    if not pfad or not os.path.isfile(pfad):
        return None
    spec = importlib.util.spec_from_file_location("sync_karte", pfad)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def markertreffer(karte, rel, text):
    return ["%s: marker %s: %s" % (rel, name, m.group(0)[:60]) for name, rx in karte.MARKER for m in [rx.search(text)] if m]


def dateien():
    r = subprocess.run(["git", "-C", ROOT, "ls-files", "-co", "--exclude-standard"], capture_output=True, text=True)
    if r.returncode == 0:
        return [p for p in r.stdout.split("\n") if p and os.path.isfile(os.path.join(ROOT, p))]
    return [os.path.relpath(os.path.join(d, f), ROOT) for d, ds, fs in os.walk(ROOT)
            if ".git" not in d.split(os.sep) for f in fs]


def lies(rel):
    try:
        with open(os.path.join(ROOT, rel), "rb") as f:
            return f.read()
    except OSError:
        return None


def main(args):
    holen = "--holen" in args
    karte = lade_karte()
    if karte is None:
        print("skipped: no source map (PLUGINS_SYNC_MAP or git config plugins.syncmap)")
        return 0
    try:
        erzeugt, uebersprungen = karte.erzeuge()
    except Exception as e:  # noqa: BLE001 - a broken map is a red result with the reason, not a traceback
        print("RED: source map failed: %s: %s" % (type(e).__name__, e))
        return 1
    for u in uebersprungen:
        print("skipped: source missing: " + u)
    fehler = []
    for rel, (daten, _mode) in sorted(erzeugt.items()):
        fehler += markertreffer(karte, rel, daten.decode("utf-8", "replace"))
    if holen:
        if fehler:
            print("\n".join(fehler) + "\nnothing written: private markers remain after the rewrite")
            return 1
        neu = 0
        for rel, (daten, mode) in sorted(erzeugt.items()):
            ziel = os.path.join(ROOT, rel)
            if lies(rel) != daten:
                neu += 1
            os.makedirs(os.path.dirname(ziel), exist_ok=True)
            with open(ziel, "wb") as f:
                f.write(daten)
            os.chmod(ziel, mode)
        if not uebersprungen:
            for d in karte.VOLLSTAENDIG:
                for p in dateien():
                    if p.startswith(d + "/") and p not in erzeugt:
                        os.remove(os.path.join(ROOT, p))
                        print("removed (source gone): " + p)
        print("refreshed: %d of %d files changed" % (neu, len(erzeugt)))
    else:
        for rel, (daten, mode) in sorted(erzeugt.items()):
            ist = lies(rel)
            if ist is None:
                fehler.append("%s is missing (scripts/sync.sh --holen)" % rel)
            elif ist != daten:
                diff = list(difflib.unified_diff(ist.decode("utf-8", "replace").splitlines(),
                                                 daten.decode("utf-8", "replace").splitlines(), "repo", "quelle", lineterm="", n=0))
                fehler.append("%s differs from its source (scripts/sync.sh --holen):\n    %s" % (rel, "\n    ".join(diff[2:8])))
            elif os.stat(os.path.join(ROOT, rel)).st_mode & 0o111 != mode & 0o111:
                fehler.append("%s: executable bit differs" % rel)
        if not uebersprungen:
            for d in karte.VOLLSTAENDIG:
                fehler += ["%s has no source any more (scripts/sync.sh --holen)" % p for p in dateien()
                           if p.startswith(d + "/") and p not in erzeugt]
    for rel in dateien():
        if any(fnmatch.fnmatch(rel, g) for g in karte.OHNE_MARKER):
            continue
        daten = lies(rel)
        if daten is not None and b"\0" not in daten:
            fehler += markertreffer(karte, rel, daten.decode("utf-8", "replace"))
    fehler += karte.pruefungen(ROOT, erzeugt)
    # hooks often run with a narrow PATH: also look where Homebrew puts it
    gitleaks = shutil.which("gitleaks") or next((p for p in ("/opt/homebrew/bin/gitleaks", "/usr/local/bin/gitleaks")
                                                 if os.access(p, os.X_OK)), "")
    if gitleaks:
        r = subprocess.run([gitleaks, "dir", "--no-banner", "--redact", ROOT], capture_output=True, text=True)
        if r.returncode != 0:
            fehler.append("gitleaks: " + (r.stdout + r.stderr).strip()[-400:])
    else:
        print("skipped: gitleaks is not installed")
    if fehler:
        print("\n".join(sorted(set(fehler))))
        print("RED. Fix: scripts/sync.sh --holen, review, commit" if not holen else "RED")
        return 1
    print("OK: %d generated files equal their sources, no markers%s" % (len(erzeugt), ", gitleaks clean" if gitleaks else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
