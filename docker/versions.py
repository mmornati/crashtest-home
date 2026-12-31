"""The Home Assistant versions that need an image, as a JSON list.

The releases of the last three months of Home Assistant; only the ones without
an image, unless ALL is "true".
"""
import json
import os
import re
import urllib.error
import urllib.request


def wanted(releases, months=3):
    stable = [v for v in releases if re.fullmatch(r"\d{4}\.\d{1,2}\.\d+", v)]
    key = lambda v: tuple(map(int, v.split(".")))  # noqa: E731
    recent = sorted({key(v)[:2] for v in stable})[-months:]
    return sorted((v for v in stable if key(v)[:2] in recent), key=key)


def published(image):
    try:
        with urllib.request.urlopen(f"https://ghcr.io/token?scope=repository:{image}:pull", timeout=30) as answer:
            token = json.load(answer)["token"]
        request = urllib.request.Request(f"https://ghcr.io/v2/{image}/tags/list?n=1000",
                                         headers={"Authorization": f"Bearer {token}"})
        with urllib.request.urlopen(request, timeout=30) as answer:
            return set(json.load(answer)["tags"] or [])
    except urllib.error.HTTPError as err:
        if err.code in (401, 403, 404):  # nothing published yet
            return set()
        raise


if __name__ == "__main__":
    with urllib.request.urlopen("https://pypi.org/pypi/homeassistant/json", timeout=30) as pypi:
        versions = wanted(json.load(pypi)["releases"])
    if os.environ.get("ALL") != "true":
        done = published(os.environ["IMAGE"].lower())
        versions = [v for v in versions if v not in done]
    print(json.dumps(versions))
