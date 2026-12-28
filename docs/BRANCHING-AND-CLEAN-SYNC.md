# Branch Selection, Clean Synchronization, and Local Installation

This guide defines the branch used for the current SIFO integration work, how to verify an existing laptop checkout against GitHub, and how to install from that existing checkout.

## 1. Repository and dated verification snapshot

Repository: https://github.com/realsifocopypaste333/sifo-ai-model  
Remote name: **origin**  
Remote URL: https://github.com/realsifocopypaste333/sifo-ai-model.git  
Integration staging branch: **integration/master-into-idtech4-current**  
IDTech4 target branch: **idtech4-sifo-adaptation**

GitHub identifies **master** as the repository default branch. The current integration is reviewed on **integration/master-into-idtech4-current** and is intended for **idtech4-sifo-adaptation** after CI and review. **master** remains the repository default.

Snapshot verified on **29 December 2026**:

| Item | Value |
|---|---|
| Default branch | master |
| Integration staging branch | integration/master-into-idtech4-current |\n| IDTech4 target branch | idtech4-sifo-adaptation |
| Integration branch commit | live staging HEAD (see GitHub branch ref) |
| master commit at that snapshot | cbf0bb5c799b0c32931e9fbbe27f4d040bfdcccc |
| Branch comparison at that time | check the live comparison in PR #14; counts can change |
| Recorded CI run | current Actions runs for the staging branch |
| Recorded CI result | python and olmo3-reference-parity succeeded |

This is a dated record, not a permanent promise that the branch will never move. Always fetch before making a new claim that a local checkout is current.

