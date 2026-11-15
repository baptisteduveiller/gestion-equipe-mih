from collections import defaultdict
from datetime import date

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import HIDDEN_TABS
from app.database import get_db
from app.templating import templates
from app.models.finance import RevenueForecast
from app.models.project import Project
from app.models.user import User
from app.services.auth import require_user
from app.services.current_project import get_current_project

router = APIRouter()

DEVIATION_THRESHOLD = 0.15


class ForecastCreate(BaseModel):
    label: str
    quantity: float = 1
    unit_price: float = 0
    expected_date: date


@router.get("/finances", response_class=HTMLResponse)
def finances_page(
    request: Request,
    user: User = Depends(require_user),
    project: Project = Depends(get_current_project),
):
    if "finances" in HIDDEN_TABS:
        return RedirectResponse(url="/app", status_code=303)
    return templates.TemplateResponse(
        "workspace/finances.html",
        {"request": request, "user": user, "current_project": project, "active_tab": "finances"},
    )


@router.get("/api/finance/summary")
def finance_summary(db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    totals = {"cost_estimated": 0.0, "cost_actual": 0.0, "revenue_estimated": 0.0, "revenue_actual": 0.0}
    by_category = defaultdict(lambda: {"cost_estimated": 0.0, "cost_actual": 0.0, "revenue_estimated": 0.0, "revenue_actual": 0.0})

    for task in project.tasks:
        cat_name = task.category.name if task.category else "Sans catégorie"
        for field in totals:
            value = getattr(task, field) or 0
            totals[field] += value
            by_category[cat_name][field] += value

    totals["balance_estimated"] = totals["revenue_estimated"] - totals["cost_estimated"]
    totals["balance_actual"] = totals["revenue_actual"] - totals["cost_actual"]

    category_rows = []
    alerts = []
    for name, vals in by_category.items():
        row = {"category": name, **vals}
        row["balance_estimated"] = vals["revenue_estimated"] - vals["cost_estimated"]
        row["balance_actual"] = vals["revenue_actual"] - vals["cost_actual"]
        category_rows.append(row)
        if vals["cost_estimated"] > 0 and vals["cost_actual"] > 0:
            deviation = abs(vals["cost_actual"] - vals["cost_estimated"]) / vals["cost_estimated"]
            if deviation > DEVIATION_THRESHOLD:
                alerts.append({
                    "category": name,
                    "cost_estimated": vals["cost_estimated"],
                    "cost_actual": vals["cost_actual"],
                    "deviation_percent": round(deviation * 100, 1),
                })

    category_rows.sort(key=lambda r: r["category"])
    return {"totals": totals, "by_category": category_rows, "alerts": alerts}


@router.get("/api/finance/balance-curve")
def balance_curve(db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    estimated_points: dict[str, float] = defaultdict(float)
    actual_points: dict[str, float] = defaultdict(float)

    for task in project.tasks:
        d = (task.end_date or task.start_date)
        if d:
            iso = d.isoformat()
            if task.cost_estimated:
                estimated_points[iso] -= task.cost_estimated
            if task.revenue_estimated:
                estimated_points[iso] += task.revenue_estimated
            if task.cost_actual:
                actual_points[iso] -= task.cost_actual
            if task.revenue_actual:
                actual_points[iso] += task.revenue_actual

    for forecast in project.revenue_forecasts:
        estimated_points[forecast.expected_date.isoformat()] += forecast.amount

    def to_cumulative_series(points: dict[str, float]):
        if not points:
            return []
        series = []
        running = 0.0
        for d in sorted(points.keys()):
            running += points[d]
            series.append({"date": d, "balance": round(running, 2)})
        return series

    return {
        "estimated": to_cumulative_series(estimated_points),
        "actual": to_cumulative_series(actual_points),
        "today": date.today().isoformat(),
    }


@router.get("/api/finance/forecasts")
def list_forecasts(db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    return [
        {"id": f.id, "label": f.label, "quantity": f.quantity, "unit_price": f.unit_price,
         "amount": f.amount, "expected_date": f.expected_date.isoformat()}
        for f in sorted(project.revenue_forecasts, key=lambda f: f.expected_date)
    ]


@router.post("/api/finance/forecasts")
def create_forecast(payload: ForecastCreate, db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    f = RevenueForecast(project_id=project.id, **payload.model_dump())
    db.add(f)
    db.commit()
    db.refresh(f)
    return {"id": f.id, "label": f.label, "quantity": f.quantity, "unit_price": f.unit_price,
            "amount": f.amount, "expected_date": f.expected_date.isoformat()}


@router.delete("/api/finance/forecasts/{forecast_id}")
def delete_forecast(forecast_id: int, db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    f = db.get(RevenueForecast, forecast_id)
    if f and f.project_id == project.id:
        db.delete(f)
        db.commit()
    return {"ok": True}


@router.get("/finances/export.xlsx")
def export_finances_xlsx(db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    if "finances" in HIDDEN_TABS:
        return RedirectResponse(url="/app", status_code=303)
    import io
    from fastapi.responses import StreamingResponse
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Finances"
    ws.append(["Catégorie", "Tâche", "Coût estimé", "Coût réel", "Revenu estimé", "Revenu réel"])
    for task in sorted(project.tasks, key=lambda t: (t.category.name if t.category else "", t.order_index)):
        if not any([task.cost_estimated, task.cost_actual, task.revenue_estimated, task.revenue_actual]):
            continue
        ws.append([
            task.category.name if task.category else "",
            task.name,
            task.cost_estimated or 0,
            task.cost_actual or 0,
            task.revenue_estimated or 0,
            task.revenue_actual or 0,
        ])

    summary = finance_summary(db=db, user=user, project=project)
    ws2 = wb.create_sheet("Résumé")
    ws2.append(["Total", "Estimé", "Réel"])
    ws2.append(["Coûts", summary["totals"]["cost_estimated"], summary["totals"]["cost_actual"]])
    ws2.append(["Revenus", summary["totals"]["revenue_estimated"], summary["totals"]["revenue_actual"]])
    ws2.append(["Solde", summary["totals"]["balance_estimated"], summary["totals"]["balance_actual"]])

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    filename = f"finances_{project.name.replace(' ', '_')}.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/finances/export.pdf")
def export_finances_pdf(db: Session = Depends(get_db), user: User = Depends(require_user), project: Project = Depends(get_current_project)):
    if "finances" in HIDDEN_TABS:
        return RedirectResponse(url="/app", status_code=303)
    import io
    from fastapi.responses import StreamingResponse
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import cm

    summary = finance_summary(db=db, user=user, project=project)
    styles = getSampleStyleSheet()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4)
    elements = [Paragraph(f"Tableau de bord financier — {project.name}", styles["Title"]), Spacer(1, 0.5 * cm)]

    totals = summary["totals"]
    data = [["", "Estimé", "Réel"],
            ["Coûts", f"{totals['cost_estimated']:.0f} €", f"{totals['cost_actual']:.0f} €"],
            ["Revenus", f"{totals['revenue_estimated']:.0f} €", f"{totals['revenue_actual']:.0f} €"],
            ["Solde", f"{totals['balance_estimated']:.0f} €", f"{totals['balance_actual']:.0f} €"]]
    t = Table(data, colWidths=[6 * cm, 5 * cm, 5 * cm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2563eb")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
    ]))
    elements.append(t)
    elements.append(Spacer(1, 1 * cm))
    elements.append(Paragraph("Répartition par catégorie", styles["Heading2"]))

    cat_data = [["Catégorie", "Coût est.", "Coût réel", "Revenu est.", "Revenu réel"]]
    for row in summary["by_category"]:
        cat_data.append([
            row["category"], f"{row['cost_estimated']:.0f}", f"{row['cost_actual']:.0f}",
            f"{row['revenue_estimated']:.0f}", f"{row['revenue_actual']:.0f}",
        ])
    t2 = Table(cat_data, colWidths=[5 * cm, 3 * cm, 3 * cm, 3 * cm, 3 * cm])
    t2.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2563eb")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
    ]))
    elements.append(t2)

    doc.build(elements)
    buf.seek(0)
    filename = f"finances_{project.name.replace(' ', '_')}.pdf"
    return StreamingResponse(buf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{filename}"'})
