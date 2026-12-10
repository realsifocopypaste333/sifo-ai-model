# Contributing

Thank you for helping build SIFO AI Model.

## Before implementation

1. Read the project vision and architecture documents.
2. Check the roadmap and existing design decisions.
3. Prefer a small, testable change over a broad rewrite.
4. Discuss major architecture, storage, API or license changes in an issue before implementation.

## Engineering requirements

- Keep the core independent of any single model vendor or runtime.
- Prefer FLOSS dependencies and record exact licenses.
- Use type hints and clear interfaces for Python code.
- Add tests for behavior and failure paths.
- Avoid loading large optional dependencies at process startup.
- Do not load entire datasets into RAM unnecessarily.
- Measure memory and latency for performance-sensitive changes.
- Never claim a feature is implemented without executable tests.
- Do not execute installed skills with unrestricted host access.
- Preserve backward compatibility or document migrations explicitly.

## Pull requests

A pull request should explain the problem, design, alternatives, tests, resource impact, security impact and license/provenance impact. Include benchmark data for performance claims.

## Security

Do not disclose vulnerabilities publicly before coordinating through the process in SECURITY.md.
