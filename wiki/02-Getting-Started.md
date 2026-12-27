# Getting Started

This guide is for a first local SIFO installation on a supported Linux desktop.

## Supported starting point

The current installer targets:

- 64-bit Debian-based Linux (Debian 12, Debian 13 or Debian Testing are the documented environments).
- Python 3.11 or newer.
- Git, curl and wget.
- A working internet connection for repository access and release downloads.
- Enough free disk space for the selected SQLite model release, temporary download parts, database assembly and Python installation.

There is no published, verified minimum RAM or VRAM specification for all end-user hardware. The installer checks disk space, but that is not a hardware performance guarantee.

## Install

Open a terminal and run:

~~~bash
git clone --branch sifo-native-ai-002 --single-branch \
  https://github.com/realsifocopypaste333/sifo-ai-model.git
cd sifo-ai-model
./install.sh
~~~

Run the installer as your normal desktop user. Do not run it with sudo.

The installer checks the selected release assets and free space on the filesystem that contains the SIFO data directory before it installs Python packages or downloads model parts. If there is not enough room, it stops and reports the shortfall.

The installer creates SIFO's private Python environment, downloads and verifies the model database parts, assembles the SQLite database and runs the model integrity check. If the download is interrupted, running `./install.sh` again resumes valid partial downloads. An existing model database is not automatically overwritten.

## Open SIFO

After successful verification, the installer starts SIFO and asks your desktop's default browser to open:

**http://127.0.0.1:11435/**

If no graphical desktop is available, the installer prints the URL instead. Open it manually from a browser on the same machine.

## Everyday commands

~~~bash
sifo-start
sifo-status
sifo-logs
sifo-stop
~~~

- `sifo-start` starts the local service and waits for the web interface to respond.
- `sifo-status` reports process, model database and HTTP readiness.
- `sifo-logs` follows the service log; press Ctrl+C to leave the viewer.
- `sifo-stop` stops the SIFO process recorded by its PID file.

The installer starts SIFO once after installation. It does not configure automatic startup at login or system boot.

## What to expect

- SIFO's local AI inference is served by the SIFO process on your computer.
- Web and media search features use external internet services and may not work when offline.
- Direct search results are separate entries; they are not silently inserted into the model's prompt.
- Search results and website content should still be checked at their original sources.

## Uninstall

From the cloned repository:

~~~bash
./uninstall.sh
~~~

The standard uninstall removes the SIFO virtual environment, shortcuts, logs and runtime state, but preserves the SQLite model database.

The destructive option removes model data too:

~~~bash
./uninstall.sh --purge
~~~

Use `--purge` only when you intentionally want to delete the SIFO data directory and its model database. Read [Installation and Operations](03-Installation-and-Operations.md) before doing so.

## Next steps

- Learn how the [architecture works](05-Inference-and-Architecture.md).
- Read the [security and privacy notes](08-Security-and-Privacy.md).
- See [Troubleshooting](11-Troubleshooting.md) if installation or startup fails.
