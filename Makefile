.PHONY: setup test test-strict lint reproduce demo mock-api web video deck openapi

setup:
	python -m pip install -e '.[dev]'

test:
	python -m pytest --cov=arrakis.integrity

test-strict:
	python -m pytest --cov=arrakis.integrity --fail-on-skip

lint:
	python -m ruff check engine tests tools
	python tools/check_notebooks.py

mock-api:
	python -m uvicorn api.main:app --port 8000

openapi:
	python tools/export_openapi.py

reproduce demo video deck:
	@echo "$@ not implemented yet"
