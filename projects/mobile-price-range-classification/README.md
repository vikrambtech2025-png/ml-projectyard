# Mobile Price Range Classification

Production-ready Gradio application for the **Mobile Price Range Classification** machine learning project.

## Overview

| Attribute | Value |
|---|---|
| Task type | tabular_classification |
| Model family | torch |
| Dataset | `iabhishekofficial/mobile-price-classification` |

> Part of [ML-ProjectYard](https://github.com/ashishsahu1/ML-ProjectYard) — 163
> independently deployed ML services, each with its own container, CI/CD and UI.

## Quickstart

```bash
# 1. install dependencies
pip install -r requirements.txt

# 2. fetch the dataset (requires a Kaggle credential for some datasets)
python scripts/fetch_data.py

# 3. train / export the model
python scripts/train.py

# 4. launch the interactive UI
python app.py
```

Open http://127.0.0.1:7860

## Docker

```bash
docker build -t mobile-price-range-classification .
docker run --rm -p 7860:7860 mobile-price-range-classification
```

The image runs as a non-root user with a healthcheck on the Gradio endpoint.

## Tests

```bash
python -m unittest discover -s tests -t .
```

## Project layout

```
app.py                 # Gradio UI (entrypoint)
src/                   # config, model registry, io utilities
scripts/               # fetch_data / train / predict
tests/                 # smoke tests
Dockerfile             # production image
requirements.txt
```

## Deploy

Single-host: see the Dockerfile. Kubernetes/Compose orchestration and the GHCR
pipeline live in the [monorepo `deploy/`](https://github.com/ashishsahu1/ML-ProjectYard/tree/main/deploy).
