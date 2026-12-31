import importlib.util
from pathlib import Path


def test_images_follow_the_last_three_months():
    path = Path(__file__).parent.parent / "docker" / "versions.py"
    spec = importlib.util.spec_from_file_location("versions", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    releases = ["2026.9.4", "2026.10.0b1", "2026.10.4", "2026.11.0", "2026.11.10", "2026.11.2", "2026.12.4", "0.99.1"]
    assert module.wanted(releases) == ["2026.10.4", "2026.11.0", "2026.11.2", "2026.11.10", "2026.12.4"]
