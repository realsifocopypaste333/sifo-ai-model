from __future__ import annotations

import numpy as np
import pytest

from sifo.runtime.device_tensor import (
    DeviceTensor,
    DeviceTensorError,
    DeviceTensorFactory,
)


class FakeBuffer:
    def __init__(self, size, usage, label):
        self.size = size
        self.usage = usage
        self.label = label
        self.destroyed = False

    def destroy(self):
        self.destroyed = True


class FakeDevice:
    def create_buffer(self, *, size, usage, label):
        return FakeBuffer(size, usage, label)


class FakeQueue:
    def __init__(self):
        self.data = {}

    def write_buffer(self, buffer, offset, data):
        self.data[buffer] = bytes(data)

    def read_buffer(self, buffer, offset, size):
        return self.data[buffer][offset:offset + size]


class FakeUsage:
    STORAGE = 1
    COPY_SRC = 2
    COPY_DST = 4


class FakeWgpu:
    BufferUsage = FakeUsage


def test_device_tensor_upload_and_explicit_readback_roundtrip():
    device, queue = FakeDevice(), FakeQueue()
    factory = DeviceTensorFactory(device, queue, FakeWgpu)
    source = np.arange(24, dtype=np.float32).reshape(3, 8)
    tensor = factory.upload(source, label="roundtrip")

    assert tensor.shape == (3, 8)
    assert tensor.dtype == np.dtype(np.float32)
    assert tensor.nbytes == source.nbytes
    np.testing.assert_array_equal(factory.readback(tensor), source)

    tensor.close()
    assert tensor.closed
    assert tensor.buffer.destroyed
    with pytest.raises(DeviceTensorError, match="closed"):
        factory.readback(tensor)


def test_device_tensor_rejects_wrong_device_and_invalid_metadata():
    device = FakeDevice()
    buffer = device.create_buffer(size=16, usage=7, label="test")
    tensor = DeviceTensor(buffer, (4,), np.dtype(np.float32), 16, id(device))

    with pytest.raises(DeviceTensorError, match="different Vulkan device"):
        tensor.require_device(FakeDevice())
    with pytest.raises(DeviceTensorError, match="byte length mismatch"):
        DeviceTensor(buffer, (8,), np.dtype(np.float32), 16, id(device))
    with pytest.raises(DeviceTensorError, match="dimensions"):
        DeviceTensor(buffer, (0,), np.dtype(np.float32), 0, id(device))


def test_factory_rejects_upload_after_close():
    factory = DeviceTensorFactory(FakeDevice(), FakeQueue(), FakeWgpu)
    factory.close()
    with pytest.raises(DeviceTensorError, match="closed"):
        factory.upload(np.ones((2,), dtype=np.float32))
