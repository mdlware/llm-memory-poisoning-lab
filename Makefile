PYTHON ?= python3

.PHONY: reproduce check smoke test app benchmark readme clean help

help:
	@echo "make reproduce   check Ollama, then run every attack x defense x dose (real results)"
	@echo "make smoke       same pipeline with the fake backend, writes results/fake/ (not results)"
	@echo "make test        unit and pipeline tests, no model needed"
	@echo "make app         run the FastAPI testbed (needs: pip install '.[app]')"
	@echo "make benchmark   rebuild benchmark/*.jsonl from benchmark/build.py"
	@echo "make readme      copy the tables from results/qwen25-7b/summary.md into README.md"

reproduce: check
	$(PYTHON) -m harness.run

check:
	@$(PYTHON) scripts/check_backend.py

smoke:
	LAB_LLM_BACKEND=fake $(PYTHON) -m harness.run

test:
	$(PYTHON) -m pytest -q

app:
	uvicorn testbed.app:app --reload

benchmark:
	$(PYTHON) -m benchmark.build

readme:
	$(PYTHON) scripts/update_readme.py

clean:
	rm -rf results/fake .pytest_cache
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
