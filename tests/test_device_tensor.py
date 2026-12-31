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

    def on_submitted_work_done_sync(self):
        return None


class FakeUsage:
    STORAGE = 1
    COPY_SRC = 2
    COPY_DST = 4


class FakeQueueWithCompletion(FakeQueue):
    def on_submitted_work_done_sync(self):
        return None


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



def test_tensor_close_waits_for_submitted_queue_work_before_destroying_buffer():
    events = []

    class TrackingQueue(FakeQueue):
        def on_submitted_work_done_sync(self):
            events.append("queue-idle")

    class TrackingBuffer(FakeBuffer):
        def destroy(self):
            events.append("destroy")
            super().destroy()

    class TrackingDevice(FakeDevice):
        def create_buffer(self, *, size, usage, label):
            return TrackingBuffer(size, usage, label)

    factory = DeviceTensorFactory(TrackingDevice(), TrackingQueue(), FakeWgpu)
    tensor = factory.upload(np.ones((4,), dtype=np.float32))
    tensor.close()

    assert events == ["queue-idle", "destroy"]
    assert tensor.closed


def test_factory_close_waits_once_and_retires_all_outstanding_tensors():
    class TrackingQueue(FakeQueue):
        def __init__(self):
            super().__init__()
            self.waits = 0

        def on_submitted_work_done_sync(self):
            self.waits += 1

    queue = TrackingQueue()
    factory = DeviceTensorFactory(FakeDevice(), queue, FakeWgpu)
    first = factory.upload(np.ones((4,), dtype=np.float32))
    second = factory.upload(np.ones((8,), dtype=np.float32))

    factory.close()

    assert queue.waits == 1
    assert first.closed and second.closed
    assert first.buffer.destroyed and second.buffer.destroyed
    assert factory._live_tensors == {}
    with pytest.raises(DeviceTensorError, match="closed"):
        factory.upload(np.ones((1,), dtype=np.float32))


def test_tensor_close_fails_closed_when_queue_completion_cannot_be_proven():
    class UnsafeQueue(FakeQueue):
        on_submitted_work_done_sync = None

    factory = DeviceTensorFactory(FakeDevice(), UnsafeQueue(), FakeWgpu)
    tensor = factory.upload(np.ones((4,), dtype=np.float32))

    with pytest.raises(DeviceTensorError, match="refusing unsafe buffer retirement"):
        tensor.close()

    assert not tensor.closed
    assert not tensor.buffer.destroyed



def test_factory_close_releases_allocation_accounting_for_open_and_preclosed_tensors():
    allocated = []
    released = []

    def on_allocate(size):
        allocated.append(size)

    def on_release(size):
        released.append(size)

    factory = DeviceTensorFactory(
        FakeDevice(), FakeQueue(), FakeWgpu,
        on_allocate=on_allocate, on_release=on_release,
    )
    first = factory.upload(np.ones((4,), dtype=np.float32))
    second = factory.upload(np.ones((8,), dtype=np.float32))
    first.close()
    assert sum(allocated) - sum(released) == second.nbytes

    factory.close()
    assert sum(allocated) == sum(released)
    assert first.closed and second.closed


def test_repeated_tensor_lifecycles_and_exception_cleanup_return_accounting_to_baseline():
    allocated = 0
    released = 0
    queue_waits = 0

    def on_allocate(size):
        nonlocal allocated
        allocated += size

    def on_release(size):
        nonlocal released
        released += size

    class TrackingQueue(FakeQueue):
        def on_submitted_work_done_sync(self):
            nonlocal queue_waits
            queue_waits += 1

    factory = DeviceTensorFactory(
        FakeDevice(), TrackingQueue(), FakeWgpu,
        on_allocate=on_allocate, on_release=on_release,
    )

    for iteration in range(25):
        tensor = factory.upload(np.full((iteration + 1, 4), iteration, dtype=np.float32))
        assert allocated - released == tensor.nbytes
        try:
            if iteration % 3 == 0:
                raise RuntimeError("simulated request cancellation")
        except RuntimeError:
            pass
        finally:
            tensor.close()
        assert tensor.closed
        assert tensor.buffer.destroyed
        assert allocated == released

    assert allocated == released
    assert queue_waits == 25
    factory.close()
    assert allocated == released

