.PHONY: dev test run docs fmt lint

dev: fmt lint test

fmt:
	cargo fmt --all
	ruff format python

lint:
	cargo clippy --workspace -- -D warnings
	ruff check python

test:
	cargo test --workspace
	pytest -q

run:
	cargo run -p server

docs:
	@echo "Docs index:"
	@ls docs | sed 's/^/ - docs\//'
