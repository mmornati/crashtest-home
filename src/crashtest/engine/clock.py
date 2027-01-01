"""A clock that only moves when told to.

The event loop, datetime.now() and time.time() share it, so a 4-hour `delay:`
or `for:` elapses exactly, in milliseconds, without touching the YAML.
"""
import asyncio
from collections import deque
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import UTC, datetime, timedelta
from functools import partial
from heapq import heappush
from itertools import count

import time_machine


class Timer(asyncio.TimerHandle):
    """Timers due at the same instant run in the order they were set.

    asyncio leaves that order open: it depends on every other timer waiting, so on
    the machine and the libraries. Real time hides it, a virtual clock does not.
    """
    __slots__ = ("number",)

    def __lt__(self, other):
        return (self._when, self.number) < (other._when, other.number)


class VirtualLoop(asyncio.SelectorEventLoop):
    """Virtual time, and threads whose results always come back in the same order.

    HA does part of its work in threads. They run one by one, oldest first, and
    only once the loop has nothing else to do: they also fill caches that the loop
    reads, so how fast a thread really is would otherwise change what happens.
    """

    def __init__(self):
        self.virtual = 1000.0
        self.jobs, self.running = deque(), None
        self.timers = count()
        super().__init__()
        self.set_default_executor(ThreadPoolExecutor())

    def time(self):
        return self.virtual

    def call_at(self, when, callback, *args, context=None):
        timer = Timer(when, callback, args, self, context)
        timer.number = next(self.timers)
        heappush(self._scheduled, timer)
        timer._scheduled = True
        return timer

    def run_in_executor(self, executor, func, *args):
        future = self.create_future()
        self.jobs.append((partial((executor or self._default_executor).submit, func, *args), future))
        return future

    def _run_once(self):
        if self.jobs and not self._ready:
            submit, future = self.jobs[0]
            job = self.running = self.running or submit()
            # A job may itself need the loop (run_coroutine_threadsafe): let it in.
            while not job.done() and not self._ready:
                wait([job], timeout=0.01)
            if job.done():
                self.jobs.popleft()
                self.running = None
                if not future.done():
                    if error := job.exception():
                        future.set_exception(error)
                    else:
                        future.set_result(job.result())
                self.call_soon(lambda: None)  # never sleep for real
        super()._run_once()


# A wait ends this much after the last timers it reaches, never at the very same instant: a `statistics`
# sensor forgets a sample once it is older than the limit, so there it would ask again forever.
PAST = 0.00001


class Clock:
    def __init__(self, loop: VirtualLoop, start: datetime):
        self.loop, self.now = loop, start
        # Computed from here each time: adding up small steps drifts. In UTC,
        # because adding hours to a local time is wrong across a DST change.
        self.zero, self.zero_virtual = start.astimezone(UTC), loop.virtual
        self.travel = time_machine.travel(start, tick=False)
        self.traveller = self.travel.start()

    def stop(self):
        self.travel.stop()

    async def settle(self):
        """Run everything that can run without time passing."""
        quiet = 0
        for _ in range(200_000):
            await asyncio.sleep(0)
            if self.loop._ready:
                quiet = 0
            elif self.loop.jobs:
                await asyncio.wait({self.loop.jobs[0][1]})
                quiet = 0
            else:
                quiet += 1
                if quiet > 3:
                    return
        raise RuntimeError(f"the home never settles at {self.now}: automations looping on each other?")

    def _jump(self, virtual: float):
        self.loop.virtual = virtual
        passed = timedelta(seconds=round(virtual - self.zero_virtual, 6))
        self.now = (self.zero + passed).astimezone(self.now.tzinfo)
        self.traveller.move_to(self.now)

    async def until(self, hour: int, minute: int):
        """The next time a wall clock shows hour:minute (and one second)."""
        target = self.now.replace(hour=hour, minute=minute, second=0, microsecond=0, fold=0)
        if target <= self.now:
            target += timedelta(days=1)
        await self.advance(target.timestamp() - self.now.timestamp() + 1)

    async def advance(self, seconds: float, enough=None):
        """Go through every timer on the way, in order. Stops early once `enough()`."""
        await self.settle()
        end = self.loop.virtual + seconds + PAST
        while True:
            due = min((h._when for h in self.loop._scheduled if not h._cancelled), default=None)
            if due is None or due > end:
                break
            # A hair past the timer, so HA never sees itself woken too early.
            self._jump(max(min(due + 0.0005, end), due + PAST, self.loop.virtual + 0.0001))
            await self.settle()
            if enough and enough():
                return
        if end > self.loop.virtual:
            self._jump(end)
        await self.settle()
