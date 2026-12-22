"""Rolling application-probe quality. No extra wire traffic or routing decisions."""
from collections import deque
from statistics import mean, median

WINDOW = 60
DEADLINE = 3.0


class ProbeWindow:
    """Owned by one game stream, sampled on the networking event loop."""

    def __init__(self):
        self.probes = {}
        self.ticks = deque(maxlen=64)
        self.interrupted = False

    def sent(self, nonce, path, now):
        self.probes[nonce] = (now, path, None)
        # Normal cadence is at most one per second. Bound faster test/custom clocks too.
        if len(self.probes) > 128:
            del self.probes[next(iter(self.probes))]

    def replied(self, nonce, rtt):
        sample = self.probes.get(nonce)
        if sample and sample[2] is None and 0 <= rtt <= DEADLINE * 1000:
            self.probes[nonce] = (*sample[:2], rtt)

    def tick(self, now, ready):
        cutoff = now - WINDOW
        while self.probes and next(iter(self.probes.values()))[0] < cutoff:
            del self.probes[next(iter(self.probes))]
        while self.ticks and self.ticks[0][0] < cutoff:
            self.ticks.popleft()
        # Do not count initial handshake time as an outage.
        if self.ticks or ready or self.interrupted:
            self.ticks.append((now, ready and not self.interrupted))
        self.interrupted = False


def _penalty(value, low, high):
    return max(0, min(1, (value - low) / (high - low)))


def peer_health(windows):
    """Group data streams once per player. Never compare RTT across paths."""
    delays, changes, ticks = [], [], []
    lost = 0
    for window in windows:
        if not window.ticks:
            continue
        ticks.extend(ok for _, ok in window.ticks)
        now = window.ticks[-1][0]
        previous = None
        for sent, path, rtt in window.probes.values():
            if rtt is None:
                if now - sent >= DEADLINE:
                    lost += 1
                previous = None
                continue
            delays.append(rtt)
            if previous and path == previous[0]:
                changes.append(abs(rtt - previous[1]))
            previous = (path, rtt)

    total = len(delays) + lost
    latency = median(delays) if delays else None
    jitter = mean(changes) if changes else None
    loss = 100 * lost / total if total else None
    stability = 100 * sum(ticks) / len(ticks) if ticks else None
    score = None
    if total >= 3 and len(ticks) >= 3:
        if not delays or stability == 0:
            score = 0
        elif not changes and loss >= 10:
            # Alternating timeouts leave no consecutive samples for jitter.
            # Keep this peer visible in the score without inventing a jitter.
            score = round(min(59, 100 - loss, stability))
        elif changes:
            cost = (40 * _penalty(latency, 30, 250)
                    + 20 * _penalty(jitter, 3, 55)
                    + 25 * _penalty(loss, 0, 10)
                    + 15 * _penalty(100 - stability, 0, 20))
            # Prolonged blackouts must not score well just because the
            # few successful probes were fast. Limit this peer only.
            score = round(min(100 - cost, 100 - loss, stability))
            if loss >= 10 or stability <= 80:
                score = min(score, 59)
    return dict(latency=latency, jitter=jitter, loss=loss, stability=stability,
                score=score, samples=total)


def measure_peers(streams, now):
    """Return only detached readings to the desktop snapshot thread."""
    groups = {}
    for stream in streams:
        if stream.network_only or stream.done.is_set():
            continue
        stream.probes.tick(now, stream.path_ready(stream.active))
        groups.setdefault(stream.peer_id, {})[stream.session] = stream.probes
    return {name: dict(sessions=list(group), **peer_health(group.values()))
            for name, group in groups.items()}


def overview(peers):
    """Each peer has equal weight even if they opened multiple game sockets."""
    readings = [p['health'] for p in peers if p.get('health')]
    scores = [r['score'] for r in readings if r['score'] is not None]
    score = round(.8 * median(scores) + .2 * mean(scores)) if scores else None
    result = dict(score=score, rated=len(scores))
    for key, aggregate in [('latency', median), ('jitter', median), ('loss', mean), ('stability', mean)]:
        values = [r[key] for r in readings if r[key] is not None]
        result[key] = aggregate(values) if values else None
    return result
