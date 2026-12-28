# Branching and Clean Synchronization

This chapter explains which SIFO branch is used for the current integration work, how to verify a laptop checkout against GitHub, and how to install from the existing repository.

## Which branch?

The repository default branch is **master**. The integration staging branch covered here is **integration/master-into-idtech4-current**. The destination is **idtech4-sifo-adaptation** after PR review. **master** remains the default branch.

Recorded snapshot from 29 December 2026:

- integration branch: integration/master-into-idtech4-current
- integration commit: see the live staging branch ref
- master commit at that time: cbf0bb5c799b0c32931e9fbbe27f4d040bfdcccc
- comparison at that time: check the live comparison in PR #14; counts can change
- CI run: current Actions runs for the staging branch, the latest CI run is in progress

These values are a dated snapshot. Fetch the remote again before relying on them later.

## What does MATCH mean?

A local checkout matches when all four conditions hold:

1. origin points to https://github.com/realsifocopypaste333/sifo-ai-model.git;
2. the active branch is integration/master-into-idtech4-current;
3. local HEAD equals the fetched origin/integration/master-into-idtech4-current SHA;
4. git status --porcelain is empty.

This proves Git-tracked source at that commit is synchronized and the ordinary working tree is clean. It does not prove the model database is installed, Python packages are ready, Vulkan works, or the local server is running. Ignored files such as virtual environments, model databases, caches, and local data are outside this Git comparison.

## Update the existing checkout — do not clone again

Enter the existing repository, not its parent directory:

~~~bash
cd "$HOME/project/sifo-ai-model"
git rev-parse --show-toplevel
git remote get-url origin
git status --short --branch
~~~

After confirming the remote and deciding how to preserve local changes, fetch and fast-forward:

~~~bash
git fetch origin --prune
git switch integration/master-into-idtech4-current
git pull --ff-only origin integration/master-into-idtech4-current
~~~

If the branch does not exist locally yet:

~~~bash
git switch --track -c integration/master-into-idtech4-current origin/integration/master-into-idtech4-current
~~~

Check divergence:

~~~bash
git rev-list --left-right --count HEAD...origin/integration/master-into-idtech4-current
~~~

The first number is local-only commits; the second is remote-only commits. If local-only commits exist, stop and review them instead of discarding them.

## Exact local verification

Run after a successful fetch:

~~~bash
EXPECTED_BRANCH="integration/master-into-idtech4-current"
EXPECTED_REMOTE="https://github.com/realsifocopypaste333/sifo-ai-model.git"
BRANCH="$(git branch --show-current)"
REMOTE_URL="$(git remote get-url origin)"
LOCAL_SHA="$(git rev-parse HEAD)"
REMOTE_SHA="$(git rev-parse "refs/remotes/origin/$EXPECTED_BRANCH")"
CHANGES="$(git status --porcelain)"

if [ "$BRANCH" = "$EXPECTED_BRANCH" ] &&
   [ "$REMOTE_URL" = "$EXPECTED_REMOTE" ] &&
   [ "$LOCAL_SHA" = "$REMOTE_SHA" ] &&
   [ -z "$CHANGES" ]; then
  echo "MATCH"
else
  echo "NOT MATCH"
  git status --short --branch
  git rev-list --left-right --count "HEAD...origin/$EXPECTED_BRANCH"
  exit 1
fi
~~~

Compare full 40-character SHAs. A short SHA is only a display abbreviation.

## Destructive cleanup warning

Do not use these as routine update steps:

~~~bash
git reset --hard origin/integration/master-into-idtech4-current
git clean -fd
git clean -fdx
~~~

reset --hard discards local tracked-file changes. clean -fd deletes untracked, non-ignored files. clean -fdx also deletes ignored files, potentially including virtual environments, caches, configuration, and local generated data.

Preview with git clean -nd and git clean -ndx before considering deletion. Back up important data. Never run reset or clean until git rev-parse --show-toplevel confirms the intended repository root.

## Install from the synchronized branch

Use 64-bit Debian-based Linux and Python 3.11 or newer. Install prerequisites if needed:

~~~bash
sudo apt update
sudo apt install -y git ca-certificates curl wget python3 python3-venv python3-pip python3-dev build-essential pkg-config
~~~

Run as the normal user, never with sudo:

~~~bash
cd "$HOME/project/sifo-ai-model"
python3 --version
df -h "$HOME"
chmod +x install.sh
./install.sh
~~~

The installer creates a private Python environment under ~/.local/share/sifo/venv, installs SIFO and selected dependencies, downloads and verifies model database assets, creates commands in ~/.local/bin, and starts the service.

Source code and model binaries are separate. Source code comes from the checked-out integration/master-into-idtech4-current commit. Model assets are fetched from the repository's latest GitHub Release endpoint, checked for size and SHA-256, assembled into SQLite, and verified.

At the 29 December 2026 snapshot, the latest inspected release was sifo-olmo3-linux-x86_64-56 with 49 parts totaling about 3.04 GiB. The installer estimated about 8.69 GiB of free workspace for a fresh install. Values may change; the installer's own disk preflight is authoritative.

If Vulkan is unavailable, installation normally continues with CPU fallback unless SIFO_REQUIRE_VULKAN=1 is set. After installation, the default web address is http://127.0.0.1:11435/.

Useful commands:

~~~bash
sifo-status
sifo-logs --lines 200
sifo-stop
sifo-start
~~~

The installer does not create automatic login or boot startup.

## Troubleshooting checklist

- Wrong directory: find the existing .git directory and verify its origin.
- Wrong branch: fetch and switch to integration/master-into-idtech4-current.
- SHA mismatch: inspect ahead/behind counts before choosing a fast-forward or recovery.
- Local commits: preserve and review them; do not discard blindly.
- Python too old: install Python 3.11+ and the venv package.
- Missing curl/wget: install Debian prerequisites.
- Disk shortage: free space or use a larger filesystem; trust installer preflight.
- Vulkan unavailable: use CPU fallback unless Vulkan is mandatory.
- Port conflict: inspect the process before choosing another SIFO_PORT.
- Model verification fails: preserve the error and downloaded parts for diagnosis.

## Full technical guide

For the full Git-state explanation, backup and rename safeguards, release boundaries, CI scope, and detailed troubleshooting, read [Branch Selection, Clean Synchronization, and Local Installation](../docs/BRANCHING-AND-CLEAN-SYNC.md).