def test_concurrent_tensor_close_destroys_buffer_and_releases_budget_once():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Lock

    allocated = []
    released = []
    destroy_calls = []
    queue_waits = []
    counter_lock = Lock()

    class CountingBuffer(FakeBuffer):
        def destroy(self):
            with counter_lock:
                destroy_calls.append(1)
            super().destroy()

    class CountingDevice(FakeDevice):
        def create_buffer(self, *, size, usage, label):
            return CountingBuffer(size, usage, label)

    class CountingQueue(FakeQueue):
        def on_submitted_work_done_sync(self):
            with counter_lock:
                queue_waits.append(1)

    factory = DeviceTensorFactory(
        CountingDevice(), CountingQueue(), FakeWgpu,
        on_allocate=allocated.append, on_release=released.append,
    )
    tensor = factory.upload(np.ones((32,), dtype=np.float32))

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda _: tensor.close(), range(32)))

    assert tensor.closed
    assert destroy_calls == [1]
    assert queue_waits == [1]
    assert allocated == released == [tensor.nbytes]

def test_factory_close_cannot_miss_tensor_being_registered_during_allocation():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    entered_create = Event()
    allow_create = Event()

    class PausingDevice(FakeDevice):
        def create_buffer(self, *, size, usage, label):
            entered_create.set()
            assert allow_create.wait(timeout=5)
            return super().create_buffer(size=size, usage=usage, label=label)

    factory = DeviceTensorFactory(PausingDevice(), FakeQueue(), FakeWgpu)
    with ThreadPoolExecutor(max_workers=2) as pool:
        upload_future = pool.submit(
            factory.upload, np.ones((8,), dtype=np.float32)
        )
        assert entered_create.wait(timeout=5)
        close_future = pool.submit(factory.close)
        allow_create.set()
        tensor = upload_future.result(timeout=5)
        close_future.result(timeout=5)

    assert tensor.closed
    assert tensor.buffer.destroyed
    assert factory._live_tensors == {}



def test_factory_close_waits_for_upload_queue_write_to_finish():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    import time

    write_entered = Event()
    allow_write = Event()
    close_started = Event()

    class BlockingWriteQueue(FakeQueue):
        def write_buffer(self, buffer, offset, data):
            write_entered.set()
            assert allow_write.wait(timeout=5)
            return super().write_buffer(buffer, offset, data)

    factory = DeviceTensorFactory(FakeDevice(), BlockingWriteQueue(), FakeWgpu)

    def close_factory():
        close_started.set()
        factory.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        upload_future = pool.submit(
            factory.upload, np.ones((8,), dtype=np.float32)
        )
        assert write_entered.wait(timeout=5)
        close_future = pool.submit(close_factory)
        assert close_started.wait(timeout=5)
        deadline = time.monotonic() + 5
        while not factory._closing and time.monotonic() < deadline:
            time.sleep(0.001)
        assert factory._closing, "factory shutdown did not close upload admission"
        assert not upload_future.done(), "shutdown did not wait for the in-flight write"
        allow_write.set()
        tensor = upload_future.result(timeout=5)
        close_future.result(timeout=5)

    assert tensor.closed
    assert tensor.buffer.destroyed
    assert factory._live_tensors == {}


def test_concurrent_tensor_close_and_factory_shutdown_do_not_deadlock():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    factory = DeviceTensorFactory(FakeDevice(), FakeQueue(), FakeWgpu)
    tensor = factory.upload(np.ones((16,), dtype=np.float32))
    start = Barrier(2)

    def close_tensor():
        start.wait(timeout=5)
        tensor.close()

    def close_factory():
        start.wait(timeout=5)
        factory.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(close_tensor)
        second = pool.submit(close_factory)
        first.result(timeout=5)
        second.result(timeout=5)

    assert tensor.closed
    assert tensor.buffer.destroyed
    assert factory._live_tensors == {}

