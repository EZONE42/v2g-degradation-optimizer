.PHONY: help install install-dev test run lint format clean all

help:
	@echo "Usage: make [target]"
	@echo ""
	@echo "Targets:"
	@echo "  install      Install runtime dependencies"
	@echo "  install-dev  Install runtime and development dependencies (editable mode)"
	@echo "  test         Run all pytest suites"
	@echo "  run          Execute standard base scenarios simulation"
	@echo "  all          Run full suite (calibrate, run, soc-floor, breakeven, sensitivity, assets)"
	@echo "  clean        Remove build artifacts and temporary files"

install:
	python -m pip install --upgrade pip
	pip install -e .

install-dev:
	python -m pip install --upgrade pip
	pip install -e ".[dev]"

test:
	pytest -v

run:
	python -m v2g_optimizer run

all:
	python -m v2g_optimizer all

clean:
	rm -rf build dist *.egg-info .pytest_cache
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