- [Integration branch](https://github.com/realsifocopypaste333/sifo-ai-model/tree/integration/master-into-idtech4-current)
- [Recorded commit](https://github.com/realsifocopypaste333/sifo-ai-model/tree/integration/master-into-idtech4-current)
- [Recorded CI run](https://github.com/realsifocopypaste333/sifo-ai-model/actions?query=branch%3Aintegration%2Fmaster-into-idtech4-current)

## 2. master versus integration/master-into-idtech4-current

A branch is a movable Git reference to a commit.

- **master** is the configured default branch. GitHub displays it by default.
- **integration/master-into-idtech4-current** is the integration branch used by this guide.
- **origin/integration/master-into-idtech4-current** is the local remote-tracking reference, updated by fetch.
- **HEAD** identifies the commit currently checked out locally.

Switching to integration/master-into-idtech4-current does not merge it into master. Fetching does not modify master. Resetting the selected local branch to origin/integration/master-into-idtech4-current moves that local branch only; it does not update the GitHub branch and does not move master.

Do not merge this integration into master. The intended merge target is idtech4-sifo-adaptation through the reviewed pull request.

## 3. What proves a local checkout is MATCH

Use all four conditions:

1. **Repository identity:** origin points to the expected GitHub repository.
2. **Branch identity:** the active branch is integration/master-into-idtech4-current.
3. **Commit identity:** local HEAD equals the fetched origin/integration/master-into-idtech4-current SHA.
4. **Working-tree state:** git status reports no staged, unstaged, or untracked non-ignored changes.

Fetch first, compare second. Without fetch, origin/integration/master-into-idtech4-current may be an old local snapshot.

A matching commit plus a clean working tree proves that Git-tracked source at that commit matches. It does not compare ignored files, Python virtual environments, model databases, caches, local configuration, or other machine-specific data. Those are outside ordinary Git tracking.

## 4. Locate the existing checkout — do not clone again

If the project was already cloned, update that checkout instead of creating another copy.

Find Git repositories beneath the project directory:

~~~bash
find "$HOME/project" -maxdepth 5 -type d -name .git -print 2>/dev/null
~~~

Inspect each candidate:

~~~bash
git -C /path/to/candidate rev-parse --show-toplevel
git -C /path/to/candidate remote -v
git -C /path/to/candidate status --short --branch
git -C /path/to/candidate log -1 --oneline
~~~

Choose the candidate whose origin is exactly:

~~~text
https://github.com/realsifocopypaste333/sifo-ai-model.git
~~~

Do not select a directory merely because its name contains "sifo"; a machine may contain several unrelated SIFO projects, demos, backups, or nested repositories.

If an earlier operation renamed the checkout to a backup-style directory, keep it until the remote URL, branch, commit, and status have been inspected. Rename it only if the desired destination does not already exist. Never overwrite another checkout or delete a backup to make the folder name look tidy.

Guarded example (change SOURCE to the exact path found on the machine):

~~~bash
SOURCE="$HOME/project/sifo-ai-model.backup"
DEST="$HOME/project/sifo-ai-model"

test -d "$SOURCE/.git" || { echo "Source is not the expected Git repository."; exit 1; }
test ! -e "$DEST" || { echo "Destination already exists; inspect both directories."; exit 1; }
mv -- "$SOURCE" "$DEST"
~~~

## 5. Safe update workflow for an existing checkout

First enter the existing repository. Do not run Git commands from its parent directory:

~~~bash
cd "$HOME/project/sifo-ai-model"
git rev-parse --show-toplevel
git remote get-url origin
git branch --show-current
git status --short --branch
~~~

Confirm the origin URL. If there are local changes, decide how to commit or back them up before switching branches. Do not discard them automatically.

Fetch current remote references:

~~~bash
git fetch origin --prune
~~~

Switch to the integration branch:

~~~bash
git switch integration/master-into-idtech4-current
~~~

If the branch does not exist locally but does exist remotely:

~~~bash
git switch --track -c integration/master-into-idtech4-current origin/integration/master-into-idtech4-current
~~~

Set upstream if needed:

~~~bash
git branch --set-upstream-to=origin/integration/master-into-idtech4-current integration/master-into-idtech4-current
~~~

Inspect divergence:

~~~bash
git rev-list --left-right --count HEAD...origin/integration/master-into-idtech4-current
~~~

The first number is local-only commits; the second is remote-only commits. A normal fast-forward update should have zero local-only commits. If the working tree is clean and the local branch is only behind, update without creating a merge commit:

~~~bash
git pull --ff-only origin integration/master-into-idtech4-current
~~~

If local-only commits exist, stop and review them. Do not reset or force-push just to make the numbers zero.

## 6. Exact MATCH verification

Run after a successful fetch:

~~~bash
cd "$HOME/project/sifo-ai-model"

EXPECTED_BRANCH="integration/master-into-idtech4-current"
EXPECTED_REMOTE="https://github.com/realsifocopypaste333/sifo-ai-model.git"
BRANCH="$(git branch --show-current)"
REMOTE_URL="$(git remote get-url origin)"
LOCAL_SHA="$(git rev-parse HEAD)"
REMOTE_SHA="$(git rev-parse "refs/remotes/origin/$EXPECTED_BRANCH")"
CHANGES="$(git status --porcelain)"

printf 'Branch:      %s\n' "$BRANCH"
printf 'Remote:      %s\n' "$REMOTE_URL"
printf 'Local HEAD:  %s\n' "$LOCAL_SHA"
printf 'Remote HEAD: %s\n' "$REMOTE_SHA"

if [ "$BRANCH" = "$EXPECTED_BRANCH" ] &&
   [ "$REMOTE_URL" = "$EXPECTED_REMOTE" ] &&
   [ "$LOCAL_SHA" = "$REMOTE_SHA" ] &&
   [ -z "$CHANGES" ]; then
  echo "MATCH: local checkout matches fetched remote branch and is clean."
else
  echo "NOT MATCH: inspect repository, branch, commit divergence, and working tree."
  git status --short --branch
  git rev-list --left-right --count "HEAD...origin/$EXPECTED_BRANCH"
  exit 1
fi
~~~

Compare the complete 40-character SHA, not only its first seven characters.

## 7. What MATCH does and does not prove

MATCH proves source-control synchronization against the remote-tracking branch fetched from GitHub and a clean ordinary working tree.

It does not prove that SIFO is installed, Python packages work, the model database exists or passes integrity verification, Vulkan is available, the local server is running, or the machine has sufficient resources.

To inspect ignored files:

~~~bash
git status --short --ignored
~~~

Do not remove ignored data automatically. Virtual environments, model databases, logs, caches, and local configuration are often intentionally ignored by Git.

## 8. Destructive commands — use only after review

These are not routine update commands:

~~~bash
git reset --hard origin/integration/master-into-idtech4-current
git clean -fd
git clean -fdx
~~~

- **reset --hard** discards staged and unstaged changes to tracked files and moves the currently selected local branch.
- **clean -fd** removes untracked, non-ignored files and directories.
- **clean -fdx** also removes ignored files, potentially including virtual environments, caches, configuration, generated assets, and local data.

Preview ordinary untracked removal with:

~~~bash
git clean -nd
~~~

Preview removal including ignored files with:

~~~bash
git clean -ndx
~~~

Back up important local data outside the repository first. A stash using -u includes untracked files but does not include ignored files. A stash is not a substitute for a verified backup of databases or other important data.

Never run reset or clean until git rev-parse --show-toplevel confirms the intended SIFO repository root.

## 9. Install SIFO from the synchronized checkout

The installer must be run from the repository root, where install.sh, pyproject.toml, and src/sifo are present.

Check branch, Python, and disk:

~~~bash
cd "$HOME/project/sifo-ai-model"
git branch --show-current
git rev-parse HEAD
python3 --version
df -h "$HOME"
~~~

The documented target is 64-bit Debian-based Linux with Python 3.11 or newer. Install prerequisites on Debian/Ubuntu if needed:

~~~bash
sudo apt update
sudo apt install -y \
  git ca-certificates curl wget \
  python3 python3-venv python3-pip python3-dev \
  build-essential pkg-config
~~~

Run the installer as the normal user, never with sudo:

~~~bash
chmod +x install.sh
./install.sh
~~~

The root install.sh delegates to packaging/install.sh. The installer checks that it is not running as root, verifies Python and download tools, checks disk space, creates a private virtual environment, installs SIFO and selected optional dependencies, downloads and verifies model assets, creates user-level shortcuts, and starts SIFO.

### Source branch and model release are separate

The source code comes from the checked-out integration/master-into-idtech4-current commit. The model database is not stored in Git: the installer reads the repository's latest GitHub Release metadata and downloads the numbered SQLite model parts from that release.

At the 29 December 2026 snapshot, the latest inspected release was **sifo-olmo3-linux-x86_64-56**. It contained 49 numbered OLMo SQLite parts totaling approximately 3.04 GiB. The installer estimated approximately 8.69 GiB of free workspace for a fresh install using those assets. These are dated observations, not fixed requirements. The installer calculates exact needs from the release it actually finds; its preflight is authoritative.

For every model part, the installer checks the expected sequence, file size, and published SHA-256 digest. It then assembles the database through a temporary file and runs native model verification. A Git MATCH does not mean this model download or verification has happened.

An existing valid model database is preserved. Interrupted downloads can be resumed. Failed verification retains downloaded parts for diagnosis.

### Python environment and Vulkan

The isolated environment is created at:

~~~text
~/.local/share/sifo/venv
~~~

The default model database is:

~~~text
~/.local/share/sifo/models/olmo3-native.sqlite3
~~~

The installer installs import, inference, Vulkan, web-search, and attachment extras, then refreshes the local SIFO package so rerunning it after a source update refreshes installed code.

A Vulkan adapter is probed. If it is unavailable and SIFO_REQUIRE_VULKAN is not set to 1, installation can continue using CPU fallback. Vulkan is not required for a CPU installation.

### Service and commands

After model verification, the installer starts SIFO and requests the desktop browser open:

~~~text
http://127.0.0.1:11435/
~~~

User commands are installed under:

~~~text
~/.local/bin
~~~

~~~bash
sifo-start
sifo-status
sifo-logs
sifo-stop
~~~

If commands are not found, add the directory to PATH:

~~~bash
export PATH="$HOME/.local/bin:$PATH"
~~~

The installer starts SIFO once. It does not create a systemd unit, login autostart, cron job, or boot service. On a headless system, it prints the URL instead of opening a browser.

Keep the service on localhost unless a separately designed authenticated remote-access layer is deployed.

## 10. Verify installation

After installation:

~~~bash
sifo-status
sifo-logs --lines 200
~~~

Open http://127.0.0.1:11435/ in the browser and check that:

1. model integrity verification succeeded;
2. the SIFO process is running;
3. the HTTP endpoint responds on the configured host and port;
4. the browser loads the SIFO interface;
5. a simple prompt returns a response;
6. the log has no repeating startup exception.

If the installer stops before the service starts, installation is not complete even if Git reports MATCH.

## 11. Troubleshooting

| Symptom | Likely cause | Safe next step |
|---|---|---|
| Directory does not exist | Checkout is elsewhere or has a backup-style name | Find .git directories and inspect origin for each candidate. |
| fatal: not a git repository | Commands ran from a parent or unrelated directory | Enter the repository and check git rev-parse --show-toplevel. |
| Wrong branch | Local checkout is on master or another branch | Fetch and switch to integration/master-into-idtech4-current; do not merge. |
| Local and remote SHAs differ | Checkout is behind, ahead, or divergent | Inspect rev-list --left-right --count first. |
| pull --ff-only refuses | Local branch has unique commits or divergence | Stop and review local commits. |
| Python is too old | Python below 3.11 | Install supported Python and its venv package. |
| curl/wget missing | Download tools are absent | Install Debian prerequisites. |
| Insufficient disk | Download and assembly workspace will not fit | Free space or use a larger filesystem; trust installer preflight. |
| Vulkan probe fails | Driver, loader, or adapter unavailable | Use CPU fallback unless Vulkan is mandatory. |
| Port already in use | Another process occupies the configured port | Inspect the process before choosing another SIFO_PORT. |
| Model verification fails | Incomplete/corrupt download or database | Preserve logs and downloaded parts for diagnosis. |
| sifo-start not found | ~/.local/bin is not on PATH | Add it to PATH or use its full path. |

When requesting help, include OS version, Python version, exact command, branch, commit SHA, and relevant error lines. Remove passwords, access tokens, private keys, and personal data.

## 12. CI scope

The SIFO checks workflow runs for integration/master-into-idtech4-current and idtech4-sifo-adaptation.

CI results are specific to a commit. Check the SIFO checks and IDTech4 maximum native build workflows for the exact current HEAD before relying on them.

- **python:** shell syntax checks, installer safety-preflight smoke tests, Python compilation, documentation synchronization, lint, knowledge-memory tests, and the full suite;
- **olmo3-reference-parity:** comparison of the native CPU graph against the Transformers OLMo 3 reference.

Historical test counts are not evidence for the current HEAD; use the latest completed checks attached to the exact current HEAD. CI validates automated checks in its runner; it does not install SIFO on an individual laptop, inspect that laptop's disk or GPU, or prove its local service is running. Check the latest workflow run for the commit currently fetched.

## 13. Recommended daily workflow

For an existing checkout:

~~~bash
cd "$HOME/project/sifo-ai-model"
git status --short --branch
git fetch origin --prune
git switch integration/master-into-idtech4-current
git pull --ff-only origin integration/master-into-idtech4-current
git status --short --branch
~~~

If the source changed and the installed environment needs refreshing:

~~~bash
./install.sh
sifo-status
sifo-logs --lines 100
~~~

Do not clone an existing checkout again, reset a branch merely to make it appear current, or run destructive cleanup without previewing what will be removed.

## 14. Operational rule

During review use **integration/master-into-idtech4-current**. After PR #14 is merged, use **idtech4-sifo-adaptation** and verify the complete HEAD SHA before building. Keep **master** separate unless a separately reviewed merge or release process says otherwise. Treat Git source synchronization, model database installation, and service startup as three independent states, each requiring its own verification.