def test_readback_and_tensor_close_serialize_buffer_lifetime():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    read_entered = Event()
    allow_read = Event()
    close_started = Event()

    class BlockingReadQueue(FakeQueue):
        def read_buffer(self, buffer, offset, size):
            read_entered.set()
            assert allow_read.wait(timeout=5)
            return super().read_buffer(buffer, offset, size)

    class TrackingBuffer(FakeBuffer):
        def destroy(self):
            assert allow_read.is_set(), "buffer destroyed while readback was in flight"
            super().destroy()

    class TrackingDevice(FakeDevice):
        def create_buffer(self, *, size, usage, label):
            return TrackingBuffer(size, usage, label)

    queue = BlockingReadQueue()
    factory = DeviceTensorFactory(TrackingDevice(), queue, FakeWgpu)
    source = np.arange(8, dtype=np.float32)
    tensor = factory.upload(source)

    def close_tensor():
        close_started.set()
        tensor.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        read_future = pool.submit(factory.readback, tensor)
        assert read_entered.wait(timeout=5)
        close_future = pool.submit(close_tensor)
        assert close_started.wait(timeout=5)
        assert not tensor.buffer.destroyed
        allow_read.set()
        np.testing.assert_array_equal(read_future.result(timeout=5), source)
        close_future.result(timeout=5)

    assert tensor.closed
    assert tensor.buffer.destroyed



def test_tensor_release_callback_runs_after_lifecycle_lock_is_released():
    from threading import Event, Thread

    callback_lock_acquired = Event()
    callback_returned_unlocked = []

    buffer = FakeBuffer(16, 0, "callback-lock")
    tensor = DeviceTensor(
        buffer, (4,), np.dtype(np.float32), 16, id(FakeDevice())
    )

    def release(_nbytes):
        def acquire_lifecycle_lock():
            with tensor._lifecycle_lock:
                callback_lock_acquired.set()

        worker = Thread(target=acquire_lifecycle_lock)
        worker.start()
        worker.join(timeout=1)
        callback_returned_unlocked.append(callback_lock_acquired.is_set())
        worker.join(timeout=2)

    tensor._on_close = release
    tensor.close()

    assert callback_returned_unlocked == [True]
    assert callback_lock_acquired.is_set()
    assert tensor.closed
    assert buffer.destroyed


def test_backend_submission_lease_prevents_close_until_command_is_submitted():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from types import SimpleNamespace

    from sifo.runtime.vulkan_backend import VulkanComputeBackend

    device = FakeDevice()
    tensor = DeviceTensor(
        FakeBuffer(16, 0, "submission-lease"),
        (4,), np.dtype(np.float32), 16, id(device),
    )
    backend = SimpleNamespace(device=device)
    lease_entered = Event()
    allow_submit = Event()
    close_finished = Event()

    def submit_using_tensor():
        with VulkanComputeBackend._hold_device_tensor_lifetimes(backend, (tensor,)):
            lease_entered.set()
            assert allow_submit.wait(timeout=5)
            # The command would be submitted here while the allocation is leased.

    def close_tensor():
        tensor.close()
        close_finished.set()

    with ThreadPoolExecutor(max_workers=2) as pool:
        submit_future = pool.submit(submit_using_tensor)
        assert lease_entered.wait(timeout=5)
        close_future = pool.submit(close_tensor)
        assert not close_finished.wait(timeout=0.1)
        allow_submit.set()
        submit_future.result(timeout=5)
        close_future.result(timeout=5)

    assert close_finished.is_set()
    assert tensor.closed
    assert tensor.buffer.destroyed


