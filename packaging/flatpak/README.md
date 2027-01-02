# SIFO AI Flatpak — GitHub-owned packaging

This directory is the source of truth for the SIFO Flatpak packaging. The application source, Flatpak manifest, launcher scripts, metadata, CI workflow, and release assets are maintained in:

- Repository: https://github.com/realsifocopypaste333/sifo-ai-model
- Branch for packaging work: `packaging/flatpak`
- Integration target: `master`

**SIFO is not being published to Flathub.** GitHub Releases in this repository are the distribution channel for SIFO application bundles. The GNOME Platform 50 runtime is a system dependency; it is not the source of SIFO application code.

## What this package contains

- The current SIFO Python package and CLI.
- The existing SIFO-native OLMo 3 service and browser-based Web Chat.
- Vulkan runtime dependencies and the SIFO-required Vulkan-only backend policy.
- Desktop launchers for SIFO AI and first-run model setup.
- Local logs and model data under the app-private Flatpak data directory.

The OLMo 3 model weights are **not** embedded in the application bundle. The separate setup command downloads the pinned model checkpoint and imports it into SQLite. This avoids creating a multi-gigabyte Flatpak just to distribute the application.

The current interface remains SIFO's browser-based Web Chat. The desktop entry starts the service and opens that local interface; it does not replace it with a new native GTK frontend.

## Build locally

Use Flatpak and flatpak-builder on an x86_64 Linux host. Install the GNOME Platform and matching SDK 50 from a configured runtime remote, then run from the repository root:

```bash
flatpak-builder --user --force-clean --repo=flatpak-repo \
  flatpak-build packaging/flatpak/io.github.realsifocopypaste333.SifoAI.yml

flatpak build-bundle flatpak-repo sifo-ai.flatpak \
  io.github.realsifocopypaste333.SifoAI stable
```

The manifest enables network only for its Python dependency build step, because pip resolves the extras declared in the repository's `pyproject.toml`. Release CI validates the desktop metadata, builds the package, imports the SIFO modules, and probes the Vulkan adapter in the sandbox.

## Install SIFO AI on Linux (KDE Plasma)

The package is distributed as a standalone Flatpak bundle attached to a GitHub Release. You do not need to clone the source repository or build SIFO yourself.

### 1. Check that Flatpak is installed

Open Konsole and run:

```bash
flatpak --version
```

If the command is missing, install Flatpak using your distribution's package manager, then log out and back in:

- **Kubuntu / KDE neon / Ubuntu-based:** `sudo apt install flatpak`
- **Fedora KDE:** `sudo dnf install flatpak`
- **Arch Linux / EndeavourOS:** `sudo pacman -S flatpak`
- **openSUSE KDE:** `sudo zypper install flatpak`

On Kubuntu or Ubuntu-based systems, KDE Discover may also need its Flatpak backend:

```bash
sudo apt install plasma-discover-backend-flatpak
```

### 2. Get the SIFO release bundle

Open the repository's [GitHub Releases](https://github.com/realsifocopypaste333/sifo-ai-model/releases). Download these two assets from the same release:

- `sifo-ai.flatpak` — the SIFO application bundle.
- `SHA256SUMS` — checksum for verifying the downloaded bundle.

**Important release status:** the Flatpak release is published only after PR #43 is merged into `master` and its GitHub Actions build succeeds. Until that happens, the release page may not yet contain a production-ready bundle. Do not use an old preview artifact as though it were the latest release.

### 3. Verify the downloaded file

Open Konsole in the folder containing both downloaded files (usually `~/Downloads`):

```bash
cd ~/Downloads
sha256sum -c SHA256SUMS
```

Expected result:

```text
sifo-ai.flatpak: OK
```

If the result says `FAILED`, stop here: download the bundle and checksum again from the same GitHub Release. Do not install a file whose checksum does not match.

### 4. Install the GNOME 50 runtime dependency

SIFO itself is distributed from this GitHub repository, not Flathub. The Flatpak manifest uses the upstream GNOME Platform 50 as its desktop runtime dependency. Add the runtime remote and install that dependency:

```bash
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
flatpak install --user flathub org.gnome.Platform//50
```

This does **not** publish SIFO to Flathub or install SIFO from Flathub. It only makes the GNOME runtime available to run the GitHub-built bundle.

### 5. Install the SIFO bundle

From the folder where `sifo-ai.flatpak` was downloaded:

```bash
flatpak install --user ./sifo-ai.flatpak
```

Confirm the installation:

