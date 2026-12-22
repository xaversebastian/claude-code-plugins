#!/usr/bin/env python3
# Generated from the maintainer's source by scripts/sync.sh; do not edit here, change the source and run --holen.
"""Tests fuer worktrees_aufraeumen.py. Aufruf: /usr/bin/python3 -m unittest scripts/kontext/worktrees_aufraeumen_test.py
Wegwerf-Wurzel mit einem Repo und lokalem origin (bare); Worktrees unter .claude/worktrees."""
import contextlib
import io
import os
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock

KX = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, KX)
import worktrees_aufraeumen as wa  # noqa: E402


def g(cwd, *a):
    subprocess.run(["git", "-C", cwd, "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True,
                   capture_output=True)


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.d = os.path.realpath(self.d)
        bare = os.path.join(self.d, "o.git")
        self.repo = os.path.join(self.d, "wurzel", "r")
        os.makedirs(self.repo)
        subprocess.run(["git", "init", "-q", "--bare", bare], check=True)
        subprocess.run(["git", "init", "-q", "-b", "main", self.repo], check=True)
        g(self.repo, "commit", "-q", "--allow-empty", "-m", "a")
        g(self.repo, "remote", "add", "origin", bare)
        g(self.repo, "push", "-q", "origin", "main")
        self.wurzel = os.path.join(self.d, "wurzel")
        # Reflog und Commits von vor 10 Stunden: frisch bewegte Zweige raeumt der Lauf nie
        os.environ["GIT_COMMITTER_DATE"] = "%d +0000" % (time.time() - 10 * 3600)

    def tearDown(self):
        os.environ.pop("GIT_COMMITTER_DATE", None)

    def wt(self, name):
        p = os.path.join(self.repo, ".claude", "worktrees", name)
        g(self.repo, "worktree", "add", "-q", "-b", "claude/" + name, p, "main")
        self.altern(p, name)
        return p

    def altern(self, p, name):
        old = time.time() - 10 * 3600
        for k in (p, os.path.join(self.repo, ".git", "worktrees", name, "HEAD"),
                  os.path.join(self.repo, ".git", "worktrees", name, "index")):
            if os.path.exists(k):
                os.utime(k, (old, old))

    def run_(self, trocken=False, alter=4.0, koepfe=(), prs=(), geschlossen=None):
        self.sicherung = os.path.join(self.d, "sicherung")
        zu = geschlossen if geschlossen is not None else []
        return wa.lauf(self.wurzel, trocken, alter, koepfe=lambda repo: set(koepfe), sicherung=self.sicherung,
                       prs=lambda repo: list(prs), schliessen=lambda repo, n, k: zu.append((n, k)) is None)

    def pr(self, n, inhalt, auf_main=False, alt=True):
        """PR n auf origin (refs/pull/n/head) mit Datei f=inhalt; auf_main: derselbe Inhalt landet per eigenem Commit auf main."""
        p = os.path.join(self.d, "pr%d" % n)
        g(self.repo, "worktree", "add", "-q", "--detach", p, "main")
        open(os.path.join(p, "f%d" % n), "w").write(inhalt)
        g(p, "add", "-A")
        g(p, "commit", "-q", "-m", "pr %d" % n)
        g(p, "push", "-q", "origin", "HEAD:refs/pull/%d/head" % n)
        sha = subprocess.run(["git", "-C", p, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        if auf_main:
            g(p, "checkout", "-q", "--detach", "origin/main")
            g(p, "fetch", "-q", "origin")
            g(p, "checkout", "-q", "--detach", "origin/main")
            open(os.path.join(p, "f%d" % n), "w").write(inhalt)
            g(p, "add", "-A")
            g(p, "commit", "-q", "-m", "nachgebaut %d" % n)
            g(p, "push", "-q", "origin", "HEAD:main")
        g(self.repo, "worktree", "remove", "--force", p)
        zeit = time.time() - (10 * 3600 if alt else 60)
        return {"number": n, "headRefOid": sha, "updatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(zeit))}

    def sha(self, ref):
        return subprocess.run(["git", "-C", self.repo, "rev-parse", ref], capture_output=True, text=True).stdout.strip()

    def gesichert(self, endung):
        return [os.path.join(r, f) for r, _, fs in os.walk(self.sicherung) for f in fs if f.endswith(endung)]

    def test_gemergt_sauber_wird_entfernt(self):
        p = self.wt("a")
        e = self.run_()
        self.assertEqual(e["entfernt"], [p])
        self.assertFalse(os.path.exists(p))
        rc = subprocess.run(["git", "-C", self.repo, "rev-parse", "--verify", "claude/a"], capture_output=True)
        self.assertNotEqual(rc.returncode, 0)

    def test_trocken_loescht_nichts(self):
        p = self.wt("a")
        e = self.run_(trocken=True)
        self.assertEqual(e["entfernt"], [p])
        self.assertTrue(os.path.exists(p))

    def test_offene_aenderung_bleibt(self):
        p = self.wt("a")
        open(os.path.join(p, "x"), "w").write("1")
        self.altern(p, "a")
        self.assertIn(p, self.run_()["bleibt"])
        self.assertTrue(os.path.exists(p))

    def test_ungepushter_commit_bleibt(self):
        p = self.wt("a")
        g(p, "commit", "-q", "--allow-empty", "-m", "neu")
        self.altern(p, "a")
        self.assertEqual(self.run_()["bleibt"][p], "HEAD nicht auf origin")

    def test_gepushter_zweig_wird_entfernt(self):
        p = self.wt("a")
        g(p, "commit", "-q", "--allow-empty", "-m", "neu")
        g(p, "push", "-q", "origin", "claude/a")
        self.altern(p, "a")
        self.assertEqual(self.run_()["entfernt"], [p])

    def test_zu_jung_bleibt(self):
        p = self.wt("a")
        os.utime(os.path.join(self.repo, ".git", "worktrees", "a", "HEAD"))
        os.utime(p)
        self.assertEqual(self.run_()["bleibt"][p], "zu jung")

    def test_prozess_im_worktree_belegt(self):
        p = self.wt("a")
        self.altern(p, "a")
        pr = subprocess.Popen(["sleep", "30"], cwd=p)
        try:
            time.sleep(0.5)
            self.assertEqual(self.run_()["bleibt"][p], "von einem Prozess belegt")
        finally:
            pr.kill()

    def mit_ignoriert(self, name):
        """Worktree mit versioniertem .gitignore (node_modules, .next), ignoriertem node_modules und offener Aenderung."""
        p = self.wt(name)
        open(os.path.join(p, ".gitignore"), "w").write("node_modules\n.next\n")
        os.makedirs(os.path.join(p, "node_modules", "x"))
        open(os.path.join(p, "node_modules", "x", "f"), "w").write("1")
        os.makedirs(os.path.join(p, "web", "node_modules"))
        open(os.path.join(p, "web", "node_modules", "f"), "w").write("1")
        os.makedirs(os.path.join(p, ".next"))
        open(os.path.join(p, ".next", "f"), "w").write("1")
        g(p, "add", ".gitignore")
        g(p, "commit", "-q", "-m", "ignore")
        g(p, "push", "-q", "origin", "claude/" + name)
        open(os.path.join(p, "geaendert.txt"), "w").write("offen")
        self.altern(p, name)
        return p

    def test_offene_aenderung_verliert_nur_ignorierte_ordner(self):
        p = self.mit_ignoriert("a")
        e = self.run_()
        self.assertEqual(e["bleibt"][p], "offene Aenderungen oder git status fehlgeschlagen")
        self.assertFalse(os.path.exists(os.path.join(p, "node_modules")))
        self.assertFalse(os.path.exists(os.path.join(p, "web", "node_modules")))
        self.assertFalse(os.path.exists(os.path.join(p, ".next")))
        self.assertEqual(open(os.path.join(p, "geaendert.txt")).read(), "offen")
        self.assertTrue(os.path.exists(os.path.join(p, ".gitignore")))
        self.assertEqual(len(e["ignoriert_entfernt"]), 3)

    def test_loeschen_macht_den_worktree_nicht_jung(self):
        # Löschen des obersten node_modules setzte den Zeitstempel des Worktrees neu, er galt danach als zu jung
        p = self.mit_ignoriert("a")
        vorher = os.stat(p).st_mtime
        self.run_()
        self.assertFalse(os.path.exists(os.path.join(p, "node_modules")))
        self.assertAlmostEqual(os.stat(p).st_mtime, vorher, delta=1)
        self.assertEqual(self.run_()["bleibt"][p], "offene Aenderungen oder git status fehlgeschlagen")

    def test_trocken_loescht_auch_ignorierte_nicht(self):
        p = self.mit_ignoriert("a")
        e = self.run_(trocken=True)
        self.assertEqual(len(e["ignoriert_entfernt"]), 3)
        self.assertTrue(os.path.exists(os.path.join(p, "node_modules", "x", "f")))

    def test_versionierter_ordner_gleichen_namens_bleibt(self):
        p = self.mit_ignoriert("a")
        os.makedirs(os.path.join(p, "docs", "node_modules"))
        open(os.path.join(p, "docs", "node_modules", "v"), "w").write("1")
        g(p, "add", "-f", "docs/node_modules/v")
        g(p, "commit", "-q", "-m", "versioniert")
        g(p, "push", "-q", "origin", "claude/a")
        self.altern(p, "a")
        self.run_()
        self.assertTrue(os.path.exists(os.path.join(p, "docs", "node_modules", "v")))
        self.assertFalse(os.path.exists(os.path.join(p, "node_modules")))

    def test_ordner_mit_aktivem_prozess_bleiben(self):
        p = self.mit_ignoriert("a")
        pr = subprocess.Popen(["sleep", "30"], cwd=p)
        try:
            time.sleep(0.5)
            e = self.run_()
            self.assertEqual(e["bleibt"][p], "von einem Prozess belegt")
            self.assertTrue(os.path.exists(os.path.join(p, "node_modules", "x", "f")))
            self.assertEqual(e["ignoriert_entfernt"], [])
        finally:
            pr.kill()

    def test_gesperrter_worktree_bleibt_unberuehrt(self):
        p = self.mit_ignoriert("a")
        g(self.repo, "worktree", "lock", p)
        e = self.run_()
        self.assertEqual(e["bleibt"][p], "gesperrt")
        self.assertTrue(os.path.exists(os.path.join(p, "node_modules", "x", "f")))

    def test_zu_junger_worktree_behaelt_ordner(self):
        p = self.mit_ignoriert("a")
        os.utime(p)
        self.assertEqual(self.run_()["bleibt"][p], "zu jung")
        self.assertTrue(os.path.exists(os.path.join(p, "node_modules", "x", "f")))

    def test_symlink_wird_nicht_gefolgt(self):
        p = self.mit_ignoriert("a")
        ziel = os.path.join(self.d, "ziel")
        os.makedirs(ziel)
        open(os.path.join(ziel, "wichtig"), "w").write("1")
        os.makedirs(os.path.join(p, "lib"))
        os.symlink(ziel, os.path.join(p, "lib", "node_modules"))
        self.altern(p, "a")
        self.run_()
        self.assertTrue(os.path.exists(os.path.join(ziel, "wichtig")))
        self.assertTrue(os.path.islink(os.path.join(p, "lib", "node_modules")))

    def test_sauberer_worktree_mit_node_modules_wird_entfernt(self):
        p = self.wt("a")
        open(os.path.join(p, ".gitignore"), "w").write("node_modules\n")
        g(p, "add", ".gitignore")
        g(p, "commit", "-q", "-m", "ignore")
        g(p, "push", "-q", "origin", "claude/a")
        os.makedirs(os.path.join(p, "node_modules"))
        open(os.path.join(p, "node_modules", "f"), "w").write("1")
        self.altern(p, "a")
        self.assertEqual(self.run_()["entfernt"], [p])
        self.assertFalse(os.path.exists(p))

    def ignoriert(self, regel, **dateien):
        """Sauberer, gepushter Worktree a mit .gitignore-Regel und ignorierten Dateien darin."""
        p = self.wt("a")
        for pfad, inhalt in dict(dateien, **{".gitignore": regel + "\n"}).items():
            os.makedirs(os.path.dirname(os.path.join(p, pfad)) or p, exist_ok=True)
            with open(os.path.join(p, pfad), "w") as f:
                f.write(inhalt)
        g(p, "add", ".gitignore")
        g(p, "commit", "-q", "-m", "ignore")
        g(p, "push", "-q", "origin", "claude/a")
        self.altern(p, "a")
        return p

    def test_ignorierte_datei_wird_vor_dem_entfernen_gesichert(self):   # Bildbelege waren endgültig weg
        p = self.ignoriert("*.jpg\n__pycache__\n*.csv", **{"belege/bild.jpg": "Beleg", "x/__pycache__/m.pyc": "1", "gleich.csv": "wie Haupt"})
        with open(os.path.join(self.repo, "gleich.csv"), "w") as f:
            f.write("wie Haupt")
        self.assertEqual(self.run_()["entfernt"], [p])
        self.assertEqual([os.path.basename(f) for f in self.gesichert("") if "-ignoriert" in f], ["bild.jpg"])
        self.assertEqual(open(self.gesichert("bild.jpg")[0]).read(), "Beleg")

    def test_eigene_zugangsdatei_haelt_den_worktree(self):
        p = self.ignoriert(".env*", **{".env.local": "PROBE=1"})
        self.assertEqual(self.run_()["bleibt"][p], "eigene .env-Datei")
        self.assertTrue(os.path.exists(os.path.join(p, ".env.local")))
        self.assertEqual([f for f in self.gesichert("") if "-ignoriert" in f], [])

    def test_worktree_im_worktree_haelt_den_aeusseren(self):
        p = self.ignoriert(".claude/worktrees/")
        g(self.repo, "worktree", "add", "-q", "-b", "innen", os.path.join(p, ".claude", "worktrees", "innen"), "main")
        self.altern(p, "a")
        self.assertIn("Worktree darin", self.run_()["bleibt"][p])

    def test_leere_prozessliste_heisst_nicht_lesbar(self):
        with unittest.mock.patch.object(wa.subprocess, "run", return_value=subprocess.CompletedProcess([], 1, "", "")):
            self.assertIsNone(wa.cwd_pfade())

    def test_prozess_kommt_waehrend_des_laufs(self):
        p = self.wt("a")
        with unittest.mock.patch.object(wa, "cwd_pfade", side_effect=[["/"], ["/", p]]):
            self.assertEqual(self.run_()["bleibt"][p], "von einem Prozess belegt")
        self.assertTrue(os.path.exists(p))

    def test_fremder_worktree_wird_nie_entfernt_und_verliert_nur_ordner(self):
        p = os.path.join(self.d, "woanders")
        g(self.repo, "worktree", "add", "-q", "-b", "x", p, "main")
        open(os.path.join(p, ".gitignore"), "w").write("node_modules\n")
        os.makedirs(os.path.join(p, "node_modules"))
        open(os.path.join(p, "node_modules", "f"), "w").write("1")
        open(os.path.join(p, "eigen.txt"), "w").write("1")
        old = time.time() - 10 * 3600
        os.utime(p, (old, old))
        for n in ("HEAD", "index"):
            q = os.path.join(self.repo, ".git", "worktrees", "woanders", n)
            if os.path.exists(q):
                os.utime(q, (old, old))
        e = self.run_()
        self.assertEqual(e["entfernt"], [])
        self.assertTrue(os.path.exists(p))
        self.assertTrue(os.path.exists(os.path.join(p, "eigen.txt")))
        self.assertFalse(os.path.exists(os.path.join(p, "node_modules")))

    def test_fremder_junger_worktree_bleibt_ganz(self):
        p = os.path.join(self.d, "woanders")
        g(self.repo, "worktree", "add", "-q", "-b", "x", p, "main")
        open(os.path.join(p, ".gitignore"), "w").write("node_modules\n")
        os.makedirs(os.path.join(p, "node_modules"))
        self.assertEqual(self.run_()["bleibt"][p], "zu jung")
        self.assertTrue(os.path.exists(os.path.join(p, "node_modules")))

    def zweig(self, name, **kw):
        """Lokaler Zweig ohne Worktree; mit neu=True mit einem Commit, den origin/main nicht kennt."""
        g(self.repo, "branch", name, "main")
        if kw.get("neu"):
            p = os.path.join(self.d, "tmp-" + name.replace("/", "-"))
            g(self.repo, "worktree", "add", "-q", p, name)
            g(p, "commit", "-q", "--allow-empty", "-m", "nur lokal " + name)  # eigener Text: gleiche Sekunde gaebe sonst denselben Commit
            g(self.repo, "worktree", "remove", "--force", p)

    def zweige(self):
        out = subprocess.run(["git", "-C", self.repo, "branch", "--format=%(refname:short)"], capture_output=True, text=True).stdout
        return set(out.split())

    def test_zweig_mit_ziffern_im_namen_geht_weg(self):   # 22.12.: 30 ruhende Zweige blieben liegen, weil die Ziffern zur Zeit zählten
        self.zweig("claude/adoring-9f9fb6")
        self.assertEqual(self.run_()["zweige_entfernt"], ["r: claude/adoring-9f9fb6"])

    def test_gemergte_zweige_ohne_worktree_gehen_weg(self):
        for n in ("fertig", "sicherung/x", "verwaist/y", "pin/z"):
            self.zweig(n)
        self.zweig("offen", neu=True)
        p = self.wt("a")  # Zweig mit Worktree, nicht alt genug fuer die Entfernung
        os.utime(p)
        e = self.run_()
        self.assertEqual(e["zweige_entfernt"], ["r: fertig"])
        self.assertEqual(self.zweige(), {"main", "offen", "sicherung/x", "verwaist/y", "pin/z", "claude/a"})

    def test_zweig_gemergt_obwohl_haupt_head_hinterherhinkt(self):
        self.zweig("fertig", neu=True)
        g(self.repo, "push", "-q", "origin", "fertig:main")  # origin/main kennt den Commit, das lokale main nicht
        self.assertEqual(self.run_()["zweige_entfernt"], ["r: fertig"])
        self.assertNotIn("fertig", self.zweige())

    def test_ohne_fetch_bleiben_zweige(self):
        self.zweig("fertig")
        g(self.repo, "remote", "set-url", "origin", os.path.join(self.wurzel, "gibt-es-nicht.git"))
        self.assertEqual(self.run_()["zweige_entfernt"], [])
        self.assertIn("fertig", self.zweige())

    def test_trocken_loescht_keinen_zweig(self):
        self.zweig("fertig")
        self.assertEqual(self.run_(trocken=True)["zweige_entfernt"], ["r: fertig"])
        self.assertIn("fertig", self.zweige())

    # --- Reste 21.12.: Squash-Merges ueber gemergte PRs, Sicherung vor jedem Loeschen ---
    def test_gemergter_zweig_wird_vor_dem_loeschen_als_refs_gesichert(self):
        self.zweig("fertig")
        sha = self.sha("fertig")
        self.assertEqual(self.run_()["zweige_entfernt"], ["r: fertig"])
        refs = self.gesichert(".refs")
        self.assertEqual(len(refs), 1)
        self.assertEqual(open(refs[0]).read(), "%s refs/heads/fertig\n" % sha)
        self.assertEqual(self.gesichert(".bundle"), [])   # origin/main kennt alles: kein leeres Bundle

    def test_squash_gemergter_zweig_geht_mit_bundle_und_ist_wiederherstellbar(self):
        self.zweig("squash", neu=True)
        self.zweig("offen", neu=True)
        sha = self.sha("squash")
        e = self.run_(koepfe=[sha])
        self.assertEqual(e["zweige_entfernt"], ["r: squash"])
        self.assertEqual(self.zweige(), {"main", "offen"})
        b = self.gesichert(".bundle")
        self.assertEqual(len(b), 1)
        g(self.repo, "fetch", "-q", b[0], "refs/heads/squash:refs/heads/zurueck")
        self.assertEqual(self.sha("zurueck"), sha)

    def test_worktree_mit_kopf_eines_gemergten_prs_wird_entfernt_und_sein_zweig_gesichert(self):
        p = self.wt("a")
        g(p, "commit", "-q", "--allow-empty", "-m", "squash-gemergt")
        self.altern(p, "a")
        sha = subprocess.run(["git", "-C", p, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        e = self.run_(koepfe=[sha])
        self.assertEqual((e["entfernt"], e["zweige_entfernt"]), ([p], ["r: claude/a"]))
        self.assertIn("%s refs/heads/claude/a" % sha, open(self.gesichert(".refs")[0]).read())

    def test_ungemergter_zweig_eines_entfernten_worktrees_bleibt(self):
        p = self.wt("a")
        g(p, "commit", "-q", "--allow-empty", "-m", "neu")
        g(p, "push", "-q", "origin", "claude/a")
        self.altern(p, "a")
        e = self.run_()
        self.assertEqual((e["entfernt"], e["zweige_entfernt"]), ([p], []))
        self.assertIn("claude/a", self.zweige())

    def test_zweig_dessen_inhalt_schon_in_main_ist_geht_mit_bundle(self):
        self.zweig("kopie")
        p = os.path.join(self.d, "tmp-k")
        g(self.repo, "worktree", "add", "-q", p, "kopie")
        open(os.path.join(p, "f"), "w").write("gleich\n")
        g(p, "add", "f")
        g(p, "commit", "-q", "-m", "auf dem Zweig")
        g(self.repo, "worktree", "remove", "--force", p)
        q = os.path.join(self.d, "tmp-m")
        g(self.repo, "worktree", "add", "-q", "--detach", q, "main")
        open(os.path.join(q, "f"), "w").write("gleich\n")
        g(q, "add", "f")
        g(q, "commit", "-q", "-m", "derselbe Inhalt, anderer Commit")
        g(q, "push", "-q", "origin", "HEAD:main")
        g(self.repo, "worktree", "remove", "--force", q)
        self.zweig("anders", neu=True)
        p2 = os.path.join(self.d, "tmp-a")
        g(self.repo, "worktree", "add", "-q", p2, "anders")
        open(os.path.join(p2, "f"), "w").write("anders\n")
        g(p2, "add", "f")
        g(p2, "commit", "-q", "-m", "anderer Inhalt")
        g(self.repo, "worktree", "remove", "--force", p2)
        self.assertEqual(self.run_()["zweige_entfernt"], ["r: kopie"])
        self.assertIn("anders", self.zweige())
        self.assertEqual(len(self.gesichert(".bundle")), 1)

    def test_frisch_bewegter_zweig_bleibt(self):
        os.environ.pop("GIT_COMMITTER_DATE", None)
        self.zweig("frisch")
        self.assertEqual(self.run_()["zweige_entfernt"], [])
        self.assertIn("frisch", self.zweige())

    def test_tag_gleichen_namens_haelt_nichts_auf(self):
        self.zweig("fertig")
        g(self.repo, "tag", "fertig", "main")
        self.assertEqual(self.run_()["zweige_entfernt"], ["r: fertig"])

    def test_ausgecheckter_zweig_wird_nicht_geloescht(self):
        self.zweig("fertig")
        alt = wa.sichern
        p = os.path.join(self.d, "spaet")
        def sichern_dann_auschecken(*a):   # eine Sitzung checkt den Zweig aus, waehrend das Bundle entsteht
            g(self.repo, "worktree", "add", "-q", p, "fertig")
            return alt(*a)
        wa.sichern = sichern_dann_auschecken
        try:
            self.assertEqual(self.run_()["zweige_entfernt"], [])
        finally:
            wa.sichern = alt
        self.assertIn("fertig", self.zweige())

    def test_pr_mit_inhalt_auf_main_wird_gesichert_und_geschlossen(self):
        zu = []
        a = self.pr(7, "nachgebaut\n", auf_main=True)
        b = self.pr(8, "eigener inhalt\n")
        c = self.pr(9, "frisch\n", auf_main=True, alt=False)
        e = self.run_(prs=[a, b, c], geschlossen=zu)
        self.assertEqual(e["prs_geschlossen"], ["r: #7"])
        self.assertEqual([n for n, _ in zu], [7])
        self.assertIn(a["headRefOid"][:10], zu[0][1])
        self.assertEqual(self.sha("refs/aufraeumen/pr/7"), a["headRefOid"])
        self.assertNotEqual(subprocess.run(["git", "-C", self.repo, "rev-parse", "-q", "--verify", "refs/aufraeumen/pr/8"]).returncode, 0)
        refs = [f for f in self.gesichert(".refs") if "-prs-" in f]
        self.assertIn("%s refs/aufraeumen/pr/7" % a["headRefOid"], open(refs[0]).read())

    def test_pr_trocken_schliesst_nichts(self):
        zu = []
        a = self.pr(7, "nachgebaut\n", auf_main=True)
        self.assertEqual(self.run_(trocken=True, prs=[a], geschlossen=zu)["prs_geschlossen"], ["r: #7"])
        self.assertEqual(zu, [])

    def test_pr_der_sich_bewegt_hat_bleibt(self):
        zu = []
        a = self.pr(7, "nachgebaut\n", auf_main=True)
        a["headRefOid"] = "0" * 40
        self.assertEqual(self.run_(prs=[a], geschlossen=zu)["prs_geschlossen"], [])
        self.assertEqual(zu, [])

    def test_sicherung_scheitert_dann_bleibt_jeder_zweig(self):
        self.zweig("fertig")
        open(os.path.join(self.d, "sicherung"), "w").write("eine Datei statt eines Ordners")
        self.assertEqual(self.run_()["zweige_entfernt"], [])
        self.assertIn("fertig", self.zweige())


    def test_help_und_unbekannte_option_raeumen_nichts(self):   # beides lief scharf
        with unittest.mock.patch.object(wa, "lauf", side_effect=AssertionError("Lauf gestartet")):
            for args, code in ((["--help"], 0), (["--trocke"], 2), (["--alter-h"], 2)):
                with self.assertRaises(SystemExit) as e, contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    wa.main(args)
                self.assertEqual(e.exception.code, code, args)


if __name__ == "__main__":
    unittest.main()
