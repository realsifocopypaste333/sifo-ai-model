# Security policy

SIFO AI Model is in its architecture/planning stage. Security controls described here are requirements, not a claim that an implementation already exists.

## Reporting

Please do not publish exploitable vulnerability details in a public issue. Use GitHub's private vulnerability reporting feature if enabled for this repository. Otherwise contact the maintainers through a private channel listed in the repository profile.

## Security requirements

- Skills and tools must declare permissions and run with least privilege.
- Shell, filesystem and network access must be denied by default and explicitly granted.
- Untrusted model output must never be treated as trusted commands or policy.
- Validate API inputs, paths, archive extraction and model metadata.
- Verify checksums and provenance for downloaded artifacts.
- Protect secrets; never commit API keys, tokens, credentials or private datasets.
- Provide audit logs without recording secrets or unnecessary personal data.
- Apply dependency and vulnerability scanning.
- Define backup, restore, rollback and model artifact integrity procedures.
- Use resource limits and timeouts for external tools and inference requests.

Report the affected version/revision, impact, reproduction steps and any mitigations, while avoiding public disclosure of exploit details.
