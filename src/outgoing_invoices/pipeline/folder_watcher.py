"""
Watches the input folder and processes every Excel that arrives, one at a time,
in a worker thread (the watchdog thread only queues the files).
"""

from __future__ import annotations

import logging
import queue
import threading
from pathlib import Path

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer
from watchdog.observers.polling import PollingObserver

from pipeline.incoming_invoice_processor import IncomingInvoiceProcessor

LOGGER = logging.getLogger("invoice_excel.watcher")


class _QueueingHandler(FileSystemEventHandler):
    """Queues the files created or moved into the input folder."""

    def __init__(self, files: "queue.Queue[Path]") -> None:
        self._files = files

    def on_created(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self._files.put(Path(event.src_path))

    def on_moved(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self._files.put(Path(event.dest_path))


class FolderWatcher:
    """Processes the Excel files already in the folder and then every new one."""

    def __init__(self, input_folder: Path, processor: IncomingInvoiceProcessor, use_polling: bool = False) -> None:
        """
        Args:
            input_folder (Path): Folder to watch.
            processor (IncomingInvoiceProcessor): Processes each Excel.
            use_polling (bool): Poll the folder instead of using system events
                (more reliable on network folders).
        """
        self._input_folder = input_folder
        self._processor = processor
        self._files: "queue.Queue[Path]" = queue.Queue()
        self._stop = threading.Event()
        self._observer = PollingObserver() if use_polling else Observer()
        self._worker = threading.Thread(target=self._work, name="invoice-worker", daemon=True)

    def start(self) -> None:
        """
        Queues the Excel files already present and starts watching the folder.
        """
        self._input_folder.mkdir(parents=True, exist_ok=True)
        # Los Excel que ya estaban al arrancar también se procesan
        for path in sorted(self._input_folder.iterdir()):
            if path.is_file():
                self._files.put(path)

        self._observer.schedule(_QueueingHandler(self._files), str(self._input_folder), recursive=False)
        self._observer.start()
        self._worker.start()
        LOGGER.info("Monitorizando carpeta: %s", self._input_folder)

    def stop(self) -> None:
        """
        Stops watching and waits for the Excel being processed to finish.
        """
        self._observer.stop()
        self._observer.join()
        self._stop.set()
        self._worker.join()
        LOGGER.info("Monitorización detenida")

    def _work(self) -> None:
        """
        Worker thread: processes the queued files one by one, skipping duplicates.
        """
        while not self._stop.is_set():
            try:
                path = self._files.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                # Un mismo fichero puede llegar en varios eventos: si ya no está, se ignora
                if path.exists():
                    self._processor.handle(path)
            except Exception:  # noqa: BLE001 - el hilo de trabajo nunca se detiene por un fichero
                LOGGER.exception("Error inesperado con %s", path)
