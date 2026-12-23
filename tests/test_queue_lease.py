import logging
import threading
import time
from types import SimpleNamespace

from backend.ingestion.lease import QueueMessageLease


class FakeQueue:
    def __init__(self):
        self.updated = []
        self.fail = False

    def update_message(self, message_id, pop_receipt, visibility_timeout):
        if self.fail:
            raise RuntimeError("lease update failed")
        updated = SimpleNamespace(
            id=message_id,
            pop_receipt=f"receipt-{len(self.updated) + 1}",
            dequeue_count=1,
        )
        self.updated.append((updated, pop_receipt, visibility_timeout))
        return updated


def test_queue_message_lease_renews_and_retains_latest_receipt():
    queue = FakeQueue()
    original = SimpleNamespace(id="message-1", pop_receipt="receipt-0", dequeue_count=1)
    lease = QueueMessageLease(queue, original, visibility_timeout=60,
                              renew_interval=0.02)
    with lease:
        time.sleep(0.07)

    assert len(queue.updated) >= 2
    assert queue.updated[0][1] == "receipt-0"
    assert lease.message.pop_receipt == queue.updated[-1][0].pop_receipt
    assert not lease.lease_lost


def test_queue_message_lease_marks_ownership_lost_on_renewal_error():
    queue = FakeQueue()
    queue.fail = True
    original = SimpleNamespace(id="message-1", pop_receipt="receipt-0", dequeue_count=1)
    lease = QueueMessageLease(queue, original, visibility_timeout=60,
                              renew_interval=0.02, logger=logging.getLogger("test"))
    with lease:
        time.sleep(0.05)

    assert lease.lease_lost
    assert lease.message.pop_receipt == "receipt-0"
