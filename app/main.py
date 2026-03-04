from __future__ import annotations

import io
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


BASE_DIR = Path(__file__).resolve().parent.parent
RULES_PATH = BASE_DIR / "rules.yaml"

with RULES_PATH.open("r", encoding="utf-8") as f:
    rules = yaml.safe_load(f)

SCORES = rules["scores"]
REDLINES = rules["redlines"]
WEIGHTS = rules["weights"]
CALIBRATION_FACTOR = rules.get("scoring", {}).get("calibration_factor", 1.0)

# Map fields into four risk dimensions for weighted transparency.
DIMENSION_FIELDS = {
    "legal_risk": ["event_type", "regulation", "evidence_clarity"],
    "human_sensitivity": ["injury", "vulnerable_group"],
    "spread_risk": ["spread_speed", "sentiment", "kol_media", "trending"],
    "business_risk": ["business_impact", "preparedness"],
}
DIMENSION_MAX = {
    dim: sum(max(SCORES[field].values()) for field in fields)
    for dim, fields in DIMENSION_FIELDS.items()
}


class AssessRequest(BaseModel):
    event_type: str
    injury: str
    regulation: str
    vulnerable_group: str
    evidence_clarity: str
    spread_speed: str
    sentiment: str
    kol_media: str
    trending: str
    business_impact: str
    preparedness: str
    data_security_shutdown: bool = False
    injury_severity: str = Field(default="normal", description="normal | severe")


class ReportRequest(AssessRequest):
    company_name: str = "Client"
    incident_title: str = "Crisis Assessment Case"
    generated_by: str = "Crisis Engine MVP"