def test_factory_enforces_shared_device_budget_and_releases_reservation_on_close():
    from collections import OrderedDict
    from threading import RLock
    from types import MethodType, SimpleNamespace

    from sifo.runtime.vulkan_backend import VulkanBackendError, VulkanComputeBackend

    class CountingDevice(FakeDevice):
        def __init__(self):
            self.created = 0

        def create_buffer(self, *, size, usage, label):
            self.created += 1
            return super().create_buffer(size=size, usage=usage, label=label)

    device = CountingDevice()
    budget = SimpleNamespace(
        _lock=RLock(),
        device_allocation_limit_bytes=16,
        _weight_cache_bytes=0,
        _resident_tensor_bytes=0,
        _scratch_buffers={},
        _weight_cache=OrderedDict(),
        _stats={"weight_cache_evictions": 0, "device_budget_evictions": 0,
                "peak_device_buffer_bytes": 0},
    )
    budget._device_buffer_bytes = lambda: (
        budget._weight_cache_bytes + budget._resident_tensor_bytes
        + sum(size for _, size in budget._scratch_buffers.values())
    )
    budget._make_device_room = MethodType(VulkanComputeBackend._make_device_room, budget)
    budget._record_device_high_water = MethodType(
        VulkanComputeBackend._record_device_high_water, budget
    )
    reserve = MethodType(VulkanComputeBackend._reserve_device_tensor, budget)
    release = MethodType(VulkanComputeBackend._release_device_tensor, budget)

    factory = DeviceTensorFactory(device, FakeQueueWithCompletion(), FakeWgpu,
                                  on_allocate=reserve, on_release=release)
    tensor = factory.empty((4,), np.float32, label="budget-boundary")
    assert budget._resident_tensor_bytes == 16
    assert budget._stats["peak_device_buffer_bytes"] == 16

    with pytest.raises(VulkanBackendError, match="exceeds the guarded device-buffer budget"):
        factory.empty((1,), np.float32, label="over-budget")

    assert device.created == 1
    assert budget._resident_tensor_bytes == 16
    tensor.close()
    assert budget._resident_tensor_bytes == 0
    factory.close()


def test_factory_accounts_four_byte_aligned_physical_buffer_size():
    allocated = []
    released = []
    factory = DeviceTensorFactory(
        FakeDevice(), FakeQueue(), FakeWgpu,
        on_allocate=allocated.append, on_release=released.append,
    )

    tensor = factory.empty((1,), np.uint8, label="padded-byte-tensor")

    assert tensor.nbytes == 1
    assert tensor.buffer.size == 4
    assert allocated == [4]
    tensor.close()
    assert released == [4]
    factory.close()


def test_factory_shutdown_waits_for_inflight_upload_before_queue_idle_proof():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    write_entered = Event()
    allow_write = Event()
    write_finished = Event()
    queue_waited = Event()

    class BlockingWriteQueue(FakeQueue):
        def write_buffer(self, buffer, offset, data):
            write_entered.set()
            assert allow_write.wait(timeout=5)
            super().write_buffer(buffer, offset, data)
            write_finished.set()

        def on_submitted_work_done_sync(self):
            assert write_finished.is_set(), "queue wait happened before in-flight upload completed"
            queue_waited.set()

    queue = BlockingWriteQueue()
    factory = DeviceTensorFactory(FakeDevice(), queue, FakeWgpu)

    with ThreadPoolExecutor(max_workers=2) as pool:
        upload_future = pool.submit(factory.upload, np.arange(4, dtype=np.float32))
        assert write_entered.wait(timeout=5)
        close_future = pool.submit(factory.close)
        assert not queue_waited.wait(timeout=0.1)
        allow_write.set()
        tensor = upload_future.result(timeout=5)
        close_future.result(timeout=5)

    assert queue_waited.is_set()
    assert tensor.closed
    assert tensor.buffer.destroyed


def test_factory_budget_callback_runs_without_factory_lock():
    from threading import Event, Thread

    factory_holder = {}
    lock_acquired = Event()

    def reserve(_nbytes):
        factory = factory_holder["factory"]

        def acquire_factory_lock():
            with factory._lock:
                lock_acquired.set()

        worker = Thread(target=acquire_factory_lock)
        worker.start()
        worker.join(timeout=2)
        assert not worker.is_alive(), "budget callback ran while factory lock was held"
        assert lock_acquired.is_set()

    factory = DeviceTensorFactory(
        FakeDevice(), FakeQueue(), FakeWgpu, on_allocate=reserve,
    )
    factory_holder["factory"] = factory
    tensor = factory.empty((4,), np.float32, label="lock-order-check")

    assert lock_acquired.is_set()
    tensor.close()
    factory.close()


