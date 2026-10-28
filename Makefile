.PHONY: install test test-integration test-all lint format run clean

install:
	pip install -r requirements-dev.txt
	pre-commit install
	cd frontend && npm install

test:
	pytest tests/unit tests/security -v

test-integration:
	pytest tests/integration -v

test-all:
	pytest tests/ -v

lint:
	ruff check .

format:
	ruff check --fix .
	ruff format .

run:
	cd frontend && npm run build
	python app.py

clean:
	rm -rf .pytest_cache .ruff_cache frontend/dist
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
