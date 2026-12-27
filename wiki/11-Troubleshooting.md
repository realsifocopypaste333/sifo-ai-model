# Troubleshooting

## The installer says there is not enough disk space

The installer measures the filesystem that contains `~/.local/share/sifo`, not just the directory where the repository was cloned.

It reserves space for remaining downloads, the assembled SQLite database, a 2 GiB Python/temp allowance and a safety margin. The parts and assembled database coexist temporarily, so peak install space can be substantially larger than the final database.

Check the target filesystem:

~~~bash
df -h "$HOME/.local/share"
df -B1 --output=avail "$HOME/.local/share" | tail -n 1
~~~

Free space on the actual install filesystem, then run `./install.sh` again.

## A previous download was interrupted

Run the installer again from the repository directory:

~~~bash
./install.sh
~~~

The downloader uses resumable partial files. Valid parts are reused; each part is checked against published size and SHA-256 metadata. Do not rename, edit or manually concatenate the numbered parts.

If verification fails, preserve the installer output and part directory for diagnosis.

## Python is too old or venv support is missing

Check:

~~~bash
python3 --version
~~~

The supported installer target requires Python 3.11 or newer. On Debian, install the appropriate Python venv and pip packages with apt, then retry the installer as your normal user.

## The browser did not open

The installer asks the desktop's default browser to open the local SIFO URL after successful model verification.

Open this address manually on the same computer:

`http://127.0.0.1:11435/`

A headless terminal has no graphical browser session, so the installer prints the URL instead. SIFO does not create a browser session on a different machine automatically.

## The web page cannot connect

Check process and HTTP readiness:

~~~bash
sifo-status
curl http://127.0.0.1:11435/api/version
~~~

If the service is stopped, run `sifo-start`. Inspect logs with `sifo-logs`. If another process is using the port, select a different SIFO port using the supported environment setting, for example:

~~~bash
SIFO_PORT=11436 sifo-start
~~~

Use the matching local URL with the chosen port.

## Vulkan is unavailable

SIFO's default backend mode is `auto`, which attempts Vulkan and can fall back to the CPU reference backend when Vulkan cannot initialize.

On Debian, the documented diagnostics are:

~~~bash
sudo apt install -y libvulkan1 mesa-vulkan-drivers vulkan-tools
vulkaninfo --summary
~~~

The correct driver depends on the GPU and system. Do not install a random driver package or replace a working GPU stack without checking the device and distribution documentation.

To force CPU mode:

~~~bash
SIFO_BACKEND=cpu sifo-start
~~~

To require Vulkan and fail if it is unavailable:

~~~bash
SIFO_BACKEND=vulkan sifo-start
~~~

Remember that current Vulkan acceleration covers dense matrix multiplication only; it is not full-GPU inference.

## Direct web or media search returns an error

Search requires outbound internet access. Check DNS, proxy/firewall rules and provider availability. External providers can rate-limit requests or change their interfaces.

SIFO intentionally surfaces provider failures instead of silently replacing a failed search with model-generated links. Retry later or open the provider/source directly.

## A website will not open inside the chat

Some sites refuse embedded display, require authentication, rely on JavaScript unavailable in the preview, or set restrictive frame policies. Use the original source link in a normal browser. SIFO does not bypass these restrictions.

## I am removing SIFO — will my model be deleted?

The default `./uninstall.sh` preserves the SQLite model database. The destructive `./uninstall.sh --purge` option removes the SIFO data directory and model database after confirmation. Do not use the purge option unless that deletion is intentional.

## What to include in a bug report

Include:
- the branch and commit, if known;
- Linux distribution and version;
- Python version;
- the exact command or user action;
- relevant terminal/log output;
- whether the failure is repeatable.

Remove tokens, passwords, private keys and personal data before sharing logs. See the repository [Security Policy](../SECURITY.md).
