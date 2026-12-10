# Security Policy

## Defaults
- No shell execution by default.
- No destructive filesystem or Git operation without explicit approval.
- Tool adapters must declare permissions, validate arguments, enforce timeouts, and record audit events.
- Secrets and credentials stay outside the repository.
- Ollama inspection is read-only; SIFO must not install, rebuild, restart, or rewrite Ollama/Vulkan settings automatically.

## Reporting
Report vulnerabilities privately to the repository owner. Include affected version, impact, and a minimal reproduction. Do not publish secrets or personal data in issues.
