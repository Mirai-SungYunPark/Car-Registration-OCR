# Vehicle Data Mapping Specification

**Document type** : Data Mapping Specification
**Date** : 2026-01-21  
**Author** : Ian  
**version** : 1.2
**Status** : Implemented

**OCR + Autobegins → CS Payload**

---

## Purpose

This document defines the **authoritative data contract** for constructing the CS payload by **merging OCR-extracted vehicle data with Autobegins vehicle lookup API data**.
Autobegins is referenced as a representative external vehicle lookup API.

```
OCR Result (partial)
→ Normalization
→ Vehicle Lookup API
→ Data Merge (priority-based)
→ CS Payload
```

> **If system behavior differs from this document, this document takes precedence.**

---

## Scope

This specification applies to:

* Vehicle registration OCR output
* Autobegins vehicle lookup API integration
* CS-facing vehicle data payload

Out of scope:

* OCR model implementation details
* Image preprocessing and enhancement
* CS UI rendering logic

---

## Data Source Policy (CRITICAL)

CS payload values are constructed by merging data from two sources:

| Source             | Role                                  |
| ------------------ | ------------------------------------- |
| **OCR**            | Trigger + partial data (best-effort)  |
| **Autobegins API** | **Authoritative vehicle data source** |

Some CS payload fields may be constructed using
both OCR and Autobegins API data.

In such cases, the field is not overridden by a single source,
but explicitly combined according to defined rules.

**Default Rule**

> Unless explicitly stated otherwise, **Autobegins API data takes precedence over OCR data**.

OCR data is used to:

* Trigger API calls (e.g., VIN)
* Provide fallback values
* Supplement fields not provided by the API

---

## High-Level Flow

1. OCR extracts raw vehicle fields from registration images
2. OCR fields are normalized into canonical keys
3. Normalized data is used to call Autobegins API
4. OCR data and API response are merged using priority rules
5. CS receives a validated vehicle profile or a structured failure response

---

## Core Field Mapping & Priority Table

`Required` indicates whether the field must be present
in the final CS payload.

| CS korean label | CS Payload Key          | OCR Field               | Autobegins Field | Priority  | Required | Notes                                                                     |
| :-------------- | ----------------------- | ----------------------- | ---------------- | --------- | -------- | ------------------------------------------------------------------------- |
| 자동차등록번호  | carNum                  | car_registration_number | -                | OCR       | O        | OCR car number required to trigger API                                    |
| 소유주명        | ownerName               | owner_name              | -                | OCR       | O        | OCR owner name required to trigger API                                    |
| 주소            | ownerAddress            | address2                | -                | OCR       | △        | it can be empty because of template differece                             |
| 차종            | carType                 | car_kind                | shapegubun         | API & OCR | O        | `carType` is constructed as `shapegubun`(`car_kind`) using both API and OCR |
| 용도            | usage                   | usage                   | -                | OCR       | O        | if OCR Confidence <= 0.95, highlight text to manual check                  |
| 제조사          | makerName               | -                       | makerName        | API       | O        | API authoritative                                                         |
| 차명            | regName                 | car_name                | regname          | API       | O        | car name based on car registration                                        |
| 세부명          | modelName               | -                       | seriesname       | API       | △        | Includes if API provides                                                  |
| 형식            | modelCode               | model_code              | -                | OCR       | O        | API does not provide                                                      |
| 연식            | year                    | manufacture_year        | year             | OCR       | O        | if OCR Confidence <= 0.95, use API data                                   |
| 차대번호        | vin                     | vin                     | vin              | API       | O        | car_identificate_number                                                   |
| 원동기형식      | engineModel             | engine_model            | -                | OCR       | O        | if OCR Confidence <= 0.95, highlight text to manual check                  |
| 연료            | fuel                    | -                       | fuel             | API       | O        | OCR does not have                                                         |
| 사용본거지      | registeredUsageLocation | address1                 | -                | OCR       | O        | if OCR Confidence <= 0.95, highlight text to manual check                  |

Note:
Field names referenced under "Autobegins Field" represent
logical identifiers used for mapping clarity.
They do not imply exposure of actual API specifications.

---

## Normalization Rules in OCR

### car_registration_number → `carNum`

* Remove spaces and hyphens
* Preserve Korean characters
* If OCR confidence < 0.95 → **do not call API** (return OCR result in payload)

### owner_name → `ownerName`

* Remove spaces
* Preserve Korean characters
* If OCR confidence < 0.95 → **do not call API** (return OCR result in payload)

