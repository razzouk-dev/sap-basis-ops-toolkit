.PHONY: install lint format typecheck test cov check demo clean

install:        ## Install the package with all development tools
	python3 -m pip install -e ".[dev]"
	pre-commit install

lint:           ## ruff lint + format check + shellcheck
	ruff check .
	ruff format --check .
	shellcheck lab/*.sh

format:         ## Auto-format code
	ruff check --fix .
	ruff format .

typecheck:      ## mypy in strict mode
	mypy

test:           ## Run the test suite
	pytest

cov:            ## Tests with coverage report
	pytest --cov --cov-report=term --cov-report=html
	coverage report --fail-under=80

check: lint typecheck cov   ## Everything CI runs for Python

demo:           ## Health check against the mock sapstartsrv
	python3 tests/mock_sapstartsrv.py --port 0 --scenario busy --port-file .mock_port & \
	sleep 1; sapbasis health --host 127.0.0.1 --port $$(cat .mock_port); \
	kill %1; rm -f .mock_port

clean:
	rm -rf .pytest_cache .ruff_cache .mypy_cache htmlcov .coverage coverage.xml build dist src/*.egg-info

help:
	@grep -E '^[a-z]+:.*##' Makefile | sed 's/:.*##/ -/'