```bash
flatpak info io.github.realsifocopypaste333.SifoAI
flatpak list --user --app
```

The `--user` option installs SIFO for your Linux account only; it does not require a system-wide installation. If you intentionally want a system-wide installation for all users, omit `--user` and use the appropriate administrative permissions.

### 6. Find SIFO in KDE Plasma

Open the KDE Application Launcher and search for **SIFO**. You should see:

- **SIFO AI** — start the service and open Web Chat.
- **SIFO AI Model Setup** — download and verify the OLMo 3 model on first use.
- **SIFO AI Stop** — stop the SIFO service.

If the entries do not appear immediately, refresh KDE's application service cache and search again:

```bash
kbuildsycoca6 --noincremental
```

You can also open the downloaded `.flatpak` file with KDE Discover if its Flatpak backend is installed. The terminal installation above is the recommended method because it shows dependency and installation errors clearly.

### Install again or update to a newer GitHub release

Download the new `sifo-ai.flatpak` and matching `SHA256SUMS` from the newer GitHub Release, verify the checksum as described above, then run:

```bash
cd ~/Downloads
sha256sum -c SHA256SUMS
flatpak install --user --or-update ./sifo-ai.flatpak
```

This installs the bundle if it is not present, or updates it when the bundle contains a newer commit. Your app data and downloaded model are kept. The GitHub release workflow creates a new release only after the build and validation steps succeed.

## Uninstall SIFO AI

There are two uninstall choices. Choose carefully because the OLMo 3 model database can be several gigabytes.

### Option A — Remove the application but keep your model and data (recommended)

Stop SIFO first. Use **SIFO AI Stop** in KDE's Application Launcher, or run:

```bash
flatpak run --command=sifo-flatpak-stop io.github.realsifocopypaste333.SifoAI
```

Then uninstall the application:

```bash
flatpak uninstall --user io.github.realsifocopypaste333.SifoAI
```

Do **not** add `--delete-data` if you want to keep your downloaded OLMo 3 model, SQLite database, logs, and app data. They remain in the Flatpak user data directory and can be reused if you reinstall SIFO later.

### Option B — Completely remove SIFO and its private data

First stop SIFO, then run:

```bash
flatpak uninstall --user --delete-data io.github.realsifocopypaste333.SifoAI
```

This removes the SIFO app and its private data, including the downloaded model, SQLite model database, download cache, logs, and runtime state. This deletion is not reversible unless you made a backup.

### Optional — Remove the GNOME 50 runtime if nothing else uses it

The GNOME runtime may be shared by other Flatpak applications. Only remove it if you are sure no other installed app needs it:

```bash
flatpak uninstall --user org.gnome.Platform//50
```

Do not remove the `flathub` remote just to uninstall SIFO. Other Flatpak applications may use that remote.

### Check that SIFO is uninstalled

```bash
flatpak list --user --app
flatpak info io.github.realsifocopypaste333.SifoAI
```

If the app was removed, the second command should report that the application is not installed. If you chose Option A, its private data directory remains under:

```text
~/.var/app/io.github.realsifocopypaste333.SifoAI/
```

## First run

1. Open **SIFO AI Model Setup** from the desktop application menu, or run:

   ```bash
   flatpak run --command=sifo-flatpak-setup io.github.realsifocopypaste333.SifoAI
   ```

2. Keep the terminal open while the pinned OLMo 3 checkpoint is downloaded, imported into SQLite, and verified. This is a multi-gigabyte download.
3. Start **SIFO AI** from the desktop menu, or run:

   ```bash
   flatpak run io.github.realsifocopypaste333.SifoAI
   ```

4. The launcher starts the native Vulkan service bound only to `127.0.0.1` and opens `http://127.0.0.1:11435/` in the default browser. Keep the terminal window open while using SIFO.
5. To stop SIFO, open **SIFO AI Stop** from the desktop application menu. You can also press Ctrl+C in the original SIFO AI terminal, or run `flatpak run --command=sifo-flatpak-stop io.github.realsifocopypaste333.SifoAI`.

The desktop menu includes three entries: **SIFO AI**, **SIFO AI Model Setup**, and **SIFO AI Stop**. KDE Plasma and other freedesktop-compatible Linux desktop environments read these installed Flatpak application entries and expose them in their application launcher.

The default `SIFO_HOME` is `$XDG_DATA_HOME/sifo`, which Flatpak maps to the app's private data directory under `~/.var/app/io.github.realsifocopypaste333.SifoAI/data/sifo`. The package does not request broad host-home access.

