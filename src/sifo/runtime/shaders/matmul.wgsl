// SIFO OLMo matmul kernel (WGSL, compiled by wgpu to Vulkan SPIR-V).
// 16x16 shared workgroup tiles, bounds-safe loads, FP32 accumulation.
struct Params { m: u32, n: u32, k: u32, pad: u32 };
@group(0) @binding(0) var<storage, read> a: array<f32>;
@group(0) @binding(1) var<storage, read> b: array<f32>;
@group(0) @binding(2) var<storage, read_write> c: array<f32>;
@group(0) @binding(3) var<uniform> p: Params;
var<workgroup> tile_a: array<f32, 256>;
var<workgroup> tile_b: array<f32, 256>;
@compute @workgroup_size(16, 16, 1)
fn main(@builtin(workgroup_id) group: vec3<u32>, @builtin(local_invocation_id) local: vec3<u32>) {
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
    if (row < p.m && col < p.n) { c[row * p.n + col] = sum; }
}
