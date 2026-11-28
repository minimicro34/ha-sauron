PYTHON ?= python3.14

.PHONY: help compile format format-check lint typecheck fix test test-js check clean

help:
	@echo "Available targets:"
	@echo "  compile       Compile Python sources"
	@echo "  format        Format the code with Ruff"
	@echo "  format-check  Verify formatting without modifying files"
	@echo "  lint          Run Ruff lint"
	@echo "  typecheck     Run mypy"
	@echo "  fix           Format and auto-fix Ruff lint issues"
	@echo "  test          Run pytest with coverage"
	@echo "  test-js       Run JavaScript card tests"
	@echo "  check         Run the complete local validation"
	@echo "  clean         Remove Python cache files"

compile:
	$(PYTHON) -m compileall custom_components tests

format:
	ruff format .

format-check:
	ruff format --check .

lint:
	ruff check .

fix:
	ruff format .
	ruff check . --fix

test:
	$(PYTHON) -m pytest --cov --cov-report=term-missing

typecheck:
	$(PYTHON) -m mypy custom_components/sauron

test-js:
	node --test --test-reporter=tap tests/js/*.test.cjs

check: compile format-check lint typecheck test test-js

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type d -name ".pytest_cache" -exec rm -rf {} +
	find . -type d -name ".ruff_cache" -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	find . -type f -name ".coverage" -delete
	find . -type f -name ".DS_Store" -delete
