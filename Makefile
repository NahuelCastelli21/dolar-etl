.PHONY: install test lint run report dashboard

install:
	pip install -e ".[dev]"

test:
	pytest -q

lint:
	ruff check .

run:
	python -m dolar_etl run

report:
	python -m dolar_etl report

dashboard:
	python -m dolar_etl dashboard
