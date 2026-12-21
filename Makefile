.PHONY: setup test test-strict lint reproduce demo mock-api web video deck

setup:
	python -m pip install -e '.[dev]'

test:
	python -m pytest

test-strict:
	python -m pytest --fail-on-skip

lint:
	python -m ruff check engine tests tools
	python tools/check_notebooks.py

reproduce demo mock-api web video deck:
	@echo "$@ not implemented yet"
