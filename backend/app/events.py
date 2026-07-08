"""
Small in-memory notice board used to power the live-updates (SSE) endpoint.

It's just a dictionary of queues, one per candidate_id. That's fine as
long as the app runs as a single process. If this ever ran as multiple
instances behind a load balancer, an event published on one instance
wouldn't reach someone connected to another - you'd want Redis pub/sub
or something similar for that. Mentioned in the README as a known limit.
"""
import asyncio
from collections import defaultdict
from typing import Dict, List

_subscribers: Dict[str, List[asyncio.Queue]] = defaultdict(list)


def subscribe(candidate_id: str) -> asyncio.Queue:
    q: asyncio.Queue = asyncio.Queue()
    _subscribers[candidate_id].append(q)
    return q


def publish(candidate_id: str, event: dict) -> None:
    for q in list(_subscribers.get(candidate_id, [])):
        q.put_nowait(event)
