# Gemini-based Vehicle Registration OCR

This repository implements a **Gemini-powered OCR pipeline** for extracting vehicle registration data and transforming it into a structured, production-ready payload.

The system is designed to work reliably in real-world conditions where:
- OCR results are often partial or noisy
- Downstream systems require deterministic, explainable data
- AI models behave closer to *re-rendering / interpretation engines* than rule-based extractors

---

## Overview

The pipeline extracts key vehicle data from Korean vehicle registration certificates using **Gemini image models**, then merges OCR results with an **authoritative vehicle lookup API (Autobegins)** to construct a CS-facing payload.

Vehicle Registration Image
→ Gemini OCR
→ Field Normalization
→ Vehicle Lookup API (e.g., Autobegins API)
→ Priority-based Data Merge
→ CS Payload

---

## Key Design Principles

### 1. OCR Is Best-Effort, Not Authoritative

OCR output is treated as:
- A **trigger** for downstream lookup (e.g. plate number, owner name)
- A **fallback source** when authoritative data is unavailable
- A **transparent snapshot** in failure cases

OCR alone is never assumed to be complete or fully reliable.

---

### 2. API-First, With Explicit Exceptions

Whenever available, **Vehicle Lookup API data is authoritative**.

However, some fields are:
- Explicitly allowed to fall back to OCR
- Or constructed as **composite fields** using both OCR and API data

All such exceptions are documented and intentional.

---

### 3. Failure Is a First-Class Outcome

This system does **not** hide failures.

If lookup fails due to:
- Low OCR confidence
- Missing trigger fields
- API errors or timeouts

The system returns:
- An explicit `FAILURE` status
- An **OCR-only payload** for CS visibility
- No partially trusted API data

---

### 4. Confidence-Aware Processing

OCR confidence is a core control signal.

- Default confidence threshold: **0.95**
- Below threshold:
  - API calls may be blocked
  - Fields may be flagged for manual verification
  - Payload status may downgrade to FAILURE

---

## What This Repository Contains

- Gemini OCR integration (image → structured fields)
- Field normalization logic
- Vehicle data merge rules
- CS payload construction
- Failure and exception handling logic
- Documentation as a **source of truth**

---

## What This Repository Does NOT Do

- OCR model training or fine-tuning
- Image preprocessing / enhancement research
- CS UI rendering or frontend logic
- “Magic” auto-correction without traceability

---

## Documentation

### 📄 Vehicle Data Mapping Specification

The authoritative data contract for this system is defined in:
docs/vehicle-data-mapping-specification.md
> If implementation behavior differs from the document,  
> **the document takes precedence**.

All changes to data mapping logic **must update the document first**.

---

## Typical Output

### Success

```json
{
  "status": "SUCCESS",
  "carNum": "12가3456",
  "ownerName": "홍길동",
  "makerName": "Hyundai",
  "regName": "Sonata",
  "year": "2021",
  "vin": "KMHXXXXXXX1234567"
}
```

### Failure (OCR-only)

```json
{
  "status": "FAILURE",
  "reason": "LOOKUP_FAILED",
  "source": "OCR",
  "payload": {
    "carNum": "12가3456",
    "ownerName": "홍길동",
    "year": "2021"
  }
}
```

---

## Why Gemini?

Gemini image models are treated here not as traditional OCR engines, but as:
> Semantic interpretation + conditional re-rendering systems

This repository reflects that reality by:

- Avoiding pixel-level assumptions
- Focusing on identity, structure, and validation
- Designing for variance and explainability
---
## Status

This project is under active development.

- OCR accuracy and confidence handling are continuously evaluated
- Mapping rules are versioned and auditable
- The system favors correctness and transparency over silent success
---
## Ownership & Contribution

- This repository reflects a production-oriented design approach developed by a planning team.
- All changes affecting data contracts require documentation updates
- Pull requests should reference the relevant spec version
---
## Summary

This project is not just an OCR implementation.
It is a **production-oriented vehicle data pipeline** designed to:

- Work with imperfect AI output
- Integrate authoritative external data
- Produce explainable, auditable results for CS operations

Accuracy > Assumptions
Explicit Rules > Implicit Behavior
Documentation > Tribal Knowledge

