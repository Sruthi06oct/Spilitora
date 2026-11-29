"""FIFO work queue for pending expense processing."""

from collections import deque


class TransactionQueue:
    def __init__(self) -> None:
        self._items = deque()

    def enqueue(self, transaction: dict) -> None:
        self._items.append(transaction)

    def dequeue(self) -> dict:
        if not self._items:
            raise IndexError("No pending transactions.")
        return self._items.popleft()

    def __len__(self) -> int:
        return len(self._items)
