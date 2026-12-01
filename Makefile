PY := .venv/bin/python

.PHONY: setup lint typecheck test check
setup:
	python3 -m venv .venv && .venv/bin/pip install -q --upgrade pip && .venv/bin/pip install -q -e ".[dev,eval]"
lint:
	$(PY) -m ruff check . && $(PY) -m ruff format --check .
typecheck:
	$(PY) -m mypy shield pipelines
test:
	$(PY) -m pytest
check: lint typecheck test