### vin

* Remove all whitespace
* Convert to uppercase
* Must be exactly 17 characters

### car_name (OCR fallback for `regName`)

* Trim whitespace
* Remove manufacturer prefix if duplicated
* Preserve original casing

### manufacture_year (OCR fallback for `year`)

* Extract numeric year only
* Format: `YYYY`
* Reject implausible values
---

## Merge Rules (AUTHORITATIVE)

For each CS payload field:

1. If Autobegins API provides a valid value → **use API value**
2. If API value is missing → fall back to normalized OCR value **only if explicitly allowed**
3. If both are missing → omit field (optional) or return failure (required)

### OCR Fallback-Allowed Fields

OCR fallback is allowed **only** for:

* `regName`
* `year`

All other API-priority fields must not use OCR fallback unless explicitly added.

### Composite Fields (OCR + API)

The following CS payload fields are constructed
by combining OCR and API data, rather than applying
a strict override rule:

- `carType`: constructed as `(car_kind)`
  - `shapegubun` is sourced from Autobegins API
  - `car_kind` is sourced from OCR

carType represents a composite classification derived from
both registration type (car_kind) and administrative category (shapegubun).
In failure cases, `carType` is populated using OCR `car_kind` only.

### Trigger Fields (Block API Call)

If missing or below confidence threshold:

* `carNum`
* `ownerName`

### Identity / Validation Critical

* `vin` must pass format validation (17 chars, uppercase)

---

## Vehicle Lookup API Rules

### Request

* Only normalized fields may be sent
* Raw OCR values must not be passed directly
* API call requires valid trigger fields: `carNum`, `ownerName`

### Response Handling Priority

1. Autobegins API response
2. Normalized OCR fallback (explicitly allowed only)
3. Unknown / empty

In case of conflict, **API response always wins**.

---

## CS Payload Definition

### Success Payload (Example)

```json
{
  "status": "SUCCESS",
  "carNum": "12가3456",
  "ownerName": "홍길동",
  "ownerAddress": "서울특별시 ...",
  "carType": "SUV(대형 승용)",
  "usage": "자가용",
  "makerName": "Hyundai",
  "regName": "Sonata",
  "modelName": "The New Sonata",
  "modelCode": "DN8",
  "year": "2021",
  "vin": "KMHXXXXXXX1234567",
  "engineModel": "G4KM",
  "fuel": "GASOLINE",
  "registeredUsageLocation": "서울특별시 ..."
}
```

---

### Failure Payload (Example)

```json
{
  "status": "FAILURE",
  "reason": "LOOKUP_FAILED",
  "source": "OCR",
  "payload": {
    "carNum": "12가3456",
    "ownerName": "홍길동",
    "carType": "승용",
    "year": "2021",
    "vin": "KMHXXXXXXX1234567"
  }
}

```

---
## Failure Case Data Policy (IMPORTANT)

If the vehicle lookup process fails,
the CS payload must be constructed using **OCR data only**.

Failure cases include:
- Trigger field confidence below threshold
- VIN missing or invalid
- Autobegins API error (404, timeout, 503)
- Explicit lookup rejection

In failure cases:
- No API-derived fields are included
- OCR-normalized values are returned as-is
- Payload status must clearly indicate FAILURE

----

## Failure & Exception Handling

| Scenario                               | Action                                        |
| -------------------------------------- | --------------------------------------------- |
| Trigger field missing / low confidence | Skip API call, return failure                 |
| VIN invalid                            | Skip API call, return failure                 |
| API 404                                | Return `VEHICLE_NOT_FOUND`                    |
| API timeout / 503                      | Return `LOOKUP_TEMPORARY_FAILURE` (retryable) |
| OCR/API mismatch                       | API data takes precedence                     |

---

## Logging Requirements

Each request must log:

* OCR raw fields
* Normalized fields
* API request payload
* API response status
* Final CS payload

Sensitive values (VIN, plate, owner name/address) must be masked in logs.

---

## Versioning & Ownership

This specification is maintained alongside the implementation
to ensure traceability and correctness.

All logic changes affecting data mapping must:

1. Update this document first
2. Reference the change in commit messages
3. Preserve backward compatibility

---

## Summary

This document defines a **priority-based merge model** where:

* OCR provides trigger + partial best-effort inputs
* Autobegins API provides authoritative vehicle data
* CS payload represents a merged, validated vehicle profile

**This document is the source of truth.**
