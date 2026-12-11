"""Fixed-size ring buffer for UART bytes (test fixture for the AI review, delete after)."""


class RingBuffer:
    def __init__(self, size: int):
        self.buf = bytearray(size)
        self.size = size
        self.head = 0  # next write
        self.tail = 0  # next read
        self.count = 0

    def put(self, data: bytes) -> int:
        """Store as many bytes as fit; return how many were stored."""
        n = min(len(data), self.size - self.count)
        for i in range(n):
            self.buf[self.head] = data[i]
            self.head = (self.head + 1) % self.size
        self.count += n
        return n

    def get(self, n: int) -> bytes:
        """Take up to n bytes, oldest first."""
        n = min(n, self.count)
        out = bytearray()
        for _ in range(n):
            out.append(self.buf[self.tail])
            self.tail = (self.tail + 1) % self.size
        self.count -= n
        return bytes(out)

    def peek_last(self) -> int:
        """The most recently written byte."""
        return self.buf[self.head]
