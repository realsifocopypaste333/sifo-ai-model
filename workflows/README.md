# Workflows

Place declarative workflow definitions here. Definitions are versioned by Git; executions and runtime state are stored in SQLite.

Each workflow must declare an identifier, version, inputs, task graph, required tool permissions, timeouts, retry limits, and verification steps. Do not put secrets or machine-specific absolute paths in committed workflows.
