"""FastAPI server for the CheXpert Labeler.

Accepts radiology reports via HTTP POST and returns classification labels.
"""
import re
import logging
import numpy as np
import bioc
from pathlib import Path
from typing import List, Optional
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, validator

from negbio.pipeline import text2bioc, ssplit
from stages import Extractor, Classifier, Aggregator
from constants import *

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Pydantic models for request / response
# ---------------------------------------------------------------------------

class ReportRequest(BaseModel):
    """Single or batch report labeling request."""
    reports: List[str] = Field(
        ...,
        description="List of radiology report texts to classify.",
    )

    @validator("reports")
    def reports_not_empty(cls, v):
        if len(v) == 0:
            raise ValueError("reports list must not be empty")
        return v

    class Config:
        schema_extra = {
            "example": {
                "reports": [
                    "Heart size normal and lungs are clear. No edema or pneumonia.",
                    "There is a large pleural effusion on the left."
                ]
            }
        }


class ReportLabel(BaseModel):
    """Classification result for a single report."""
    report: str
    labels: dict = Field(
        ...,
        description=(
            "Mapping of observation category to label value. "
            "1.0 = positive, 0.0 = negative, -1.0 = uncertain, "
            "null = not mentioned."
        )
    )


class LabelResponse(BaseModel):
    """Response containing labeled reports."""
    results: List[ReportLabel]
    count: int


# ---------------------------------------------------------------------------
# Application setup & NLP pipeline initialization
# ---------------------------------------------------------------------------

app = FastAPI(
    title="CheXpert Labeler API",
    description=(
        "NLP pipeline that extracts 14 radiological observations "
        "from free-text chest X-ray reports."
    ),
    version="1.0.0",
)

# Allow cross-origin requests (for browser-based clients)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Base directory for pattern/phrase files (same directory as this script)
BASE_DIR = Path(__file__).resolve().parent

# Pre-load NLP pipeline components at startup so they are ready for requests.
extractor = None   # type: Optional[Extractor]
classifier = None  # type: Optional[Classifier]
aggregator = None  # type: Optional[Aggregator]

# Text processing helpers (initialized in startup)
_punctuation_spacer = str.maketrans({key: "{} ".format(key) for key in ".,"})
_splitter = None  # type: Optional[ssplit.NegBioSSplitter]


@app.on_event("startup")
def load_pipeline():
    """Load the NLP pipeline components once at startup.

    IMPORTANT: All JPype/JVM initialization happens here in the main thread.
    The /label endpoint must be 'async def' so it also runs in the main thread,
    because JPype 0.6.3 cannot handle JNI calls from different threads.
    """
    global extractor, classifier, aggregator, _splitter

    logger.info("Loading CheXpert labeling pipeline...")

    _splitter = ssplit.NegBioSSplitter(newline=False)

    extractor = Extractor(
        mention_phrases_dir=BASE_DIR / "phrases" / "mention",
        unmention_phrases_dir=BASE_DIR / "phrases" / "unmention",
        verbose=False,
    )
    classifier = Classifier(
        pre_negation_uncertainty_path=BASE_DIR / "patterns" / "pre_negation_uncertainty.txt",
        negation_path=BASE_DIR / "patterns" / "negation.txt",
        post_negation_uncertainty_path=BASE_DIR / "patterns" / "post_negation_uncertainty.txt",
        verbose=False,
    )
    aggregator = Aggregator(CATEGORIES, verbose=False)

    # --- Warm up the JVM by running a dummy report through the full pipeline ---
    # This forces JPype to start the JVM in the main thread and caches Java classes.
    logger.info("Warming up JVM with a test report...")
    try:
        warmup_collection = bioc.BioCCollection()
        doc = text2bioc.text2document("warmup", "normal heart size")
        warmup_collection.add_document(_splitter.split_doc(doc))
        extractor.extract(warmup_collection)
        classifier.classify(warmup_collection)
        aggregator.aggregate(warmup_collection)
        logger.info("JVM warm-up complete.")
    except Exception:
        logger.exception("JVM warm-up failed (labeling may still work)")

    logger.info("Pipeline loaded successfully.")


# ---------------------------------------------------------------------------
# Helper: reuse Loader's cleaning logic without file I/O
# ---------------------------------------------------------------------------

def _clean_report(report):
    """Clean a single report text (mirrors loader.Loader.clean)."""
    lower_report = report.lower()
    corrected = re.sub("and/or", "or", lower_report)
    corrected = re.sub("(?<=[a-zA-Z])/(?=[a-zA-Z])", " or ", corrected)
    clean = corrected.replace("..", ".")
    clean = clean.translate(_punctuation_spacer)
    clean = " ".join(clean.split())
    clean = re.sub(r"\.\s+\.", ".", clean)
    return clean


def _reports_to_collection(reports):
    """Convert a list of report strings into a BioCCollection."""
    collection = bioc.BioCCollection()
    for i, report in enumerate(reports):
        clean = _clean_report(report)
        document = text2bioc.text2document(str(i), clean)
        split_document = _splitter.split_doc(document)
        collection.add_document(split_document)
    return collection


def _labels_to_dicts(labels):
    """Convert the numpy label matrix to a list of dicts."""
    result = []
    for row in labels:
        label_dict = {}
        for j, category in enumerate(CATEGORIES):
            val = row[j]
            if np.isnan(val):
                label_dict[category] = None
            else:
                label_dict[category] = float(val)
        result.append(label_dict)
    return result


# ---------------------------------------------------------------------------
# API endpoints
# ---------------------------------------------------------------------------

@app.get("/health")
def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "pipeline_loaded": extractor is not None,
    }


@app.post("/label", response_model=LabelResponse)
async def label_reports(request: ReportRequest):
    """Label one or more radiology reports.

    Accepts a JSON body with a list of report texts and returns
    classification labels for 14 radiological observation categories.

    IMPORTANT: This endpoint is 'async def' so it runs in the main thread.
    JPype 0.6.3 requires all JVM calls to happen in the thread that started
    the JVM (the main thread, during startup).

    **Label values:**
    - `1.0` — positive finding
    - `0.0` — negative (explicitly negated)
    - `-1.0` — uncertain
    - `null` — not mentioned
    """
    if extractor is None or classifier is None or aggregator is None:
        raise HTTPException(status_code=503, detail="Pipeline not loaded yet.")

    try:
        # Build BioCCollection from raw text (no file I/O).
        collection = _reports_to_collection(request.reports)

        # Run the NLP pipeline stages in order.
        extractor.extract(collection)
        classifier.classify(collection)
        labels = aggregator.aggregate(collection)

        # Convert numpy array to JSON-friendly dicts.
        label_dicts = _labels_to_dicts(labels)

        results = [
            ReportLabel(report=report, labels=ld)
            for report, ld in zip(request.reports, label_dicts)
        ]

        return LabelResponse(results=results, count=len(results))

    except Exception as e:
        logger.exception("Error labeling reports")
        raise HTTPException(status_code=500, detail=str(e))
