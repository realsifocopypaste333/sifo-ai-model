# Models, runtimes and GGUF model factory

## Model factory responsibilities

- Track source, author, revision, license and checksums.
- Inspect architecture, configuration, tokenizer and tensor metadata.
- Validate source checkpoint integrity.
- Select a converter compatible with that architecture.
- Apply supported quantization formats.
- Verify output metadata and tokenizer behavior.
- Run inference smoke tests and task-quality evaluations.
- Measure memory, latency, throughput and disk footprint.
- Register immutable artifacts with provenance and rollback metadata.

## GGUF is conditional

GGUF is a model file format used by multiple inference tools. It does not guarantee that every architecture can be converted to GGUF or executed by a particular runtime. Conversion and inference compatibility must be verified for each architecture, tensor type, tokenizer and runtime version.

## Pipeline

```text
Source + license review
        |
Checkpoint / tokenizer inspection
        |
Architecture and converter compatibility
        |
Conversion (if supported)
        |
Quantization (if supported)
        |
Integrity + tokenizer + metadata validation
        |
Inference smoke test
        |
Quality + memory + latency benchmarks
        |
Model registry and reproducible release
```

## Quantization

Potential targets include F16/BF16 and supported integer quantization levels such as Q8, Q6, Q5 and Q4. Exact names, supported tensors and quality trade-offs depend on the converter/runtime. Never assume a requested quantization mode is supported.

## Runtime strategy

Define a backend interface and test a minimal supported backend before expanding. Candidate runtimes may include llama.cpp-based execution for compatible models and other runtime adapters where architecture support justifies them. Ollama can be an optional interoperability target, not a required service.

## Model metadata

Each registered model should record architecture, parameter count when known, tokenizer, source revision, format, quantization, context limits, runtime requirements, license, checksums, evaluation results and measured peak resource use.
