"""GPU-owned tensor handles for Vulkan inference.

A DeviceTensor is a logical view over a wgpu buffer. It deliberately does not
expose NumPy storage: operators can pass the handle to later GPU dispatches
without an implicit host readback. Explicit readback is a caller-requested
debugging/output boundary.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from math import prod
from threading import Condition, RLock
from typing import Any

import numpy as np


class DeviceTensorError(RuntimeError):
    """Invalid or expired device tensor."""


@dataclass
class DeviceTensor:
    """Owned device allocation plus immutable tensor metadata.

    The buffer is owned by this handle. The backend/device must outlive the
    tensor. Callers must retire queued work before closing a tensor referenced
    by an in-flight command buffer.
    """

    buffer: Any
    shape: tuple[int, ...]
    dtype: np.dtype
    nbytes: int
    device_identity: int
    label: str = ""
    _closed: bool = False
    _on_close: Any = field(default=None, repr=False, compare=False)
    _wait_for_completion: Any = field(default=None, repr=False, compare=False)
    _lifecycle_lock: Any = field(default_factory=RLock, repr=False, compare=False)
    _release_lock: Any = field(default_factory=RLock, repr=False, compare=False)

    def __setattr__(self, name: str, value: Any) -> None:
        """Keep allocation identity and tensor metadata stable after construction."""
        immutable_fields = {"buffer", "shape", "dtype", "nbytes", "device_identity", "label"}
        if name in immutable_fields and name in self.__dict__:
            raise AttributeError(f"DeviceTensor.{name} is immutable")
        object.__setattr__(self, name, value)

    def __post_init__(self) -> None:
        object.__setattr__(self, "shape", tuple(int(d) for d in self.shape))
        object.__setattr__(self, "dtype", np.dtype(self.dtype))
        if not self.shape or any(d <= 0 for d in self.shape):
            raise DeviceTensorError("device tensor dimensions must be positive")
        expected = prod(self.shape) * self.dtype.itemsize
        if expected != int(self.nbytes):
            raise DeviceTensorError(
                f"device tensor byte length mismatch: shape/dtype require {expected}, got {self.nbytes}"
            )
        if self.dtype.kind not in "fiu":
            raise DeviceTensorError(f"unsupported device tensor dtype: {self.dtype}")
        object.__setattr__(self, "nbytes", expected)

    @property
    def ndim(self) -> int:
        return len(self.shape)

    @property
    def closed(self) -> bool:
        return self._closed

    def require_device(self, device: Any) -> None:
        with self._lifecycle_lock:
            if self._closed:
                raise DeviceTensorError("device tensor has been closed")
            if id(device) != self.device_identity:
                raise DeviceTensorError("device tensor belongs to a different Vulkan device")

    def _close_after_idle(self) -> bool:
        """Destroy under a caller-held lifecycle lease and report pending accounting.

        Factory shutdown retires all buffers while holding their lifecycle
        leases, then runs accounting callbacks after releasing every lease to
        preserve backend -> tensor lock ordering. A callback that fails remains
        attached to the closed tensor so shutdown can retry the accounting.
        """
        with self._lifecycle_lock:
            if not self._closed:
                destroy = getattr(self.buffer, "destroy", None)
                if callable(destroy):
                    destroy()
                self._closed = True
            return callable(self._on_close)

    def _run_close_callback(self) -> None:
        """Run the release callback once; retain it when accounting fails."""
        with self._release_lock:
            with self._lifecycle_lock:
                callback = self._on_close
            if not callable(callback):
                return
            callback(self.nbytes)
            with self._lifecycle_lock:
                if self._on_close is callback:
                    self._on_close = None

    def close(self) -> None:
        """Retire this allocation only after submitted work, then release accounting."""
        with self._lifecycle_lock:
            if not self._closed:
                wait = self._wait_for_completion
                if callable(wait):
                    wait()
                destroy = getattr(self.buffer, "destroy", None)
                if callable(destroy):
                    destroy()
                self._closed = True
        # Accounting callbacks may acquire the backend lock. Never invoke them
        # while holding the tensor lifecycle lock.
        self._run_close_callback()


class DeviceTensorFactory:
    """Creates device storage tensors and explicit transfer boundaries."""

    def __init__(
        self, device: Any, queue: Any, wgpu: Any, *,
        on_allocate: Any = None, on_release: Any = None,
    ):
        self.device = device
        self.queue = queue
        self.wgpu = wgpu
        self._on_allocate = on_allocate
        self._on_release = on_release
        self._lock = RLock()
        self._condition = Condition(self._lock)
        # Serialize queue uploads without holding the factory state lock. This
        # lets close() close admission immediately, then wait on upload leases.
        self._upload_lock = RLock()
        self._closed = False
        self._closing = False
        self._inflight_uploads = 0
        self._live_tensors: dict[int, DeviceTensor] = {}

    def _wait_for_queue(self) -> None:
        """Wait for all queue submissions before retiring referenced buffers."""
        wait = getattr(self.queue, "on_submitted_work_done_sync", None)
        if not callable(wait):
            raise DeviceTensorError(
                "queue does not expose synchronous submission completion; refusing unsafe buffer retirement"
            )
        wait()

    def _check_open(self, *, allow_closing: bool = False) -> None:
        if self._closed or (self._closing and not allow_closing):
            raise DeviceTensorError("device tensor factory has been closed")

    def empty(
        self, shape: tuple[int, ...], dtype: Any = np.float32, *,
        label: str = "", _allow_closing: bool = False,
    ) -> DeviceTensor:
        self._check_open(allow_closing=_allow_closing)
        shape = tuple(int(d) for d in shape)
        dtype = np.dtype(dtype)
        if not shape or any(d <= 0 for d in shape):
            raise DeviceTensorError("device tensor dimensions must be positive")
        if dtype.kind not in "fiu":
            raise DeviceTensorError(f"unsupported device tensor dtype: {dtype}")
        nbytes = prod(shape) * dtype.itemsize
        if nbytes <= 0:
            raise DeviceTensorError("device tensor allocation must be non-empty")
        # WebGPU buffer sizes are four-byte aligned. Account the physical
        # allocation, not only the logical tensor payload, against live VRAM.
        allocation_nbytes = (nbytes + 3) & ~3
        usage = self.wgpu.BufferUsage.STORAGE | self.wgpu.BufferUsage.COPY_SRC | self.wgpu.BufferUsage.COPY_DST

        # The budget callback acquires the backend lock. Never invoke it while
        # holding the factory lock: dispatch takes backend -> factory locks.
        reserved = False
        if callable(self._on_allocate):
            self._on_allocate(allocation_nbytes)
            reserved = True
        buffer = None
        try:
            with self._lock:
                self._check_open(allow_closing=_allow_closing)
                buffer = self.device.create_buffer(
                    size=allocation_nbytes,
                    usage=usage,
                    label=label or "sifo-device-tensor",
                )
                tensor = DeviceTensor(
                    buffer, shape, dtype, nbytes, id(self.device), label,
                    _wait_for_completion=self._wait_for_queue,
                )
                tensor_key = id(tensor)

                def release(_released_bytes: int) -> None:
                    # Match allocation/dispatch lock order: backend accounting
                    # callback first, then the factory registry lock. Taking
                    # factory -> backend here can deadlock with dispatch, which
                    # holds backend while registering an output tensor.
                    # The callback is intentionally atomic: on failure the
                    # registry entry and callback remain so close() can retry.
                    if reserved and callable(self._on_release):
                        self._on_release(allocation_nbytes)
                    with self._lock:
                        self._live_tensors.pop(tensor_key, None)

                tensor._on_close = release
                # Register before releasing the factory lock. Otherwise close()
                # could destroy the device between buffer creation and tracking.
                self._live_tensors[tensor_key] = tensor
                return tensor
        except Exception:
            if buffer is not None:
                destroy = getattr(buffer, "destroy", None)
                if callable(destroy):
                    try:
                        destroy()
                    except Exception:
                        pass
            if reserved and callable(self._on_release):
                self._on_release(allocation_nbytes)
            raise

    def upload(self, values: Any, *, label: str = "") -> DeviceTensor:
        # Claim an operation lease before doing any work. Shutdown closes the
        # admission gate, then waits for accepted uploads to finish before it
        # snapshots or retires tensors. The lease covers allocation and the
        # queue write, not merely tensor registration.
        with self._condition:
            self._check_open()
            self._inflight_uploads += 1
        tensor = None
        try:
            array = np.ascontiguousarray(values)
            if array.ndim == 0 or array.dtype.kind not in "fiu":
                raise DeviceTensorError("upload requires a non-scalar numeric array")
            tensor = self.empty(
                tuple(array.shape), array.dtype, label=label, _allow_closing=True
            )
            # Keep queue writes serialized, but do not hold the factory state
            # lock here: close() must be able to close upload admission while
            # an accepted write is in flight, then wait for its operation lease.
            with self._upload_lock:
                self.queue.write_buffer(tensor.buffer, 0, array.tobytes(order="C"))
            return tensor
        except Exception:
            if tensor is not None:
                tensor.close()
            raise
        finally:
            with self._condition:
                self._inflight_uploads -= 1
                self._condition.notify_all()

    def readback(self, tensor: DeviceTensor) -> np.ndarray:
        """Explicitly copy a tensor to host memory; never called implicitly.

        Hold the tensor lifecycle lock through the synchronous queue read so a
        concurrent close/shutdown cannot destroy the buffer while it is read.
        Lock order is tensor lifecycle -> factory; factory shutdown releases
        its lock before retiring tensors, so this does not invert that order.
        """
        with tensor._lifecycle_lock:
            tensor.require_device(self.device)
            with self._lock:
                self._check_open()
                raw = self.queue.read_buffer(tensor.buffer, 0, tensor.nbytes)
        return np.frombuffer(raw, dtype=tensor.dtype).copy().reshape(tensor.shape)

    def close(self, *, queue_already_idle: bool = False) -> None:
        # Stop new allocations while not holding the factory lock across queue
        # waits or tensor callbacks. This avoids lock inversion with a caller
        # concurrently closing an individual tensor.
        with self._condition:
            # Serialize concurrent shutdown callers. A caller arriving while
            # another close is in progress waits for its outcome; if that
            # attempt failed and reopened the factory, it may retry.
            while self._closing:
                self._condition.wait()
            if self._closed:
                return
            self._closing = True
            while self._inflight_uploads:
                self._condition.wait()
            self._closed = True
            live_tensors = tuple(self._live_tensors.values())
        # Acquire every live tensor lease before waiting for the queue. A
        # dispatch holds these same lifecycle locks until its command buffer is
        # submitted. Waiting first is unsafe: a dispatch could submit new work
        # after the wait returns but before its tensor is retired.
        ordered_tensors = tuple(sorted(live_tensors, key=id))
        acquired = []
        release_tensors = []
        first_error = None
        retirement_failed = False
        release_failed = False
        try:
            for tensor in ordered_tensors:
                tensor._lifecycle_lock.acquire()
                acquired.append(tensor._lifecycle_lock)
            if not queue_already_idle:
                # With all submission leases held, no new command can be
                # submitted against these buffers after this completion point.
                # Wait even with no live tensors because cached backend buffers
                # may still be referenced by queued commands.
                self._wait_for_queue()
        except Exception:
            # A failed completion wait (or failed lease acquisition) proves
            # nothing about queue idleness. No tensor has been retired yet.
            with self._condition:
                self._closed = False
                self._closing = False
                self._condition.notify_all()
            raise
        else:
            # A buffer destroy can fail partway through shutdown. Continue
            # retiring the remaining independent handles, and always run every
            # callback already collected so successful destroys cannot leak
            # allocator reservations.
            for tensor in ordered_tensors:
                try:
                    if tensor._close_after_idle():
                        release_tensors.append(tensor)
                except Exception as exc:
                    retirement_failed = True
                    if first_error is None:
                        first_error = exc
        finally:
            for lock in reversed(acquired):
                lock.release()

        # Release backend allocation accounting only after all tensor leases
        # are gone. Dispatch acquires backend -> tensor, so callbacks must
        # never acquire backend while shutdown still owns tensor locks. A
        # failed callback remains registered and is retried by a later close().
        for tensor in release_tensors:
            try:
                tensor._run_close_callback()
            except Exception as exc:
                release_failed = True
                if first_error is None:
                    first_error = exc

        if retirement_failed or release_failed:
            # Failed buffers or accounting callbacks remain registered and may
            # be retried. Successfully retired handles have been removed.
            with self._condition:
                self._closed = False
        with self._condition:
            self._closing = False
            self._condition.notify_all()
        if first_error is not None:
            raise first_error