def test_factory_destroys_partial_buffer_and_releases_budget_when_tensor_wrap_fails(monkeypatch):
    import sifo.runtime.device_tensor as device_tensor_module

    class TrackingDevice(FakeDevice):
        def __init__(self):
            self.buffer = None

        def create_buffer(self, *, size, usage, label):
            self.buffer = super().create_buffer(size=size, usage=usage, label=label)
            return self.buffer

    allocated = []
    released = []
    device = TrackingDevice()
    factory = DeviceTensorFactory(
        device, FakeQueue(), FakeWgpu,
        on_allocate=allocated.append, on_release=released.append,
    )

    def fail_tensor_wrap(*args, **kwargs):
        raise RuntimeError("tensor wrapper failed")

    monkeypatch.setattr(device_tensor_module, "DeviceTensor", fail_tensor_wrap)
    with pytest.raises(RuntimeError, match="tensor wrapper failed"):
        factory.empty((4,), np.float32)

    assert device.buffer.destroyed
    assert allocated == [16]
    assert released == [16]
    assert factory._live_tensors == {}
    factory.close()



def test_factory_close_waits_until_active_submission_lease_is_released():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from types import SimpleNamespace

    from sifo.runtime.vulkan_backend import VulkanComputeBackend

    events = []
    lease_entered = Event()
    allow_submit = Event()
    queue_wait_started = Event()

    class TrackingQueue(FakeQueue):
        def on_submitted_work_done_sync(self):
            queue_wait_started.set()
            events.append("queue-idle")

    class TrackingBuffer(FakeBuffer):
        def destroy(self):
            events.append("destroy")
            super().destroy()

    class TrackingDevice(FakeDevice):
        def create_buffer(self, *, size, usage, label):
            return TrackingBuffer(size, usage, label)

    queue = TrackingQueue()
    factory = DeviceTensorFactory(TrackingDevice(), queue, FakeWgpu)
    tensor = factory.upload(np.ones((8,), dtype=np.float32))
    backend = SimpleNamespace(device=factory.device)

    def submit_with_lease():
        with VulkanComputeBackend._hold_device_tensor_lifetimes(backend, (tensor,)):
            lease_entered.set()
            assert allow_submit.wait(timeout=5)
            events.append("submitted")

    with ThreadPoolExecutor(max_workers=2) as pool:
        submit_future = pool.submit(submit_with_lease)
        assert lease_entered.wait(timeout=5)
        close_future = pool.submit(factory.close)
        # Factory shutdown must wait for the active submission lease before
        # observing queue completion; it must not retire the buffer early.
        assert not queue_wait_started.wait(timeout=0.1)
        allow_submit.set()
        submit_future.result(timeout=5)
        close_future.result(timeout=5)

    assert events == ["submitted", "queue-idle", "destroy"]
    assert tensor.closed
    assert tensor.buffer.destroyed
    assert factory._live_tensors == {}



def test_factory_shutdown_runs_backend_release_callbacks_after_tensor_leases():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event, RLock

    backend_lock = RLock()
    queue_wait_started = Event()
    allow_queue_wait = Event()
    backend_lock_held = Event()
    tensor_lock_blocked = Event()
    callback_finished = Event()

    class PausingQueue(FakeQueue):
        def on_submitted_work_done_sync(self):
            queue_wait_started.set()
            assert allow_queue_wait.wait(timeout=5)

    def release(_size):
        with backend_lock:
            callback_finished.set()

    factory = DeviceTensorFactory(
        FakeDevice(), PausingQueue(), FakeWgpu,
        on_allocate=lambda _size: None,
        on_release=release,
    )
    tensor = factory.empty((4,), np.float32)

    def dispatch_lock_order():
        with backend_lock:
            backend_lock_held.set()
            # Mirror backend dispatch's backend-lock -> tensor-lease order.
            with tensor._lifecycle_lock:
                # Resident operator dispatch may allocate/register an output
                # while holding backend and tensor locks.
                with factory._lock:
                    tensor_lock_blocked.set()

    with ThreadPoolExecutor(max_workers=2) as pool:
        close_future = pool.submit(factory.close)
        assert queue_wait_started.wait(timeout=5)
        dispatch_future = pool.submit(dispatch_lock_order)
        assert backend_lock_held.wait(timeout=5)
        # Dispatch now owns backend_lock and is blocked on the tensor lease
        # held by shutdown. Releasing the queue wait must not make shutdown
        # call the backend accounting callback while still holding that lease.
        allow_queue_wait.set()
        close_future.result(timeout=5)
        dispatch_future.result(timeout=5)

    assert tensor.closed
    assert tensor.buffer.destroyed
    assert tensor_lock_blocked.is_set()
    assert callback_finished.is_set()



