# FLOSS and GNU/Linux Engineering Policy

## Project commitment
SIFO is developed as free/libre and open-source software for GNU/Linux. The project own code is licensed under AGPL-3.0-or-later. No proprietary runtime, cloud account, hosted inference API, telemetry service or vendor SDK may be a mandatory dependency for core storage, orchestration or CPU inference.

## Dependency admission
- Record package name, version, source, license identifier and purpose in the dependency inventory/SBOM.
- Prefer OS-packaged and reproducibly installable upstream releases.
- Accept only licenses approved as FLOSS by the project; review compatibility with AGPL-3.0-or-later and distribution obligations.
- Reject proprietary, source-available-but-not-open-source, field-of-use restricted, non-commercial-only and undocumented-license dependencies from the core.
- Optional integrations must be isolated behind adapters and never required for the default local CPU path.
- Review license and security changes during dependency upgrades.

## Models, datasets and artifacts
The software license does not automatically relicense model weights, tokenizer files, datasets, firmware, GPU drivers or downloaded artifacts. Each artifact must carry its own provenance, immutable revision, checksum and license review. Do not describe a model as FLOSS solely because SIFO itself is FLOSS.

## GNU/Linux and user control
- GNU/Linux is the primary development, build, test and deployment environment.
- Debian-family distributions are the initial documented installation target.
- No systemd unit, boot service, login hook, desktop autostart, cron job, telemetry daemon or background updater is installed by default.
- Runtime lifecycle remains explicit and user-controlled.
- Core CPU inference and SQLite-Git storage must not require proprietary GPU drivers or a GPU.
- Vulkan is optional; prefer compatible open Mesa implementations where available.

## Architecture portability
The core must remain portable across x86-64, AArch64 and RISC-V 64-bit Linux. Architecture-specific code is isolated, feature-detected and tested against a portable CPU fallback. Never execute optional ISA instructions because the build host happens to support them.

## Release checklist
- [ ] Source and build scripts are published under the project license.
- [ ] Dependency license inventory and SBOM are attached.
- [ ] Model and dataset licenses are documented separately.
- [ ] No mandatory proprietary service, SDK, driver or telemetry.
- [ ] GNU/Linux clean-install and uninstall tested without systemd.
- [ ] x86-64 tests pass; AArch64 and RV64 qualification status is explicit.
- [ ] Checksums, provenance and reproducible build inputs are recorded.