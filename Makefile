.PHONY: setup test test-strict lint reproduce demo mock-api web video deck

setup:
	python -m pip install -e '.[dev]'

test:
	python -m pytest --cov=arrakis.integrity

test-strict:
	python -m pytest --cov=arrakis.integrity --fail-on-skip

lint:
	python -m ruff check engine tests tools
	python tools/check_notebooks.py

reproduce demo mock-api web video deck:
	@echo "$@ not implemented yet"