app = FastAPI(title="Crisis Assessment MVP", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


ACTION_LIST = {
    "L3": [
        "成立最小作战单元",
        "统一事实时间线",
        "决定发声主体",
        "准备极简声明",
        "建立舆情监测节奏",
    ],
    "L4": [
        "成立最小作战单元",
        "统一事实时间线",
        "决定发声主体",
        "准备极简声明",
        "建立舆情监测节奏",
        "监管沟通",
        "董事会授权",
        "外部法律团队",
    ],
}

FIELD_LABELS = {
    "event_type": "事件类型",
    "injury": "人员伤亡",
    "regulation": "监管介入",
    "vulnerable_group": "脆弱群体",
    "evidence_clarity": "证据清晰度",
    "spread_speed": "传播速度",
    "sentiment": "情绪强度",
    "kol_media": "KOL/媒体",
    "trending": "热搜范围",
    "business_impact": "业务影响",
    "preparedness": "组织准备度",
}


def calculate_field_scores(data: dict[str, Any]) -> dict[str, int]:
    field_scores: dict[str, int] = {}
    for field, options in SCORES.items():
        value = data.get(field)
        if value not in options:
            raise HTTPException(
                status_code=422,
                detail=f"Invalid value for '{field}': {value}. Allowed: {list(options.keys())}",
            )
        field_scores[field] = options[value]
    return field_scores


def calculate_dimension_scores(field_scores: dict[str, int]) -> dict[str, int]:
    return {
        dim: sum(field_scores[f] for f in fields)
        for dim, fields in DIMENSION_FIELDS.items()
    }


def calculate_weighted_score(dimension_scores: dict[str, int]) -> tuple[int, dict[str, float]]:
    normalized: dict[str, float] = {}
    weighted_sum = 0.0

    for dim, raw in dimension_scores.items():
        max_value = DIMENSION_MAX[dim]
        percent = (raw / max_value) * 100 if max_value else 0.0
        normalized[dim] = round(percent, 2)
        weighted_sum += percent * WEIGHTS.get(dim, 0.0)

    score = int(round(min(max(weighted_sum * CALIBRATION_FACTOR, 0.0), 100.0)))
    return score, normalized


def level_from_score(score: int) -> str:
    if score < 30:
        return "L1"
    if score < 60:
        return "L2"
    if score < 80:
        return "L3"
    return "L4"


def apply_redlines(level: str, data: AssessRequest) -> tuple[str, list[str]]:
    reasons: list[str] = []

    if data.injury == REDLINES["injury"]:
        reasons.append("人员伤亡红线")

    if data.regulation == REDLINES["regulation"]:
        reasons.append("监管介入红线")

    if data.event_type == "data_security" and data.data_security_shutdown == REDLINES["data_security_shutdown"]:
        reasons.append("数据安全+业务中断红线")

    if not reasons:
        return level, reasons

    # Redline rule: force at least L3.
    upgraded = "L3" if level in {"L1", "L2"} else level

    # Severe injury directly escalates to L4.
    if data.injury == "yes" and data.injury_severity == "severe":
        upgraded = "L4"

    return upgraded, reasons


def derive_key_triggers(field_scores: dict[str, int], top_n: int = 3) -> list[dict[str, Any]]:
    ranked = sorted(
        [(field, score) for field, score in field_scores.items() if score > 0],
        key=lambda x: x[1],
        reverse=True,
    )
    return [
        {"factor": FIELD_LABELS.get(field, field), "score": score}
        for field, score in ranked[:top_n]
    ]


def evaluate_assessment(data: AssessRequest) -> dict[str, Any]:
    payload = data.model_dump()
    field_scores = calculate_field_scores(payload)
    additive_score = min(sum(field_scores.values()), 100)
    dimension_scores = calculate_dimension_scores(field_scores)
    score, dimension_normalized = calculate_weighted_score(dimension_scores)

    base_level = level_from_score(score)
    final_level, redline_reasons = apply_redlines(base_level, data)
    triggers = derive_key_triggers(field_scores)
    actions = ACTION_LIST.get(final_level, [])

    return {
        "score": score,
        "additive_score": additive_score,
        "level": final_level,
        "base_level": base_level,
        "redline_triggered": bool(redline_reasons),
        "redline_reasons": redline_reasons,
        "dimension_scores": dimension_scores,
        "dimension_scores_normalized": dimension_normalized,
        "weights": WEIGHTS,
        "key_triggers": triggers,
        "action_list": actions,
    }


def build_pdf_report(data: ReportRequest, assessment: dict[str, Any]) -> bytes:
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    y = height - 50

    def line(text: str, size: int = 11, gap: int = 18) -> None:
        nonlocal y
        c.setFont("Helvetica", size)
        c.drawString(50, y, text)
        y -= gap

    c.setTitle("crisis_assessment_report")
    line("Crisis Assessment Report", size=18, gap=24)
    line(f"Company: {data.company_name}")
    line(f"Case: {data.incident_title}")
    line(f"Generated At: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    line(f"Generated By: {data.generated_by}", gap=24)

    line("Summary", size=14, gap=20)
    line(f"Risk Score: {assessment['score']} / 100")
    line(f"Crisis Level: {assessment['level']}")
    line(f"Base Level: {assessment['base_level']}")
    if assessment["redline_triggered"]:
        line(f"Redline Triggered: YES ({', '.join(assessment['redline_reasons'])})")
    else:
        line("Redline Triggered: NO")

    y -= 6
    line("Top Triggers", size=14, gap=20)
    triggers = assessment.get("key_triggers", [])
    if triggers:
        for item in triggers[:5]:
            line(f"- {item['factor']}: +{item['score']}")
    else:
        line("- None")

    y -= 6
    line("First-Hour Actions", size=14, gap=20)
    actions = assessment.get("action_list", [])
    if actions:
        for i, action in enumerate(actions, start=1):
            line(f"{i}. {action}")
    else:
        line("1. Continue monitoring")

    c.showPage()
    c.save()
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes


@app.get("/")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "crisis-assessment-mvp"}


@app.get("/rules")
def get_rules() -> dict[str, Any]:
    return rules


@app.post("/assess")
def assess(data: AssessRequest) -> dict[str, Any]:
    return evaluate_assessment(data)


@app.post("/assess/report")
def assess_report(data: ReportRequest) -> StreamingResponse:
    assessment = evaluate_assessment(data)
    pdf_bytes = build_pdf_report(data, assessment)
    filename = f"crisis_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"

    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


if (BASE_DIR / "static").exists():
    app.mount("/ui", StaticFiles(directory=BASE_DIR / "static", html=True), name="ui")
