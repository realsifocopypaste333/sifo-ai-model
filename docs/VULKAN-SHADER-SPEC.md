# Vulkan shader specification

Specification only: no production GLSL kernels or SPIR-V binaries are implemented yet.

Every kernel must declare bindings, scalar parameters, tensor layout/dtype, alignment, push constants, workgroup dimensions and required device features. Runtime dimensions and bounds checks are mandatory. Check dispatch dimensions against queried device limits.

Initial operator contracts: matmul A[M,K] x B[K,N] -> C[M,N]; residual/add with explicit broadcast rules; normalization with exact checkpoint epsilon; attention with positions, causal mask, KV layout, head mapping and context bounds.

Query device features/extensions and support capability-based paths. Compile GLSL reproducibly to SPIR-V, record compiler version/source hash, validate SPIR-V, and compare against CPU reference. Never assume device 0, queue family 0, or optional features.
