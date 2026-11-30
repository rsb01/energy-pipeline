.PHONY: install test lint sample run backfill dbt docs clean

install:
	pip install -e ".[dev]"

lint:
	ruff check src tests scripts
	ruff format --check src tests scripts

test:
	pytest -q

sample:            ## offline demo: synthetic data + dbt build
	python scripts/load_sample_data.py --days 14
	$(MAKE) dbt

run:               ## real data: last 3 days + dbt build
	python -m energy_pipeline.flow

backfill:          ## real data: last 90 days
	python -m energy_pipeline.flow --days 90

dbt:
	dbt build --project-dir transform --profiles-dir transform

docs:
	dbt docs generate --project-dir transform --profiles-dir transform
	dbt docs serve --project-dir transform --profiles-dir transform

clean:
	rm -rf data/raw data/*.duckdb transform/target logs
