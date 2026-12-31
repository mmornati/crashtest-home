"""A clock that only moves when told to.

The event loop, datetime.now() and time.time() share it, so a 4-hour `delay:`
or `for:` elapses exactly, in milliseconds, without touching the YAML.
"""
import asyncio
from datetime import UTC, datetime, timedelta

import time_machine


class VirtualLoop(asyncio.SelectorEventLoop):
    def __init__(self):
        self.virtual = 1000.0
        self.jobs = set()
        super().__init__()

    def time(self):
        return self.virtual

    def run_in_executor(self, executor, func, *args):
        future = super().run_in_executor(executor, func, *args)
        self.jobs.add(future)
        future.add_done_callback(self.jobs.discard)
        return future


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
            if self.loop.jobs:
                await asyncio.wait(set(self.loop.jobs), return_when=asyncio.FIRST_COMPLETED)
                quiet = 0
            elif self.loop._ready:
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

    async def advance(self, seconds: float):
        """Go through every timer on the way, in order."""
        await self.settle()
        end = self.loop.virtual + seconds
        while True:
            due = min((h._when for h in self.loop._scheduled if not h._cancelled), default=None)
            if due is None or due > end:
                break
            # A hair past the timer, so HA never sees itself woken too early.
            self._jump(max(min(due + 0.0005, end), self.loop.virtual + 0.0001))
            await self.settle()
        if end > self.loop.virtual:
            self._jump(end)
        await self.settle()