def test_factory_shutdown_releases_successfully_retired_tensors_when_one_destroy_fails():
    allocated = []
    released = []
    factory = DeviceTensorFactory(
        FakeDevice(), FakeQueue(), FakeWgpu,
        on_allocate=allocated.append, on_release=released.append,
    )
    first = factory.empty((4,), np.float32)
    failing = factory.empty((8,), np.float32)
    last = factory.empty((12,), np.float32)

    original_destroy = failing.buffer.destroy
    attempts = []

    def fail_once():
        attempts.append(1)
        if len(attempts) == 1:
            raise RuntimeError("injected buffer destroy failure")
        original_destroy()

    failing.buffer.destroy = fail_once

    with pytest.raises(RuntimeError, match="injected buffer destroy failure"):
        factory.close()

    assert first.closed and first.buffer.destroyed
    assert not failing.closed and not failing.buffer.destroyed
    assert last.closed and last.buffer.destroyed
    assert sorted(released) == sorted([allocated[0], allocated[2]])
    assert factory._live_tensors == {id(failing): failing}
    assert not factory._closed

    # A retry retires the remaining handle and releases its reservation once.
    factory.close()
    assert failing.closed and failing.buffer.destroyed
    assert sorted(released) == sorted(allocated)
    assert factory._live_tensors == {}
    assert factory._closed


def test_factory_shutdown_runs_all_release_callbacks_when_one_callback_raises():
    allocated = []
    released = []
    callback_attempts = []

    def release(size):
        callback_attempts.append(size)
        # Model an atomic allocator callback: a failed call has not committed.
        if len(callback_attempts) == 1:
            raise RuntimeError("injected accounting callback failure")
        released.append(size)

    factory = DeviceTensorFactory(
        FakeDevice(), FakeQueue(), FakeWgpu,
        on_allocate=allocated.append, on_release=release,
    )
    tensors = [factory.empty((4,), np.float32) for _ in range(3)]

    with pytest.raises(RuntimeError, match="injected accounting callback failure"):
        factory.close()

    assert all(tensor.closed and tensor.buffer.destroyed for tensor in tensors)
    assert len(callback_attempts) == 3
    assert len(factory._live_tensors) == 1
    assert not factory._closed
    assert sum(allocated) - sum(released) == next(
        tensor.nbytes for tensor in tensors if id(tensor) in factory._live_tensors
    )

    # The failed callback remains attached to its already-destroyed tensor.
    # Retrying shutdown releases that reservation exactly once.
    factory.close()
    assert len(callback_attempts) == 4
    assert released == allocated
    assert factory._live_tensors == {}
    assert factory._closed


def test_device_tensor_allocation_identity_and_metadata_are_immutable():
    device = FakeDevice()
    factory = DeviceTensorFactory(device, FakeQueue(), FakeWgpu)
    source = np.arange(4, dtype=np.float32)
    tensor = factory.upload(source, label="immutable")

    mutations = (
        ("buffer", FakeBuffer(16, 0, "replacement")),
        ("shape", (2, 2)),
        ("dtype", np.dtype(np.float64)),
        ("nbytes", 8),
        ("device_identity", id(FakeDevice())),
        ("label", "mutated"),
    )
    for field, value in mutations:
        with pytest.raises(AttributeError, match="immutable"):
            setattr(tensor, field, value)

    assert tensor.shape == (4,)
    assert tensor.dtype == np.dtype(np.float32)
    assert tensor.nbytes == source.nbytes
    assert tensor.device_identity == id(device)
    assert tensor.label == "immutable"
    np.testing.assert_array_equal(factory.readback(tensor), source)

    tensor.close()
    factory.close()



