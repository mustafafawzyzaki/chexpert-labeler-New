# CheXpert Labeler — Build & Deploy Guide

The **CheXpert Labeler** is an NLP pipeline that extracts 14 radiological observations from free-text chest X-ray reports. It relies on [NegBio](https://github.com/ncbi-nlp/NegBio), Stanford CoreNLP, BLLIP Parser, and NLTK.

| Path | Best For |
|---|---|
| **Docker HTTP API** (recommended) | Production deployment & integration |
| **Native / venv** | Development & debugging |

> [!IMPORTANT]
> Docker is strongly recommended for production use. The native path requires Java, a C++ compiler (for bllipparser), and several NLP model downloads.

---

## Option 1 — Docker HTTP API Server (Recommended)

The project includes a **FastAPI server** (`api.py`) that accepts reports via HTTP POST and returns classification labels as JSON.

### Step 1 — Build the API Image

```shell
cd /home/ubuntu/chexpert-labeler-new
docker build -f Dockerfile.api -t chexpert-labeler-api:latest .
```

> [!NOTE]
> The first build takes **15–30 minutes** because it:
> 1. Creates the `chexpert-label` Conda environment
> 2. Downloads NLTK data (`universal_tagset`, `punkt`, `wordnet`)
> 3. Downloads the BLLIP `GENIA+PubMed` parsing model (~150 MB)
> 4. Downloads & caches **Stanford CoreNLP** (~500 MB)
>
> Subsequent builds use Docker layer caching and are much faster.

### Step 2 — Run the API Server

```shell
docker run -d \
  --name chexpert-api \
  -p 8011:8000 \
  chexpert-labeler-api:latest
```

The server starts on **http://localhost:8000**.

> [!NOTE]
> The pipeline takes a few seconds to load after the container starts. Use the `/health` endpoint to verify readiness.

### Step 3 — Send Reports via HTTP POST

#### Request Format

```
POST http://localhost:8000/label
Content-Type: application/json
```

```json
{
  "reports": [
    "Your radiology report text here",
    "Another report text (for batch processing)"
  ]
}
```

#### Single Report Example

```shell
curl -X POST http://localhost:8000/label \
  -H "Content-Type: application/json" \
  -d '{
    "reports": [
      "Heart size normal and lungs are clear. No edema or pneumonia. No effusion"
    ]
  }'
```

#### Batch Reports Example

```shell
curl -X POST http://localhost:8000/label \
  -H "Content-Type: application/json" \
  -d '{
    "reports": [
      "Heart size normal and lungs are clear. No edema or pneumonia.",
      "There is a large pleural effusion on the left.",
      "Stable mild cardiomegaly. Hyperexpanded but clear lungs."
    ]
  }'
```

### Response Format

```json
{
  "results": [
    {
      "report": "Heart size normal and lungs are clear. No edema or pneumonia.",
      "labels": {
        "No Finding": 1.0,
        "Enlarged Cardiomediastinum": null,
        "Cardiomegaly": 0.0,
        "Lung Lesion": null,
        "Lung Opacity": null,
        "Edema": 0.0,
        "Consolidation": null,
        "Pneumonia": 0.0,
        "Atelectasis": null,
        "Pneumothorax": null,
        "Pleural Effusion": null,
        "Pleural Other": null,
        "Fracture": null,
        "Support Devices": null
      }
    }
  ],
  "count": 1
}
```

#### Label Values

| Value | Meaning |
|-------|---------|
| `1.0` | Positive finding |
| `0.0` | Negative (explicitly negated) |
| `-1.0` | Uncertain |
| `null` | Not mentioned in the report |

### API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/health` | Health check — confirms pipeline is loaded |
| `POST` | `/label` | Label one or more radiology reports |
| `GET` | `/docs` | Interactive Swagger UI documentation |

### Health Check

```shell
curl http://localhost:8000/health
```

```json
{"status": "healthy", "pipeline_loaded": true}
```

### Stop the API Server

```shell
docker stop chexpert-api
```

---

## Option 2 — Native / Local Build (Ubuntu)

### Prerequisites
- Ubuntu 20.04+ (or similar Debian-based distro)
- Python 3.10+ with `python3-venv`
- Java JRE (for Stanford CoreNLP): `sudo apt install default-jre`
- Git
- Build tools: `sudo apt install build-essential`

### Step 1 — Clone NegBio

```shell
cd /home/ubuntu/chexpert-labeler-new
git clone https://github.com/ncbi-nlp/NegBio.git
export PYTHONPATH=$(pwd)/NegBio:$PYTHONPATH
```

### Step 2 — Create Virtual Environment

```shell
cd /home/ubuntu/chexpert-labeler-new
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Key dependencies installed (see `requirements.txt`):

| Package | Purpose |
|---|---|
| nltk | Tokenization, tagging |
| bllipparser | Constituency parsing (GENIA model) |
| pandas | CSV I/O |
| numpy | Numerical operations |
| networkx | NegBio graph processing |
| lxml | BioC XML handling |
| bioc | BioC format support |
| tqdm | Progress bars |
| fastapi | HTTP API server |
| uvicorn | ASGI server for FastAPI |

### Step 3 — Download NLP Models

```shell
python -m nltk.downloader universal_tagset punkt wordnet

python -c "from bllipparser import RerankingParser; RerankingParser.fetch_and_load('GENIA+PubMed')"
```

### Step 4 — Run the API Server Locally

```shell
uvicorn api:app --host 0.0.0.0 --port 8000
```

Then send requests to `http://localhost:8000/label` (see Option 1 for request format).

> [!TIP]
> The first run will automatically download and cache **Stanford CoreNLP**. Subsequent runs are faster.

---

## What Happens Inside the Pipeline

```mermaid
flowchart LR
    A["HTTP POST /label"] --> B["Clean & Tokenize"]
    B --> C["Extractor: find mentions via NegBio + CoreNLP"]
    C --> D["Classifier: negation & uncertainty"]
    D --> E["Aggregator: per-report labels"]
    E --> F["JSON Response"]
```

---

## Docker Compose

```yaml
version: "3.8"
services:
  labeler-api:
    build:
      context: .
      dockerfile: Dockerfile.api
    ports:
      - "8000:8000"
    restart: unless-stopped
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
      interval: 30s
      timeout: 10s
      retries: 3
```

---

## Cloud Deployment
- **AWS**: Push image to ECR → run as ECS task or Fargate
- **Azure**: Push to ACR → run as Azure Container Instance
- **GCP**: Push to Artifact Registry → run on Cloud Run or GKE

---

## Troubleshooting

| Issue | Solution |
|---|---|
| `pip install bllipparser` fails | Install build tools: `sudo apt install build-essential` |
| `Java not found` / CoreNLP error | Ensure `default-jre` is installed: `sudo apt install default-jre` |
| Out of memory during labeling | Reduce batch size or send fewer reports per request |
| Docker build hangs at CoreNLP download | Check network/proxy settings; CoreNLP is ~500 MB |
| `bllipparser` import error | Ensure GENIA model was downloaded and venv is activated |
| `python` command not found | Use `python3` or install: `sudo apt install python-is-python3` |
| API returns 503 "Pipeline not loaded" | Wait a few seconds after container start for model loading |
| Port 8000 already in use | Stop other services or use `-p 9000:8000` to map a different port |
