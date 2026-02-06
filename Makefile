.PHONY: venv install dev build publish-test publish clean

venv:
	uv venv

install:
	uv pip install -r requirements.txt
	uv pip install -e .

dev:
	uv pip install -r requirements-dev.txt

build:
	uv run python -m build

publish-test:
	uv run twine upload --repository testpypi dist/*

publish:
	uv run twine upload dist/*

clean:
	rm -rf dist build .pytest_cache .mypy_cache