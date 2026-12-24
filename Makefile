PY ?= python

.PHONY: setup data run eval test lint mcp docker clean

setup:            ## install the package with dev tools
	$(PY) -m pip install -e ".[dev]"

data:             ## generate the database, train the model, write alerts and golden set
	$(PY) -m copilot.cli data

run:              ## start the analyst console
	streamlit run app/streamlit_app.py

eval:             ## golden-set evaluation (fails below 85% decision accuracy)
	$(PY) -m copilot.cli eval --min-accuracy 0.85

test:
	$(PY) -m pytest -q

lint:
	ruff check src app tests
	ruff format --check src app tests

mcp:              ## run the MCP tool server on stdio
	$(PY) -m copilot.mcp_server

docker:
	docker compose up --build

clean:
	rm -f data/*.db data/*.db-* && rm -rf artifacts .pytest_cache .ruff_cache
