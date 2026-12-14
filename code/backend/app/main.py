from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from fastapi.responses import JSONResponse

from .algorithms.analysis import analyze_report, confirmed_report
from .algorithms.extraction import extract_report
from .algorithms.generation import attach_confirmed_details, generate_draft
from .algorithms.retrieval import rank_by_incident
from .database import get_db
from .models import RepairReport, WorkOrder
from .schemas import DraftFields, DraftRequest, ExtractRequest, Priority, ReportCreate, ReportOut, SearchRequest, WorkOrderCreate, WorkOrderOut, WorkOrderStatus, WorkOrderStatusUpdate


app = FastAPI(title="校园报修归并与工单生成系统", version="2.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1):517[3-9]$",
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.exception_handler(SQLAlchemyError)
async def database_error_handler(_, __):
    return JSONResponse(
        status_code=503,
        content={
            "detail": "数据库访问失败，请检查 .env 中的 MYSQL_PASSWORD 和数据库连接参数；旧版数据库还需先执行 database/migrate_work_order_priority.sql。",
        },
    )


def _report_dict(report: RepairReport) -> dict:
    return {
        "id": report.id,
        "event_code": report.event_code,
        "raw_text": report.raw_text,
        "building": report.building,
        "floor": report.floor,
        "area": report.area,
        "device": report.device,
        "issue": report.issue,
        "priority": report.priority,
        "status": report.status,
        "created_at": report.created_at,
    }


@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}
    except SQLAlchemyError:
        return JSONResponse(
            status_code=503,
            content={
                "status": "error",
                "database": "disconnected",
                "detail": "数据库访问失败，请检查 .env 中的 MYSQL_PASSWORD 和数据库连接参数；旧版数据库还需先执行 database/migrate_work_order_priority.sql。",
            },
        )


@app.get("/api/summary")
def summary(db: Session = Depends(get_db)):
    return {
        "reports": db.scalar(select(func.count()).select_from(RepairReport)) or 0,
        "open_work_orders": db.scalar(select(func.count()).select_from(WorkOrder).where(WorkOrder.status.in_(("draft", "pending", "in_progress")))) or 0,
        "high_priority": db.scalar(select(func.count()).select_from(RepairReport).where(RepairReport.priority.in_(("high", "urgent")))) or 0,
    }


@app.post("/api/nlp/extract")
def extract(request: ExtractRequest):
    return {"fields": analyze_report(request.text, use_model=request.use_model)}


def _new_report(
    raw_text: str, event_code: str | None = None, priority: str | None = None, *,
    fields: dict | None = None,
) -> RepairReport:
    fields = fields if fields is not None else extract_report(raw_text)
    return RepairReport(
        event_code=event_code,
        raw_text=raw_text,
        building=fields["building"],
        floor=fields["floor"],
        area=fields["area"],
        device=fields["device"],
        issue=fields["issue"],
        priority=priority or fields["priority"],
    )


def _related_report(db: Session, related_id: int | None) -> RepairReport | None:
    if related_id is None:
        return None
    related = db.get(RepairReport, related_id)
    if related is None:
        raise HTTPException(status_code=404, detail="关联报修记录不存在")
    return related


@app.post("/api/reports", response_model=ReportOut)
def create_report(request: ReportCreate, db: Session = Depends(get_db)):
    report = _new_report(request.text, request.event_code, request.priority)
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


@app.get("/api/reports", response_model=list[ReportOut])
def list_reports(limit: int = Query(default=100, ge=1, le=500), db: Session = Depends(get_db)):
    return db.scalars(select(RepairReport).order_by(RepairReport.created_at.desc()).limit(limit)).all()


@app.post("/api/nlp/search")
def search_reports(request: SearchRequest, limit: int = Query(default=5, ge=1, le=20), db: Session = Depends(get_db)):
    reports = db.scalars(select(RepairReport).order_by(RepairReport.created_at.desc()).limit(1000)).all()
    fields = confirmed_report(request.text, request.analysis) if request.analysis is not None else extract_report(request.text)
    ranked = rank_by_incident(request.text, [_report_dict(row) for row in reports], fields, limit)
    return {"items": ranked}


