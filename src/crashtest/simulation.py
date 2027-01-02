"""Drive a simulated home from outside its process. Needs no Home Assistant itself."""
import json
import os
import selectors
import subprocess
import sys


class SimulationError(Exception):
    pass


class Simulation:
    def __init__(self, snapshot, start, given=None, time_zone=None, timeout=120, respond=None, react=None):
        self.timeout, self.events, self.time = timeout, [], None
        self.process = subprocess.Popen(
            [sys.executable, "-m", "crashtest.engine.worker"], encoding="utf-8",
            env={**os.environ, "PYTHONHASHSEED": "0"},  # sets in the same order every time
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.selector = selectors.DefaultSelector()
        self.selector.register(self.process.stdout, selectors.EVENT_READ, "out")
        self.selector.register(self.process.stderr, selectors.EVENT_READ, "err")
        self.stderr = []
        try:
            self.summary = self.ask(snapshot=snapshot, start=start, given=given or {}, time_zone=time_zone,
                                    respond=respond, react=react)
        except BaseException:
            self.close()
            raise
        self.boot = len(self.events)

    def ask(self, **request):
        text = json.dumps(request, default=str) + "\n"
        try:
            self.process.stdin.write(text)
            self.process.stdin.flush()
        except BrokenPipeError:
            pass  # it is dead: reading the answer tells why
        answer = json.loads(self._line())
        self.events += answer["events"]
        self.time = answer["time"]
        if not answer["ok"]:
            raise SimulationError(answer["error"])
        return answer["result"]

    def _line(self):
        while True:
            ready = self.selector.select(self.timeout)
            if not ready:
                self.process.kill()
                raise SimulationError(f"no answer after {self.timeout} s: simulation killed")
            for key, _ in ready:
                line = key.fileobj.readline()
                if key.data == "out" and line:
                    return line
                if key.data == "err" and line:
                    self.stderr.append(line)
                elif not line:
                    self.selector.unregister(key.fileobj)
                    if key.data == "out":
                        self.stderr += self.process.stderr.readlines()
                        raise SimulationError("the simulation crashed:\n" + "".join(self.stderr[-15:]))

    def close(self):
        if self.process.stdin and not self.process.stdin.closed:
            try:
                self.process.stdin.close()
            except BrokenPipeError:
                pass
        try:
            self.process.wait(10)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        self.selector.close()
        self.process.stdout.close()
        self.process.stderr.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
