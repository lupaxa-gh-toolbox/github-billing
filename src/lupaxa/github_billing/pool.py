"""Run independent GitHub calls on a thread pool."""

from __future__ import annotations

import threading
import weakref
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor, as_completed
from concurrent.futures import thread as futures_thread
from typing import TypeVar, cast

from lupaxa.github_billing.constants import AUDIT_WORKERS

_T = TypeVar("_T")


class _Pool(ThreadPoolExecutor):
    """Thread pool whose workers do not keep the process alive after Ctrl+C."""

    def _adjust_thread_count(self) -> None:
        if self._idle_semaphore.acquire(timeout=0):
            return

        def stop_workers(_executor: object, work_queue: object = self._work_queue) -> None:
            work_queue.put(None)  # type: ignore[attr-defined]

        if len(self._threads) < self._max_workers:
            worker = threading.Thread(
                name=f"{self._thread_name_prefix}_{len(self._threads)}",
                target=futures_thread._worker,
                args=self._worker_args(stop_workers),
                daemon=True,
            )
            worker.start()
            cast("set[threading.Thread]", self._threads).add(worker)
            cast("dict[threading.Thread, object]", futures_thread._threads_queues)[worker] = self._work_queue

    def _worker_args(self, stop_workers: Callable[..., None]) -> tuple[object, ...]:
        """Match the private worker signature. Python 3.14 passes a context instead of the initializer."""
        executor = weakref.ref(self, stop_workers)
        create_context = getattr(self, "_create_worker_context", None)
        if create_context is not None:
            return (executor, create_context(), self._work_queue)
        return (executor, self._work_queue, self._initializer, self._initargs)


def run_labeled(calls: Mapping[str, Callable[[], _T]], *, workers: int = AUDIT_WORKERS, on_finished: Callable[[str], None] | None = None) -> dict[str, _T | Exception]:
    """Run each call concurrently. A failure is stored instead of stopping the others."""
    if not calls:
        return {}
    executor = _Pool(max_workers=min(workers, len(calls)), thread_name_prefix="github-billing")
    results: dict[str, _T | Exception] = {}
    try:
        futures = {executor.submit(call): name for name, call in calls.items()}
        for future in as_completed(futures):
            name = futures[future]
            try:
                results[name] = future.result()
            except KeyboardInterrupt:
                raise
            except Exception as exc:  # noqa: BLE001
                results[name] = exc
            if on_finished is not None:
                on_finished(name)
    except KeyboardInterrupt:
        executor.shutdown(wait=False, cancel_futures=True)
        raise
    else:
        executor.shutdown(wait=True)
    return results