def test_backend_close_preserves_failed_gpu_allocations_and_retries():
    from collections import OrderedDict
    from threading import RLock
    from types import SimpleNamespace

    from sifo.runtime.vulkan_backend import VulkanBackendError, VulkanComputeBackend

    class RetryBuffer:
        def __init__(self, fail_count=1):
            self.fail_count = fail_count
            self.destroyed = False
            self.calls = 0

        def destroy(self):
            self.calls += 1
            if self.fail_count:
                self.fail_count -= 1
                raise RuntimeError("injected destroy failure")
            self.destroyed = True

    class Factory:
        def __init__(self):
            self.close_calls = 0

        def close(self):
            self.close_calls += 1

    class Device:
        def __init__(self):
            self.destroy_calls = 0

        def destroy(self):
            self.destroy_calls += 1

    failed_weight = RetryBuffer()
    successful_weight = RetryBuffer(fail_count=0)
    failed_scratch = RetryBuffer()
    successful_scratch = RetryBuffer(fail_count=0)
    factory = Factory()
    device = Device()
    backend = SimpleNamespace(
        _lock=RLock(),
        _close_lock=RLock(),
        _closed=False,
        _close_complete=False,
        _factory_closed=False,
        _resident_tensor_bytes=0,
        _tensor_factory=factory,
        _weight_cache=OrderedDict((
            ("failed", (failed_weight, 16)),
            ("successful", (successful_weight, 32)),
        )),
        _weight_cache_bytes=48,
        _scratch_buffers={
            "failed": (failed_scratch, 64),
            "successful": (successful_scratch, 128),
        },
        _bind_group_cache={"cached": object()},
        device=device,
    )

    with pytest.raises(VulkanBackendError, match="failed allocations remain accounted"):
        VulkanComputeBackend.close(backend)

    assert backend._closed
    assert not backend._close_complete
    assert list(backend._weight_cache) == ["failed"]
    assert backend._weight_cache_bytes == 16
    assert list(backend._scratch_buffers) == ["failed"]
    assert failed_weight.calls == 1 and not failed_weight.destroyed
    assert failed_scratch.calls == 1 and not failed_scratch.destroyed
    assert successful_weight.destroyed and successful_scratch.destroyed
    assert backend._bind_group_cache == {}
    assert device.destroy_calls == 0
    assert factory.close_calls == 1

    # A second close retries only the failed resources, then destroys the device.
    VulkanComputeBackend.close(backend)
    assert failed_weight.destroyed and failed_scratch.destroyed
    assert backend._weight_cache == OrderedDict()
    assert backend._weight_cache_bytes == 0
    assert backend._scratch_buffers == {}
    assert device.destroy_calls == 1
    assert factory.close_calls == 1
    assert backend._close_complete
    VulkanComputeBackend.close(backend)
    assert device.destroy_calls == 1


def test_backend_close_surfaces_device_destroy_failure_and_can_retry():
    from collections import OrderedDict
    from threading import RLock
    from types import SimpleNamespace

    from sifo.runtime.vulkan_backend import VulkanBackendError, VulkanComputeBackend

    class Factory:
        def close(self):
            pass

    class RetryDevice:
        def __init__(self):
            self.calls = 0

        def destroy(self):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("injected device destroy failure")

    device = RetryDevice()
    backend = SimpleNamespace(
        _lock=RLock(),
        _close_lock=RLock(),
        _closed=False,
        _close_complete=False,
        _factory_closed=False,
        _resident_tensor_bytes=0,
        _tensor_factory=Factory(),
        _weight_cache=OrderedDict(),
        _weight_cache_bytes=0,
        _scratch_buffers={},
        _bind_group_cache={},
        device=device,
    )

    with pytest.raises(VulkanBackendError, match="device destruction failed"):
        VulkanComputeBackend.close(backend)

    assert backend._closed
    assert not backend._close_complete
    assert device.calls == 1

    VulkanComputeBackend.close(backend)
    assert backend._close_complete
    assert device.calls == 2
