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

## Install a GitHub-built bundle

Download `sifo-ai.flatpak` from the corresponding GitHub Release, then:

```bash
flatpak install --user ./sifo-ai.flatpak
```

Flatpak must also have access to the matching `org.gnome.Platform//50` runtime. The install command can obtain that runtime from a configured remote.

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

## KDE Plasma and Linux application menu

After installing the Flatpak, KDE Plasma discovers the exported desktop entries automatically. Open the Application Launcher and search for **SIFO**. The menu provides three separate actions:

- **SIFO AI** — starts the native Vulkan service and opens the local Web Chat in the default browser. Keep its terminal window open while chatting.
- **SIFO AI Model Setup** — downloads and verifies the pinned OLMo 3 model on first use. This is a one-time setup unless the model database is removed.
- **SIFO AI Stop** — sends SIGTERM only to the SIFO server process recorded by this installation, then waits for it to exit. It does not stop unrelated Python or AI processes.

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