@app.post("/api/nlp/draft")
def draft(request: DraftRequest, db: Session = Depends(get_db)):
    row = _related_report(db, request.related_report_id)
    fields = (
        confirmed_report(request.text, request.analysis)
        if request.analysis is not None else analyze_report(request.text, use_model=request.use_model)
    )
    fields["suggested_priority"] = fields["priority"]
    fields["priority"] = request.priority or fields["priority"]
    related = [_report_dict(row)] if row is not None else []
    try:
        draft_result = generate_draft(
            request.text, fields, related, fields["priority"], use_model=request.use_model,
        )
        return {"fields": fields, "related": related, "draft": draft_result}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"本地工单模板生成失败：{exc.__class__.__name__}") from exc


@app.post("/api/work-orders", response_model=WorkOrderOut)
def create_work_order(request: WorkOrderCreate, db: Session = Depends(get_db)):
    if db.get(RepairReport, request.report_id) is None:
        raise HTTPException(status_code=404, detail="报修记录不存在")
    if request.related_report_id == request.report_id:
        raise HTTPException(status_code=422, detail="报修记录不能关联自身")
    _related_report(db, request.related_report_id)
    order = WorkOrder(
        report_id=request.report_id,
        related_report_id=request.related_report_id,
        title=request.title.strip(),
        summary=request.summary.strip(),
        priority=request.priority or db.get(RepairReport, request.report_id).priority,
        generation_provider=request.generation_provider,
    )
    db.add(order)
    db.flush()
    order.summary = order.summary.replace("工单编号：保存后生成", f"工单编号：WO-{order.id:06d}", 1)
    db.commit()
    db.refresh(order)
    return order


@app.post("/api/cases", response_model=WorkOrderOut, status_code=201)
def save_case(request: DraftFields, db: Session = Depends(get_db)):
    related = _related_report(db, request.related_report_id)
    fields = confirmed_report(request.text, request.analysis) if request.analysis is not None else None
    report = _new_report(request.text, related.event_code if related else None, request.priority, fields=fields)
    summary = attach_confirmed_details(request.summary, fields) if fields is not None else request.summary
    order = WorkOrder(
        report=report,
        related_report_id=request.related_report_id,
        title=request.title,
        summary=summary,
        priority=report.priority,
        generation_provider=request.generation_provider,
    )
    db.add(order)
    db.flush()
    order.summary = order.summary.replace("工单编号：保存后生成", f"工单编号：WO-{order.id:06d}", 1)
    db.commit()
    db.refresh(order)
    return order


@app.post("/api/work-orders/{order_id}/status", response_model=WorkOrderOut)
def update_work_order_status(order_id: int, request: WorkOrderStatusUpdate, db: Session = Depends(get_db)):
    order = db.get(WorkOrder, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="工单不存在")
    transitions = {
        "draft": {"pending"},
        "pending": {"in_progress", "cancelled"},
        "in_progress": {"completed"},
        "completed": set(),
        "cancelled": set(),
    }
    if request.status not in transitions.get(order.status, set()):
        raise HTTPException(status_code=409, detail=f"不允许工单状态从 {order.status} 变更为 {request.status}")
    order.status = request.status
    db.commit()
    db.refresh(order)
    return order


@app.get("/api/work-orders", response_model=list[WorkOrderOut])
def list_work_orders(
    limit: int = Query(default=100, ge=1, le=500),
    status: WorkOrderStatus | None = None,
    priority: Priority | None = None,
    db: Session = Depends(get_db),
):
    query = select(WorkOrder).order_by(WorkOrder.created_at.desc())
    if status:
        query = query.where(WorkOrder.status == status)
    if priority:
        query = query.where(WorkOrder.priority == priority)
    return db.scalars(query.limit(limit)).all()
