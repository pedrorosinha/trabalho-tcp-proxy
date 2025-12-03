import time

class TokenBucket:
    """Bucket simples para limitar taxa em bytes por segundo."""
    def __init__(self, rate_bps):
        self.rate = rate_bps
        self.tokens = rate_bps
        self.ts = time.time()

    def consume(self, n):
        if self.rate <= 0:
            return n
        now = time.time()
        elapsed = now - self.ts
        self.tokens = min(self.rate, self.tokens + elapsed * self.rate)
        self.ts = now
        allowed = int(self.tokens)
        to_send = min(allowed, n)
        self.tokens -= to_send
        return to_send
