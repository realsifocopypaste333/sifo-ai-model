# SIFO Native Runtime Primitives

This directory contains clean-room C++17 primitives for SIFO's bounded runtime.
They are inspired by general systems-engineering requirements found in mature
real-time engines; they are not copied id Tech 4 source files.

- `sifo_runtime::ResourceBudget`: RAII reservations and high-water accounting
  for bounded host/device staging memory. Vulkan allocations must retain the
  reservation until the corresponding completion fence signals.
- `sifo_runtime::TaskScheduler`: fixed worker count, bounded queue,
  back-pressure, graceful draining shutdown, and exception delivery through
  futures.

These primitives do not yet allocate tensors, access SQLite, issue Vulkan
commands, or execute model inference. They are the first native building
blocks to integrate behind SIFO's existing orchestration and storage APIs.

## Standalone test

```sh
c++ -std=c++17 -O2 -Wall -Wextra -Werror -pthread \
  -I native native/tests/runtime_primitives_test.cpp -o /tmp/sifo-runtime-test
/tmp/sifo-runtime-test
```
