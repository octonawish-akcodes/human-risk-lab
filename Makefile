PY ?= .venv/bin/python
setup: ; uv venv --python 3.12 .venv && uv pip install --python $(PY) -e ".[dev]"
run: ; $(PY) -m hrl run
test: ; $(PY) -m pytest -q
open: ; open site/index.html
