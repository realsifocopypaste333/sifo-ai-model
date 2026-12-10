"""Real Vulkan compute matmul through wgpu-native's Vulkan backend.

The adapter performs real GPU buffer uploads, compute dispatch and readback.
It accelerates matrix products; attention softmax, RoPE and KV-cache bookkeeping
remain on the host. It never installs or configures the system Vulkan stack.
"""
from __future__ import annotations

import os

# Select Vulkan for this process only; no system or user configuration is changed.
os.environ.setdefault("WGPU_BACKEND_TYPE", "Vulkan")

import numpy as np


class VulkanBackendError(RuntimeError):
    """Vulkan adapter/device/dispatch failure."""


class VulkanComputeBackend:
    def __init__(self, *, force_fallback_adapter: bool = False):
        try:
            import wgpu
        except ImportError as exc:
            raise VulkanBackendError(
                "Vulkan backend requires the optional 'wgpu' package; install sifo-ai-model[vulkan]"
            ) from exc
        self.wgpu = wgpu
        try:
            self.adapter = wgpu.gpu.request_adapter_sync(
                power_preference="low-power",
                force_fallback_adapter=force_fallback_adapter,
            )
            if self.adapter is None:
                raise VulkanBackendError("no Vulkan adapter was returned")
            self.device = self.adapter.request_device_sync()
            self.queue = self.device.queue
            self.adapter_info = dict(self.adapter.info)
            self._pipeline = self._create_pipeline()
        except VulkanBackendError:
            raise
        except Exception as exc:
            raise VulkanBackendError(f"Vulkan initialization failed: {exc}") from exc

    def _create_pipeline(self):
        wgpu = self.wgpu
        shader_source = _MATMUL_WGSL
        module = self.device.create_shader_module(code=shader_source)
        layout = self.device.create_bind_group_layout(entries=[
            {"binding": 0, "visibility": wgpu.ShaderStage.COMPUTE,
             "buffer": {"type": "read-only-storage"}},
            {"binding": 1, "visibility": wgpu.ShaderStage.COMPUTE,
             "buffer": {"type": "read-only-storage"}},
            {"binding": 2, "visibility": wgpu.ShaderStage.COMPUTE,
             "buffer": {"type": "storage"}},
            {"binding": 3, "visibility": wgpu.ShaderStage.COMPUTE,
             "buffer": {"type": "uniform"}},
        ])
        pipeline_layout = self.device.create_pipeline_layout(bind_group_layouts=[layout])
        pipeline = self.device.create_compute_pipeline(
            layout=pipeline_layout,
            compute={"module": module, "entry_point": "main"},
        )
        return layout, pipeline_layout, pipeline

    def matmul(self, left: np.ndarray, right: np.ndarray) -> np.ndarray:
        a = np.ascontiguousarray(left, dtype=np.float32)
        b = np.asarray(right)
        if a.ndim != 2 or b.ndim != 2 or a.shape[1] != b.shape[0]:
            raise ValueError(f"matmul shape mismatch: {a.shape} @ {b.shape}")
        m, k = a.shape
        _, n = b.shape
        if not m or not n or not k:
            return np.zeros((m, n), dtype=np.float32)
        # Keep bound storage buffers below conservative per-binding limits.
        safe_binding_bytes = 32 * 1024 * 1024
        row_tile = max(1, min(m, safe_binding_bytes // max(4, k * 4)))
        output = np.empty((m, n), dtype=np.float32)
        for row_start in range(0, m, row_tile):
            row_end = min(m, row_start + row_tile)
            a_tile = np.ascontiguousarray(a[row_start:row_end])
            max_cols = max(1, safe_binding_bytes // max(4, k * 4))
            max_cols = min(max_cols, safe_binding_bytes // max(4, (row_end - row_start) * 4))
            for col_start in range(0, n, max_cols):
                col_end = min(n, col_start + max_cols)
                b_tile = np.ascontiguousarray(b[:, col_start:col_end], dtype=np.float32)
                output[row_start:row_end, col_start:col_end] = self._dispatch_tile(a_tile, b_tile)
        return output

    def _dispatch_tile(self, a: np.ndarray, b: np.ndarray) -> np.ndarray:
        m, k = a.shape
        _, n = b.shape
        wgpu = self.wgpu
        usage_in = wgpu.BufferUsage.STORAGE
        usage_out = wgpu.BufferUsage.STORAGE | wgpu.BufferUsage.COPY_SRC
        buffers = []
        try:
            ba = self.device.create_buffer_with_data(data=a, usage=usage_in)
            buffers.append(ba)
            bb = self.device.create_buffer_with_data(data=b, usage=usage_in)
            buffers.append(bb)
            bc = self.device.create_buffer(size=m * n * 4, usage=usage_out)
            buffers.append(bc)
            params = np.asarray([m, n, k, 0], dtype=np.uint32)
            bp = self.device.create_buffer_with_data(data=params, usage=wgpu.BufferUsage.UNIFORM)
            buffers.append(bp)
            bind_group = self.device.create_bind_group(
                layout=self._pipeline[0],
                entries=[
                    {"binding": 0, "resource": {"buffer": ba, "offset": 0, "size": a.nbytes}},
                    {"binding": 1, "resource": {"buffer": bb, "offset": 0, "size": b.nbytes}},
                    {"binding": 2, "resource": {"buffer": bc, "offset": 0, "size": m * n * 4}},
                    {"binding": 3, "resource": {"buffer": bp, "offset": 0, "size": 16}},
                ],
            )
            encoder = self.device.create_command_encoder()
            compute_pass = encoder.begin_compute_pass()
            compute_pass.set_pipeline(self._pipeline[2])
            compute_pass.set_bind_group(0, bind_group)
            compute_pass.dispatch_workgroups((n + 15) // 16, (m + 15) // 16, 1)
            compute_pass.end()
            self.queue.submit([encoder.finish()])
            raw = self.queue.read_buffer(bc, 0, m * n * 4)
            return np.frombuffer(raw, dtype=np.float32).reshape(m, n).copy()
        except Exception as exc:
            raise VulkanBackendError(f"Vulkan matmul dispatch failed for {m}x{k} @ {k}x{n}: {exc}") from exc
        finally:
            for buffer in buffers:
                try:
                    buffer.destroy()
                except Exception:
                    pass


_MATMUL_WGSL = r"""
struct Params { m: u32, n: u32, k: u32, pad: u32 };
@group(0) @binding(0) var<storage, read> a: array<f32>;
@group(0) @binding(1) var<storage, read> b: array<f32>;
@group(0) @binding(2) var<storage, read_write> c: array<f32>;
@group(0) @binding(3) var<uniform> p: Params;
var<workgroup> tile_a: array<f32, 256>;
var<workgroup> tile_b: array<f32, 256>;

@compute @workgroup_size(16, 16, 1)
fn main(
    @builtin(workgroup_id) group: vec3<u32>,
    @builtin(local_invocation_id) local: vec3<u32>
) {
    let row = group.y * 16u + local.y;
    let col = group.x * 16u + local.x;
    var sum = 0.0;
    let tiles = (p.k + 15u) / 16u;
    for (var t = 0u; t < tiles; t = t + 1u) {
        let ak = t * 16u + local.x;
        let bk = t * 16u + local.y;
        if (row < p.m && ak < p.k) { tile_a[local.y * 16u + local.x] = a[row * p.k + ak]; }
        else { tile_a[local.y * 16u + local.x] = 0.0; }
        if (bk < p.k && col < p.n) { tile_b[local.y * 16u + local.x] = b[bk * p.n + col]; }
        else { tile_b[local.y * 16u + local.x] = 0.0; }
        workgroupBarrier();
        for (var j = 0u; j < 16u; j = j + 1u) {
            sum = sum + tile_a[local.y * 16u + j] * tile_b[j * 16u + local.x];
        }
        workgroupBarrier();
    }
    if (row < p.m && col < p.n) {
        c[row * p.n + col] = sum;
    }
}
"""
