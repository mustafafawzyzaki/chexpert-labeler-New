# CheXpert Labeler — API Integration Guide

> **Version:** 1.0.0  
> **Protocol:** HTTP / REST + JSON  
> **Last Updated:** May 2026

---

## Table of Contents

1. [Overview](#overview)
2. [Base URL](#base-url)
3. [Authentication](#authentication)
4. [Endpoints](#endpoints)
   - [Health Check — `GET /health`](#1-health-check)
   - [Label Reports — `POST /label`](#2-label-reports)
   - [Interactive Docs — `GET /docs`](#3-interactive-docs)
5. [Observation Categories](#observation-categories)
6. [Label Values](#label-values)
7. [Error Handling](#error-handling)
8. [Rate Limiting & Best Practices](#rate-limiting--best-practices)
9. [Code Examples](#code-examples)
   - [cURL](#curl)
   - [Python](#python)
   - [JavaScript / Node.js](#javascript--nodejs)
10. [FAQ](#faq)

---

## Overview

The **CheXpert Labeler API** is an NLP microservice that extracts **14 radiological observation categories** from free-text chest X-ray reports. For each report you submit, the API returns a structured set of labels indicating whether each observation is **positive**, **negative**, **uncertain**, or **not mentioned**.

```
┌─────────────────┐       JSON POST        ┌─────────────────────┐       JSON Response
│  Your System    │  ──────────────────►    │  CheXpert Labeler   │  ──────────────────►  Structured Labels
│  (Client)       │   { "reports": [...] }  │  API Server         │    { "results": [...] }
└─────────────────┘                         └─────────────────────┘
```

---

## Base URL

```
http://<HOST>:<PORT>
```

Replace `<HOST>` and `<PORT>` with the values provided by the team hosting the service. The default port is **8000**.

| Environment | Example Base URL |
|---|---|
| Local / Docker | `http://localhost:8000` |
| Staging | `http://staging-labeler.example.com:8000` |
| Production | `https://labeler-api.example.com` |

> [!NOTE]
> All example requests in this guide use `http://localhost:8000` as the base URL. Replace it with your actual deployment URL.

---

## Authentication

The API currently **does not require authentication**. If a reverse proxy or API gateway is placed in front of the service, follow the authentication instructions provided by the hosting team (e.g., API key in headers, OAuth bearer token, etc.).

---

## Endpoints

### 1. Health Check

Verifies that the API server is running and the NLP pipeline has been fully loaded.

| | |
|---|---|
| **Method** | `GET` |
| **Path** | `/health` |
| **Content-Type** | — |
| **Request Body** | None |

#### Response

```json
{
  "status": "healthy",
  "pipeline_loaded": true
}
```

| Field | Type | Description |
|---|---|---|
| `status` | `string` | Always `"healthy"` if the server is responding. |
| `pipeline_loaded` | `boolean` | `true` once the NLP models are loaded and the service is ready to label reports. `false` during the initial startup window (typically a few seconds). |

> [!IMPORTANT]
> After the service starts, the NLP pipeline takes a few seconds to initialize. **Do not send labeling requests until `pipeline_loaded` is `true`.** If you call `/label` before the pipeline is ready, you will receive a `503 Service Unavailable` error.

---

### 2. Label Reports

Submit one or more radiology report texts and receive structured classification labels.

| | |
|---|---|
| **Method** | `POST` |
| **Path** | `/label` |
| **Content-Type** | `application/json` |

#### Request Body

```json
{
  "reports": [
    "Free-text radiology report #1",
    "Free-text radiology report #2"
  ]
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `reports` | `string[]` | **Yes** | A non-empty list of radiology report texts to classify. Each element is the full text of one report. |

#### Response Body

```json
{
  "results": [
    {
      "report": "Free-text radiology report #1",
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

| Field | Type | Description |
|---|---|---|
| `results` | `object[]` | Array of labeling results, one per submitted report, in the same order as the input. |
| `results[].report` | `string` | The original report text that was labeled (echoed back). |
| `results[].labels` | `object` | A map of the 14 observation categories to their label values (see [Label Values](#label-values)). |
| `count` | `integer` | Total number of labeled reports in the response. |

---

### 3. Interactive Docs

The API ships with auto-generated interactive documentation powered by Swagger UI.

| | |
|---|---|
| **Method** | `GET` |
| **Path** | `/docs` |

Open this URL in a browser to explore the API schema, test requests interactively, and view the full OpenAPI specification.

---

## Observation Categories

The API classifies each report across the following **14 categories**:

| # | Category | Description |
|---|---|---|
| 1 | **No Finding** | No abnormal findings detected |
| 2 | **Enlarged Cardiomediastinum** | Widening of the mediastinal silhouette |
| 3 | **Cardiomegaly** | Enlargement of the heart |
| 4 | **Lung Lesion** | Focal abnormality in the lung parenchyma |
| 5 | **Lung Opacity** | General opacification in the lungs |
| 6 | **Edema** | Pulmonary edema / fluid in the lungs |
| 7 | **Consolidation** | Airspace consolidation |
| 8 | **Pneumonia** | Infectious consolidation / pneumonia |
| 9 | **Atelectasis** | Partial or complete lung collapse |
| 10 | **Pneumothorax** | Air in the pleural space |
| 11 | **Pleural Effusion** | Fluid in the pleural space |
| 12 | **Pleural Other** | Other pleural abnormalities |
| 13 | **Fracture** | Bone fracture visible on chest X-ray |
| 14 | **Support Devices** | Lines, tubes, or other support devices |

---

## Label Values

Each observation category receives one of four possible values:

| Value | Type | Meaning |
|---|---|---|
| `1.0` | `number` | **Positive** — the observation was found / mentioned affirmatively. |
| `0.0` | `number` | **Negative** — the observation was explicitly negated (e.g., "no edema"). |
| `-1.0` | `number` | **Uncertain** — the report expresses uncertainty (e.g., "possible pneumonia"). |
| `null` | `null` | **Not Mentioned** — the category was not discussed in the report. |

> [!TIP]
> When building downstream logic, treat `null` values as "no information available" rather than negative. A finding that is not mentioned is clinically different from one that is explicitly excluded.

---

## Error Handling

The API uses standard HTTP status codes. All error responses include a JSON body with a `detail` field.

### Error Response Format

```json
{
  "detail": "Human-readable error message"
}
```

### Status Codes

| Status Code | Meaning | When It Occurs |
|---|---|---|
| `200 OK` | Success | Request was processed successfully. |
| `422 Unprocessable Entity` | Validation error | Invalid request body (e.g., missing `reports` field, empty reports list, wrong data type). |
| `503 Service Unavailable` | Pipeline not ready | The NLP pipeline has not finished loading. Retry after a few seconds. |
| `500 Internal Server Error` | Processing error | An unexpected error occurred during report labeling. |

### 422 Validation Error Detail

When a validation error occurs, the response body contains more specific information:

```json
{
  "detail": [
    {
      "loc": ["body", "reports"],
      "msg": "field required",
      "type": "value_error.missing"
    }
  ]
}
```

> [!WARNING]
> If you receive a `503` response, **do not retry immediately in a tight loop**. Wait 2–5 seconds and check the `/health` endpoint before retrying.

---

## Rate Limiting & Best Practices

### Batch Processing

- The `/label` endpoint supports **batch requests**. Send multiple reports in a single request to reduce overhead.
- There is no hard limit on the number of reports per request, but **large batches consume more memory**. Recommended batch size: **10–50 reports per request**.

### Performance Tips

| Tip | Detail |
|---|---|
| **Use batching** | Sending 50 reports in one request is faster than 50 individual requests. |
| **Keep reports concise** | The NLP pipeline processes faster on shorter texts. Only send the relevant radiology narrative (e.g., the "Findings" and "Impression" sections). |
| **Poll `/health` on startup** | Before sending your first labeling request, ensure `pipeline_loaded` is `true`. |
| **Implement retries with backoff** | Use exponential backoff (e.g., 1s, 2s, 4s) for `500` or `503` errors. |
| **Reuse HTTP connections** | Use persistent connections (HTTP keep-alive) if sending multiple sequential requests. |

---

## Code Examples

### cURL

#### Single Report

```bash
curl -X POST http://localhost:8000/label \
  -H "Content-Type: application/json" \
  -d '{
    "reports": [
      "Heart size normal and lungs are clear. No edema or pneumonia. No effusion."
    ]
  }'
```

#### Batch of Reports

```bash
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

#### Health Check

```bash
curl http://localhost:8000/health
```

---

### Python

```python
import requests

BASE_URL = "http://localhost:8000"

# --- Health check ---
health = requests.get(f"{BASE_URL}/health")
print(health.json())
# {"status": "healthy", "pipeline_loaded": true}

# --- Label a single report ---
response = requests.post(
    f"{BASE_URL}/label",
    json={
        "reports": [
            "Heart size normal and lungs are clear. No edema or pneumonia."
        ]
    },
)
response.raise_for_status()
data = response.json()

for result in data["results"]:
    print(f"Report: {result['report'][:60]}...")
    for category, label in result["labels"].items():
        if label is not None:
            print(f"  {category}: {label}")
```

#### Python with Retries (Production)

```python
import requests
import time

BASE_URL = "http://localhost:8000"

def wait_for_pipeline(timeout=60):
    """Block until the pipeline is ready or timeout."""
    start = time.time()
    while time.time() - start < timeout:
        try:
            r = requests.get(f"{BASE_URL}/health", timeout=5)
            if r.ok and r.json().get("pipeline_loaded"):
                return True
        except requests.ConnectionError:
            pass
        time.sleep(2)
    raise TimeoutError("Pipeline did not become ready in time.")

def label_reports(reports, retries=3, backoff=2):
    """Label reports with exponential backoff retry."""
    for attempt in range(retries):
        try:
            r = requests.post(
                f"{BASE_URL}/label",
                json={"reports": reports},
                timeout=120,
            )
            r.raise_for_status()
            return r.json()
        except (requests.HTTPError, requests.ConnectionError) as e:
            if attempt < retries - 1:
                time.sleep(backoff ** (attempt + 1))
            else:
                raise

# Usage
wait_for_pipeline()
result = label_reports([
    "Heart size normal and lungs are clear.",
    "Large left pleural effusion."
])
print(result)
```

---

### JavaScript / Node.js

```javascript
const BASE_URL = "http://localhost:8000";

// --- Health check ---
async function checkHealth() {
  const res = await fetch(`${BASE_URL}/health`);
  return res.json();
}

// --- Label reports ---
async function labelReports(reports) {
  const res = await fetch(`${BASE_URL}/label`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ reports }),
  });

  if (!res.ok) {
    const error = await res.json();
    throw new Error(`API error ${res.status}: ${error.detail}`);
  }

  return res.json();
}

// --- Example usage ---
(async () => {
  // Wait for pipeline
  let health = await checkHealth();
  console.log("Health:", health);

  // Label reports
  const result = await labelReports([
    "Heart size normal and lungs are clear. No edema or pneumonia.",
    "There is a large pleural effusion on the left.",
  ]);

  console.log(`Labeled ${result.count} report(s)`);
  for (const r of result.results) {
    console.log(`\nReport: ${r.report.substring(0, 60)}...`);
    for (const [category, label] of Object.entries(r.labels)) {
      if (label !== null) {
        console.log(`  ${category}: ${label}`);
      }
    }
  }
})();
```

---

## FAQ

### How long does it take to process a request?

The first request after startup may take a few extra seconds due to JVM warm-up. Subsequent requests typically complete in **1–5 seconds** depending on the number and length of reports.

### Is there a maximum number of reports per request?

There is no hard limit. However, each report is processed through a multi-stage NLP pipeline that uses Java/JVM under the hood. For optimal performance, keep batches under **50 reports** per request.

### What format should the report text be in?

Plain text. Send the raw narrative text of the radiology report (typically the "Findings" and/or "Impression" sections). The API handles lowercasing, punctuation normalization, and tokenization internally. No pre-processing is needed on your side.

### Can I send reports in languages other than English?

No. The NLP pipeline is trained on English-language radiology reports only.

### Does the API store my reports?

No. Reports are processed in memory and **not persisted**. Once the response is returned, no copy of the report is retained by the API.

### What happens if I send an empty report?

An empty string `""` is a valid report and will be processed — it will return `null` for all 14 categories (since nothing was mentioned).

### How can I test the API without code?

Open `http://<HOST>:<PORT>/docs` in your browser to use the interactive **Swagger UI**. You can compose and send requests directly from the browser.

### Is the API thread-safe?

The API handles one labeling request at a time on the main thread (due to JVM constraints). Concurrent requests are queued and processed sequentially. If you need higher throughput, deploy multiple container instances behind a load balancer.

---

> **Questions?** Contact the API hosting team for deployment-specific details such as the base URL, network access, and any additional security configuration.
