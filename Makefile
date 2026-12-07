.PHONY: check regression review test dev audit
# Everything, one command: regression + code-review checks + supply-chain audit
# First run on a fresh machine: `make dev` — pytest is not stdlib.
dev:
	pip install -e ".[dev]"
check: test review audit
test:
	python -m pytest -q
regression:
	python -m pytest -q tests/test_regression.py tests/test_causation.py
review:
	python scripts/independent_check.py --root . --src src --tests tests
	python -m compileall -q src scripts
audit:
	python -m causation audit --root .
