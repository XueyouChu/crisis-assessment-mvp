# Crisis Assessment MVP v1

Quick deploy today: see `DEPLOY_TODAY.md`.

## Run

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

- API docs: http://127.0.0.1:8000/docs
- Minimal UI: http://127.0.0.1:8000/ui

## Main endpoint

`POST /assess`

Example payload:

```json
{
  "event_type": "product_quality",
  "injury": "no",
  "regulation": "possible",
  "vulnerable_group": "no",
  "evidence_clarity": "medium",
  "spread_speed": "high",
  "sentiment": "high",
  "kol_media": "strong",
  "trending": "national",
  "business_impact": "possible",
  "preparedness": "low",
  "data_security_shutdown": false
}
```

Example (current weighted model) expected key output:

```json
{
  "score": 68,
  "level": "L3"
}
```

## PDF export

`POST /assess/report`

- Request body: same as `/assess`, plus optional:
  - `company_name`
  - `incident_title`
  - `generated_by`
- Response: `application/pdf` (downloadable one-page report)
