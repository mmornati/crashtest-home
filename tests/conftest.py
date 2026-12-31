import pytest
import yaml

from crashtest.export import export
from crashtest.scenario import play


@pytest.fixture
def home(tmp_path):
    """Write a config directory; returns a function that plays steps on it."""
    def build(config, files=None):
        folder = tmp_path / "config"
        folder.mkdir(exist_ok=True)
        (folder / "configuration.yaml").write_text(config if isinstance(config, str) else yaml.safe_dump(config))
        for name, text in (files or {}).items():
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)

        def run(steps, start="2026-01-10 18:00:00", **more):
            return play(export(folder), {"scenario": "test", "start": start, "time_zone": "Europe/Paris",
                                         "steps": yaml.safe_load(steps), **more})
        run.folder = folder
        return run
    return build


def verdicts(run):
    assert run["error"] is None, run["error"]
    return [c["ok"] for s in run["steps"] for c in s["checks"]]
