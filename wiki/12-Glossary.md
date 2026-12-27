# Glossary

| Term | Meaning |
|---|---|
| **SIFO** | The local-first AI platform documented in this repository. |
| **Local-first inference** | Model computation is performed by a service running on the user's own machine rather than requiring a remote AI API. |
| **OLMo 3 1B Stage 4 Instruct** | The selected model checkpoint for the current native SIFO branch. |
| **Checkpoint** | A collection of pretrained model weights and supporting configuration/tokenizer assets. |
| **Safetensors** | A tensor file format used as an input source when importing the selected checkpoint. |
| **SQLite model store** | The database that contains indexed tensor data, metadata and model assets for SIFO's runtime. |
| **Tensor** | A multi-dimensional array of model weights or intermediate numerical data. |
| **Tensor chunk** | A bounded, independently addressable piece of tensor data. |
| **Git orchestration** | The use of Git to version source code, manifests, schemas, policies and engineering changes. |
| **Native runtime** | SIFO's own model execution path; it is not a wrapper around the stock Ollama daemon. |
| **CPU reference backend** | The CPU execution path used as the reference implementation for native operations. |
| **Vulkan** | A graphics/compute API used by SIFO's experimental GPU compute backend. Current acceleration is limited to dense matrix multiplication. |
| **KV cache** | Key/value attention state retained during autoregressive text generation. It consumes memory separately from model weights. |
| **Context window** | The amount of input and generated-token history the model can consider for a request, subject to runtime and memory limits. |
| **Direct search** | A request routed to an external web or media provider instead of being sent to the AI model as a normal prompt. |
| **DDGS** | A metasearch library used for web/news lookup and discovery across available search backends. |
| **Media cache** | Temporary local storage for image/video/audio search assets and related metadata. It is separate from the SQLite model database. |
| **.sifomodel** | SIFO's portable model package directory format, containing a manifest, SQLite tensor shard(s) and integrity data. |
| **Ollama-compatible client** | An application or CLI that can speak an Ollama-style HTTP protocol. In this setup it connects to SIFO's server; it does not make the stock Ollama daemon execute SIFO tensors. |
| **Protocol compatibility** | Compatibility at the HTTP request/response boundary. It does not imply identical internals or support for every endpoint. |
| **Model adapter** | A versioned implementation that maps a model architecture and task to SIFO's import and execution contracts. |
| **Model Council** | A proposed future component for selecting among installed SIFO-managed models according to task and resource policies. |
| **Skill/plugin** | A proposed versioned package that extends SIFO with a declared capability, permissions and execution contract. |
| **Production-qualified** | A maturity level that requires evidence for correctness, performance, memory, security, recovery and deployment—not merely a successful demo. |
