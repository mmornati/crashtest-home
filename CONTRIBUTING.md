# Contributing

```sh
(cd ui && npm ci && npm test && npm run build)
uv venv --python 3.14 && uv pip install -e ".[run,dev]"
.venv/bin/ruff check . && .venv/bin/pytest -n auto
```

`npm run dev` in `ui/` reloads as you type, next to a running `crashtest ui`.

- Start with a test that fails. For the engine, that is a home of a few lines in
  `tests/test_engine.py` or `tests/test_home.py`.
- Every check needs to be seen failing too.
- Anything that leans on Home Assistant internals goes in `engine/compat.py`.
- Never attach your own export, `states.json`, `day.json` or report to an issue
  without reading it: they describe your home. A small home that shows the problem is
  better.

`docker/check.sh` compares the runs of a Docker image with recorded ones.
