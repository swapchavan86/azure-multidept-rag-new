import logging
import threading


class QueueMessageLease:
    """Renews an Azure Queue message visibility timeout while work is running."""

    def __init__(self, queue_client, message, visibility_timeout=3600,
                 renew_interval=300, logger=None):
        if visibility_timeout <= 0:
            raise ValueError("visibility_timeout must be positive.")
        if renew_interval <= 0 or renew_interval >= visibility_timeout:
            raise ValueError("renew_interval must be positive and shorter than visibility_timeout.")
        self.queue = queue_client
        self._message = message
        self.visibility_timeout = visibility_timeout
        self.renew_interval = renew_interval
        self.logger = logger or logging.getLogger(__name__)
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._thread = None
        self.lease_lost = False

    @property
    def message(self):
        with self._lock:
            return self._message

    def _renew_loop(self):
        while not self._stop.wait(self.renew_interval):
            try:
                with self._lock:
                    self._message = self.queue.update_message(
                        self._message.id,
                        pop_receipt=self._message.pop_receipt,
                        visibility_timeout=self.visibility_timeout,
                    )
            except Exception:
                self.lease_lost = True
                self.logger.exception("ingestion_queue_lease_renewal_failed")
                self._stop.set()
                return

    def __enter__(self):
        self._thread = threading.Thread(
            target=self._renew_loop,
            name="ingestion-queue-lease",
            daemon=True,
        )
        self._thread.start()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=max(1, self.renew_interval + 1))
        return False
