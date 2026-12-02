.PHONY: check lint test fmt

lint:
	uv run ruff check src tests

fmt:
	uv run ruff format src tests

test:
	uv run pytest tests

check: lint test
