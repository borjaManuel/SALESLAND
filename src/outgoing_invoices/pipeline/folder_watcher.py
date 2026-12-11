"""
Watches the input folder and processes every entry that arrives (an Excel, or a
subfolder with an Excel and its PDF), one at a time, in a worker thread (the
watchdog thread only queues the entries).
"""

from __future__ import annotations

import logging
import queue
import threading
from pathlib import Path
from typing import Sequence

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer
from watchdog.observers.polling import PollingObserver

from pipeline.input_handler import InputHandler

LOGGER = logging.getLogger("invoice_excel.watcher")


def entry_for(input_folder: Path, path: Path) -> Path | None:
    """
    Args:
        input_folder (Path): Watched folder.
        path (Path): File or folder reported by an event (at any depth).

    Returns:
        Path | None: The entry directly inside the input folder that contains the
        path (the path itself for a top-level file, its first-level subfolder
        otherwise), or None for the input folder itself or a path outside it.
    """
    try:
        relative = path.relative_to(input_folder)
    except ValueError:
        return None
    if not relative.parts:
        return None
    return input_folder / relative.parts[0]


class PendingEntries:
    """Queue of entries to process that holds each entry only once while it waits."""

    def __init__(self) -> None:
        self._queue: "queue.Queue[Path]" = queue.Queue()
        self._pending: set[Path] = set()
        self._lock = threading.Lock()

    def put(self, entry: Path) -> None:
        """
        Queues the entry unless it is already waiting (a copy fires many events).
        """
        with self._lock:
            if entry in self._pending:
                return
            self._pending.add(entry)
        self._queue.put(entry)

    def get(self, timeout: float) -> Path:
        """
        Returns:
            Path: Next entry; it can be queued again from now on.

        Raises:
            queue.Empty: When nothing arrives within the timeout.
        """
        entry = self._queue.get(timeout=timeout)
        with self._lock:
            self._pending.discard(entry)
        return entry


class _QueueingHandler(FileSystemEventHandler):
    """Queues the entry of the input folder affected by every event, at any depth."""

    def __init__(self, input_folder: Path, entries: PendingEntries) -> None:
        self._input_folder = input_folder
        self._entries = entries

    def on_created(self, event: FileSystemEvent) -> None:
        self._queue(event.src_path)

    def on_modified(self, event: FileSystemEvent) -> None:
        self._queue(event.src_path)

    def on_moved(self, event: FileSystemEvent) -> None:
        self._queue(event.dest_path)

    def _queue(self, raw_path: str | bytes) -> None:
        entry = entry_for(self._input_folder, Path(str(raw_path)))
        if entry is not None:
            self._entries.put(entry)


class FolderWatcher:
    """Processes the entries already in the folder and then every new or changed one."""

    def __init__(self, input_folder: Path, handlers: Sequence[InputHandler], use_polling: bool = False) -> None:
        """
        Args:
            input_folder (Path): Folder to watch.
            handlers (Sequence[InputHandler]): Processors of each kind of entry; the
                first one that accepts an entry processes it.
            use_polling (bool): Poll the folder instead of using system events
                (more reliable on network folders).
        """
        self._input_folder = input_folder
        self._handlers = tuple(handlers)
        self._entries = PendingEntries()
        self._stop = threading.Event()
        self._observer = PollingObserver() if use_polling else Observer()
        self._worker = threading.Thread(target=self._work, name="invoice-worker", daemon=True)

    def start(self) -> None:
        """
        Queues the entries already present and starts watching the folder and its subfolders.
        """
        self._input_folder.mkdir(parents=True, exist_ok=True)
        # Lo que ya estaba al arrancar (Excel o subcarpetas) también se procesa
        for path in sorted(self._input_folder.iterdir()):
            self._entries.put(path)

        handler = _QueueingHandler(self._input_folder, self._entries)
        self._observer.schedule(handler, str(self._input_folder), recursive=True)
        self._observer.start()
        self._worker.start()
        LOGGER.info("Monitorizando carpeta: %s", self._input_folder)

    def stop(self) -> None:
        """
        Stops watching and waits for the entry being processed to finish.
        """
        self._observer.stop()
        self._observer.join()
        self._stop.set()
        self._worker.join()
        LOGGER.info("Monitorización detenida")

    def dispatch(self, entry: Path) -> bool:
        """
        Gives the entry to the first handler that accepts it.

        Returns:
            bool: True when the entry was published for Kodak.
        """
        # Una misma entrada puede llegar en varios eventos: si ya no está, se ignora
        if not entry.exists():
            return False
        for handler in self._handlers:
            if handler.is_candidate(entry):
                return handler.handle(entry)
        return False

    def _work(self) -> None:
        """
        Worker thread: processes the queued entries one by one.
        """
        while not self._stop.is_set():
            try:
                entry = self._entries.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                self.dispatch(entry)
            except Exception:  # noqa: BLE001 - el hilo de trabajo nunca se detiene por una entrada
                LOGGER.exception("Error inesperado con %s", entry)
