# File: Makefile
# Version: v1.6.2

.PHONY: dev test fmt lint type docker-build docker-run

dev:
	uvicorn pripack.app.main:app --reload --port 8000

test:
	pytest -q

fmt:
	black .

lint:
	ruff check .

type:
	mypy pripack

docker-build:
	docker build -t pripack:1.6.2 .

docker-run:
	docker run --rm -it -p 8000:8000 -v $$(pwd):/app pripack:1.6.2