The Start launcher first acquires a persistent `flock` reservation and binds a private control socket before it starts the native server. This prevents two simultaneous Flatpak launches from racing to spawn duplicate servers. The server is then attached to the control daemon running in the same Flatpak instance and PID namespace. The daemon exposes only `STATUS` and `STOP` over a Unix-domain socket in the app-private runtime directory (`$XDG_RUNTIME_DIR/app/io.github.realsifocopypaste333.SifoAI`), with a private-data fallback if that runtime path is unavailable.

Separate Flatpak launches have isolated PID namespaces, so the Stop launcher cannot safely inspect or signal the server's PID directly. The owning daemon validates the SIFO command line, records the process start time, pins the exact process with Linux `pidfd_open`, and sends SIGTERM through `pidfd_send_signal`; this avoids signalling an unrelated process if a numeric PID is reused. This safe shutdown path requires a Linux kernel with pidfd support (Linux 5.3 or newer) and fails closed if the kernel or sandbox does not expose those APIs. If the control endpoint is unavailable, Stop reports that it cannot confirm shutdown rather than claiming success. No host command execution permission or broad host filesystem access is granted.

## KDE Plasma and Linux application menu

After installing the Flatpak, KDE Plasma discovers the exported desktop entries automatically. Open the Application Launcher and search for **SIFO**. The menu provides three separate actions:

- **SIFO AI** — starts the native Vulkan service and opens the local Web Chat in the default browser. Keep its terminal window open while chatting.
- **SIFO AI Model Setup** — downloads and verifies the pinned OLMo 3 model on first use. This is a one-time setup unless the model database is removed.
- **SIFO AI Stop** — sends a private `STOP` request to the control daemon running beside SIFO, then waits for that daemon to confirm the server has exited. The daemon validates the server command line and signals only its own SIFO child process; it never signals a PID observed from a different Flatpak instance.

These are standard desktop application entries, so they are available from KDE Plasma's launcher and other freedesktop-compatible Linux menus. They are menu launchers, not preconfigured global keyboard shortcuts.

If the entries do not appear immediately after installation, log out and back in or refresh KDE's application service cache:

```bash
kbuildsycoca6 --noincremental
```

The same actions are available from a terminal:

```bash
# Start SIFO AI
flatpak run io.github.realsifocopypaste333.SifoAI

# First-run model setup
flatpak run --command=sifo-flatpak-setup io.github.realsifocopypaste333.SifoAI

# Stop SIFO AI
flatpak run --command=sifo-flatpak-stop io.github.realsifocopypaste333.SifoAI
```

## Vulkan and sandbox permissions

The manifest grants only the permissions currently needed by the application:

- `--device=dri` for Vulkan GPU device access.
- `--share=network` for model acquisition, direct web/media search, and the local HTTP service.
- No broad `home`, `host`, or `host-os` filesystem permission.

The runtime must expose a working Vulkan loader and driver. A compatible physical Vulkan GPU is preferred. Mesa Lavapipe/llvmpipe is the supported software-Vulkan fallback. If neither adapter can initialize, SIFO must fail closed; this package does not enable CPU model inference.

The first GitHub-owned package targets x86_64 only. Additional architectures require their own runtime, dependency, Vulkan, and model qualification.

## Automatic GitHub Releases from master

The workflow `.github/workflows/flatpak-release.yml` runs on every push to `master` (including a merge into master). For each master commit it:

1. Checks out that exact commit from this repository.
2. Builds and validates the Flatpak, including the SIFO Python import smoke test and Vulkan adapter probe in the sandbox.
3. Exports `sifo-ai.flatpak` and calculates its SHA-256 checksum.
4. Creates a GitHub Release in this repository with tag `sifo-flatpak-master-<12-character-commit>`.
5. Publishes the bundle, `SHA256SUMS`, build information, and automatically generated release notes describing the changes since the previous release.

Every master commit has a unique concurrency group so a rapid sequence of pushes is not collapsed into a single pending build. A failed build does not publish a release. Pull-request builds validate but do not publish. Maintainers can also create a manually versioned release by pushing a `flatpak-v*` tag.

**Distribution ownership:** the GitHub repository and its GitHub Releases are the source of truth for SIFO code, manifests, build history, and application bundles. SIFO is not submitted to or released through Flathub. The workflow currently downloads the upstream GNOME Platform/SDK as a Flatpak runtime/build dependency only; it does not obtain SIFO application source from Flathub.
