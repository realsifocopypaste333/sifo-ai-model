# GNU/Linux and RISC-V Platform Support

## Policy
SIFO is GNU/Linux-first, FLOSS-first and CPU-first. The portable Python runtime and SQLite-Git storage remain the common baseline. Architecture-specific optimizations are optional capabilities, never prerequisites for correctness.

## Architecture targets
| Target | Policy | Validation currently present |
|---|---|---|
| x86-64 GNU/Linux | First-class target | Existing Ubuntu x86-64 CI |
| AArch64 GNU/Linux | First-class target | Not yet native CI-qualified |
| RISC-V 64-bit GNU/Linux (RV64) | First-class target | CI cross-compiles an RV64GC/LP64D ABI probe; native device qualification remains outstanding |
| Other Linux targets | Portable fallback where dependencies support them | Per-platform validation required |

A successful cross-compile does not prove native execution support. A release must not claim full RISC-V qualification until the complete test suite and a real inference smoke test pass on a documented RV64 Linux device.

## RISC-V execution contract
- Keep the scalar CPU path portable and independent of RVV.
- Treat RVV as optional acceleration, not a baseline ISA.
- Detect reported ISA information conservatively; missing procfs must not block startup.
- Build native extensions with the target actual ABI and ISA flags.
- Use rv64gc/lp64d only as a CI cross-compilation probe, not a universal hardware requirement.
- Validate rv64imac, RVV profiles and vendor extensions separately on real hardware.
- Vulkan is optional and depends on an available open driver/ICD and compatible GPU.
- SQLite formats, tensor serialization and Git history must remain architecture-neutral. Validate binary tensor codecs on actual target hardware before release.

## Runtime diagnostics
The sifo doctor command reports normalized machine architecture, word size, available RISC-V ISA string and conservatively detected vector extension information. Diagnostics do not enable unsupported instructions or alter dispatch.

## Qualification gates
1. Native build and installation on a real RV64 GNU/Linux distribution.
2. SQLite-Git registration, transaction, crash-recovery and integrity tests.
3. Full Python unit suite on RV64, including tensor serialization tests.
4. CPU inference parity against the same pinned checkpoint and reference, with documented numerical tolerances.
5. Memory, throughput, storage bandwidth and thermal measurements on named hardware.
6. Optional RVV and Vulkan acceleration tested independently against portable CPU.
7. Publish board/SoC, kernel, libc, compiler, Python, ISA, dependencies and benchmarks.

Until these gates pass, RISC-V is an explicit engineering target with an initial cross-toolchain check, not a claim of fully qualified native support.