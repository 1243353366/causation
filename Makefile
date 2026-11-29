.PHONY: check regression review test
# Everything, one command: regression + code-review checks
check: test review
test:
	python -m pytest -q
regression:
	python -m pytest -q tests/test_regression.py tests/test_causation.py
review:
	python scripts/independent_check.py --root . --src src --tests tests
	python -m compileall -q src scripts
