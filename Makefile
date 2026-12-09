.PHONY: demo-data demo-data-fresh messages messages-test

# Load the synthetic sneaker store into the local Docker stack and check row counts.
# Own compose project sme_platform_dataset; ENV_FILE=platform/.env to target another stack.
demo-data:
	scripts/demo_data.sh

# Same, but drop that compose project's volumes first (fresh database).
demo-data-fresh:
	FRESH=1 scripts/demo_data.sh

# Labelled message dataset (10k, seed 2026) -> data/messages/generated/, stats.json, sample.jsonl.
messages:
	@test -f data/sneaker_dataset/products.csv || uv run --no-project --with numpy --with pandas \
		python data/sneaker_dataset/generate_sneaker_dataset.py data/sneaker_dataset
	python3 data/messages/generate_messages.py

messages-test:
	uv run --no-project --with pytest --with jsonschema pytest data/messages/tests -q
