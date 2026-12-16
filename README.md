# claude-code-plugins

Three plugins for working with Claude Code agents, in one marketplace (`agent-workbench`).

| Plugin | What it gives you |
|---|---|
| [`model-routing`](plugins/model-routing) | Seven subagent definitions with a fixed model and effort each, a routing table (`docs/routing.md`), a `PreToolUse` hook that blocks a subagent call overriding the model, a `plan` skill, a card schema for tasks handed to subagents, and the build-and-review rules the agents follow (`docs/ponytail.md`). |
| [`guardrails`](plugins/guardrails) | A write lock for main checkouts another session is working in, cleanup of merged worktrees, a guard against worktrees created in the wrong repository, a secret scan before every push (installable per repository), and shell helpers that read secrets from the macOS keychain instead of config files. |
| [`arbeitsweise`](plugins/arbeitsweise) | Three skills: `auftrag` (brief a new session with goal and context, not steps), `recherche` (research with a source per claim and a second source, else `UNKNOWN`), `cut` (hand a task over to a new session with a handoff file). |

The skills, agent definitions and hook messages are written in German; the code, this README and the plugin descriptions are English.

## Install

```
/plugin marketplace add xaversebastian/claude-code-plugins
/plugin install model-routing@agent-workbench
/plugin install guardrails@agent-workbench
/plugin install arbeitsweise@agent-workbench
```

Plugin agents are namespaced: call `model-routing:worker-sonnet`, not `worker-sonnet`. The built-in agents keep working as before; the hook only looks at calls to `model-routing:*` agents.

## model-routing

- Agents (`model-routing:<name>`): `Explore` (haiku, no write tools), `worker-haiku`, `general-purpose` (sonnet high), `worker-sonnet` (sonnet high), `worker-sonnet-xhigh`, `worker-opus` (opus medium, review and one-time retry), `worker-opus-high` (plans and critical parts). Model and effort live in each definition's head; `docs/routing.md` is generated from them and also holds the retry chain for a task that fails its acceptance check.
- Hook `modell_vorgabe`: a call to `model-routing:<name>` that sets `model` differently from the definition is blocked with the reason on stderr; leave `model` out and pick the agent of the right row. Errors in the hook never block a call.
- Skill `plan`: a plan for multi-step work with goal and acceptance, not steps; template in `skills/plan/references/skelett.md`, task-card schema in `skills/plan/references/kartenschema.md`.
- `docs/ponytail.md`: "build the smallest complete change, review in a fixed order", adapted from [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail) (MIT, see `plugins/model-routing/LICENSE-ponytail`).

## guardrails

Everything that touches a working directory is opt-in: without `GUARDRAILS_ROOT` the hook does nothing and the cleanup refuses to run.

| Variable | Meaning | Default |
|---|---|---|
| `GUARDRAILS_ROOT` | Folder whose direct children are main checkouts (`<root>/<repo>/.git`). The write lock and the worktree cleanup only look there. | empty (off) |
| `GUARDRAILS_HOME` | State folder: log, run log and the off switches `checkout-sperre.off` and `worktrees-aufraeumen.off`. | `~/.claude-guardrails` |
| `KEYCHAIN_DOMAIN` | Service names read and written by the keychain helpers are `dev/<KEYCHAIN_DOMAIN>/<NAME>`. | `default` |
| `KEYCHAIN_SECURITY` | Replacement for `/usr/bin/security` (used by the tests). | `/usr/bin/security` |

Set them in the `env` block of your Claude Code settings or in your shell.

- Write lock (`hooks/checkout_sperre.py`, `PreToolUse` on file tools and `Bash`): a sub-agent never writes into a main checkout below `GUARDRAILS_ROOT`; the main session is asked via `hooks/belegt.py` whether the checkout is in use by another session and is stopped only if it is. Linked worktrees and everything outside the root stay free. Fast-forward pulls stay free.
- Wrong-repo guard (`hooks/worktree_repo.py`): a worker started with `isolation: "worktree"` after a `cd` into another repository would get its working copy there; the hook stops that. Wanted on purpose: put the line `Worktree-Repo: <path of that repository>` in the task.
- Worktree cleanup (`scripts/worktrees_aufraeumen.py [--trocken] [--wurzel <dir>]`): removes clean, merged Claude worktrees older than four hours; everything else stays with a reason. Run it by hand or from a scheduler.
- Secret scan: `scripts/install-pre-push.sh [--force] [REPO]` installs `pre-push-secret-scan.sh` as the repository's pre-push hook (gitleaks when installed, plus a line pattern for common key formats; values are never printed). Run it again after updating the plugin.
- Keychain helpers (macOS): `scripts/mit-schluesselbund.sh VAR=NAME -- command` starts a command with the secret `dev/<domain>/NAME` in `$VAR`; `scripts/schluessel-anlegen.sh NAME` stores one (you type the value, it never appears in a command line); `scripts/schluessel-da.sh dev/<domain>/NAME` only prints `da` or `fehlt`.

The scripts sit in the plugin's cache folder (`~/.claude/plugins/cache/agent-workbench/guardrails/<version>/scripts/`) or in a clone of this repository.

## Tests

`scripts/pruefen.sh` runs `claude plugin validate` for the marketplace and each plugin, every test (`plugins/*/hooks/*_test.py`, `plugins/*/scripts/*_test.py`, `plugins/*/scripts/tests/*-test.sh`), a layout check and `scripts/sync.sh`.

## How this repository is kept current

Most files in `plugins/` are generated from the author's own working setup and carry a header saying so. `scripts/sync.sh` regenerates them from their sources (`--holen`) or, without an argument, checks that the repository equals what the sources produce and that no private marker, key or absolute path slipped in. The source map is not part of this repository: without it the script prints that it skipped the check and exits 0. Please do not edit generated files in a pull request; open an issue instead.

## License

MIT, see [LICENSE](LICENSE). `plugins/model-routing/docs/ponytail.md` is adapted from Ponytail (MIT, Dietrich Gebert), whose licence text is in `plugins/model-routing/LICENSE-ponytail`.
