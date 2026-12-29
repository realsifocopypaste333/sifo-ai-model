# Installation and Operations

> **Mandatory inference backend policy:** If a physical GPU with a working Vulkan compute adapter is present, SIFO inference MUST use Vulkan. CPU is permitted for model inference only when no compatible physical Vulkan GPU is available. Low VRAM, cache admission failure, allocation failure, unsupported operators, benchmark results, or runtime errors are not reasons to silently switch model arithmetic to CPU: fail with a clear diagnostic instead. CPU may still perform SQLite/file I/O, bounded host-RAM staging, tokenization/control flow, and CPU-reference tests. A CPU-only execution path is a hardware-compatibility fallback, not a peer/default backend.

This page collects the operator-level information that does not belong in the introductory README.

## Installation environment

Documented target environments are 64-bit Debian 12 (Bookworm), Debian 13 (Trixie) and Debian Testing. Python 3.11 or newer is required.

The installer expects the normal user account to own the SIFO installation. It requires the usual Debian tools for Python virtual environments and downloads. When system packages are missing, install the required packages explicitly rather than running the SIFO installer as root.

Example Debian preparation:

~~~bash
sudo apt update
sudo apt install -y \
  git ca-certificates curl wget \
  python3 python3-venv python3-pip python3-dev \
  build-essential pkg-config
python3 --version
~~~

The version command should report Python 3.11 or newer.

## Release parts and disk-space preflight

SIFO's installer downloads the prebuilt SQLite model database from the project's GitHub Releases. It does not fetch the model checkpoint from Hugging Face during this installation path.

The release contains numbered 64 MiB parts named like:

`olmo3-1b-stage4-instruct.sqlite3.part-0000`

The exact release asset count and final database size can change between releases. The installer reads the current release metadata and does not rely on a guessed fixed total.

Before installing Python dependencies or downloading the model, it:

1. Reads the selected GitHub Release assets and exact byte sizes.
2. Checks that numbered parts are contiguous, beginning at `0000`.
3. Measures free space on the filesystem containing `~/.local/share/sifo`.
4. Accounts for remaining downloads, one full SQLite assembly workspace, a 2 GiB Python/temp reserve and a 10% safety margin (minimum 512 MiB).
5. Prints the release tag, part count, bytes and GiB, cached download bytes, remaining bytes, required workspace and actual free space.
6. Stops before dependency installation or model download if the filesystem does not have enough space.

For a fresh download with no cached parts, the estimate is approximately:

`2 × SQLite database size + 2 GiB + max(10% × 2 × SQLite database size, 512 MiB)`

This is an installation workspace estimate, not a published permanent storage requirement. After successful database integrity verification, the installer deletes the temporary downloaded parts. The assembled database remains in the SIFO data directory.

If an installation is interrupted, valid partial downloads are retained and can be resumed. If verification fails, the parts are retained for diagnosis rather than deleted.

## Installed paths and shortcuts

The default data home is:

`~/.local/share/sifo`

The default model database is:

`~/.local/share/sifo/models/olmo3-native.sqlite3`

The chat attachment database is created when the first file is uploaded:

`~/.local/share/sifo/attachments.sqlite3`

It is separate from the model tensor database and contains uploaded originals, metadata and extracted text.

The installer creates user-level command shortcuts under:

`~/.local/bin`

The environment may need that directory on PATH. The installer and its status output should be used as the source of truth for the actual paths on a given system.

## Service lifecycle

~~~bash
sifo-start
sifo-status
sifo-logs
sifo-logs --lines 200
sifo-stop
~~~

The default HTTP port is 11435 and the default bind address is 127.0.0.1.

Configuration examples:

~~~bash
SIFO_BACKEND=vulkan SIFO_PORT=11436 sifo-start
SIFO_START_TIMEOUT=180 sifo-start
~~~

Backend choices:
- `auto` (recommended default): use Vulkan whenever a compatible physical Vulkan GPU is available; use CPU only when no compatible Vulkan GPU exists. If a detected Vulkan GPU fails initialization, memory admission, or a required operator, stop with an error—do not fall back to CPU.
- `cpu`: hardware-compatibility mode only; allowed only when no compatible physical Vulkan GPU is available. It must be rejected if such a GPU is present.
- `vulkan`: require Vulkan and fail if no compatible adapter or required operator is available.

The startup wait defaults to 120 seconds. The bind address and port can be configured through the server's supported options/environment. Keep the service on localhost unless you have intentionally designed a secured remote-access setup.

## No automatic boot service
## Runtime environment settings

The installed service helpers read these variables when starting or checking SIFO:

| Variable | Default | Meaning |
|---|---|---|
| SIFO_HOST | 127.0.0.1 | HTTP bind address |
| SIFO_PORT | 11435 | HTTP port |
| SIFO_BACKEND | vulkan | auto (Vulkan-first; CPU only without compatible Vulkan GPU), cpu (no-GPU only), or vulkan |
| SIFO_START_TIMEOUT | 120 | Positive integer seconds to wait for HTTP readiness |
| SIFO_REQUIRE_VULKAN | 0 | Installer preflight only; set to 1 to make a failed hardware Vulkan probe fatal |

~~~bash
SIFO_PORT=11436 sifo-start
SIFO_REQUIRE_VULKAN=1 ./install.sh
~~~

The service binds to loopback by default. Do not bind it to an externally reachable interface without deliberate authentication, firewall, TLS, or protected reverse-proxy configuration. Stop the old process before changing backend or port. A compatible physical Vulkan GPU makes Vulkan mandatory; CPU mode is rejected on such systems.

Browser preferences are documented in [Settings and Configuration](20-Settings-and-Configuration.md). These variables control service launch, not browser preferences.


The installer starts SIFO once after a successful installation. It does not create or enable systemd units, cron jobs, desktop autostart entries, login hooks or boot-start tasks. Use `sifo-start` when you want to run it later and `sifo-stop` when finished.

## Uninstall behaviour

~~~bash
./uninstall.sh
~~~

Default uninstall removes the virtual environment, command shortcuts, logs and runtime state while preserving both the SQLite model database and uploaded chat attachments. The attachment database remains at `~/.local/share/sifo/attachments.sqlite3` (or the configured `$SIFO_HOME/attachments.sqlite3`).

~~~bash
./uninstall.sh --purge
~~~

The `--purge` option is destructive: it removes the SIFO model database, attachment database, uploaded files and all other SIFO data. It requires explicit confirmation. It does not uninstall Ollama, modify system Vulkan drivers or remove unrelated files.

## Data directory

The packaged installer and installed service helper currently use:

~~~text
~/.local/share/sifo
~~~

The Python CLI derives its default data home from SIFO_HOME, but the installed sifo-start helper passes the installer's default directory explicitly. Exporting a different SIFO_HOME alone therefore does not relocate an installed packaged service or its model database. Do not move the directory manually without coordinating the launcher, model database path, PID/log paths, and permissions.

Some direct CLI commands accept an explicit database path. Check the command help before using a custom path, and keep service and database paths consistent.

For system boundaries and model data ownership, see [Model Storage and Packages](04-Model-Storage-and-Packages.md) and [Security and Privacy](08-Security-and-Privacy.md).
