import os
import json
import shutil
from datetime import datetime
from typing import Optional
from fastapi import FastAPI, Depends, UploadFile, File, Form, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.requests import Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import settings
from app.database import (
    init_db,
    get_db,
    Department,
    KnowledgeDocument,
    InspectionTask,
    InspectionReport,
    HumanReview,
    TokenUsageLog,
    AuditLog,
)
from app.services.kb_manager import KnowledgeBaseManager
from app.services.doc_processor import extract_text_from_file
from app.llm_provider import CentralAIManager
from app.agents.manager_agent import CentralFactoryManagerAgent
from app.agents.department_agent import DepartmentInspectionAgent

app = FastAPI(title=settings.APP_NAME)

os.makedirs("uploads", exist_ok=True)
os.makedirs("static/css", exist_ok=True)
os.makedirs("static/js", exist_ok=True)
os.makedirs("templates", exist_ok=True)

app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")


@app.on_event("startup")
def startup_event():
    init_db()
    db = next(get_db())
    try:
        KnowledgeBaseManager.seed_metal_painting_prototype_sop(db)
    finally:
        db.close()


class HumanDecisionRequest(BaseModel):
    reviewer_name: str
    decision: str
    notes: Optional[str] = ""


class DepartmentUpdateRequest(BaseModel):
    name: str
    agent_name: str
    responsibility: str


@app.get("/", response_class=HTMLResponse)
def serve_dashboard(request: Request):
    return templates.TemplateResponse(request=request, name="index.html", context={"app_name": settings.APP_NAME})


@app.get("/api/dashboard/state")
def get_dashboard_state(db: Session = Depends(get_db)):
    overview = CentralFactoryManagerAgent.get_factory_overview(db)
    tokens = CentralAIManager.get_usage_summary(db)
    departments = db.query(Department).order_by(Department.id.asc()).all()

    dept_list = []
    for d in departments:
        total_d = db.query(InspectionTask).filter(InspectionTask.department_id == d.id).count()
        err_d = (
            db.query(InspectionTask)
            .filter(
                InspectionTask.department_id == d.id,
                InspectionTask.status.in_(["ERROR DETECTED", "DOCUMENT MISMATCH"]),
            )
            .count()
        )
        ver_d = (
            db.query(InspectionTask)
            .filter(
                InspectionTask.department_id == d.id,
                InspectionTask.status == "VERIFIED AGAINST DOCUMENTED RULES",
            )
            .count()
        )
        latest_task = (
            db.query(InspectionTask)
            .filter(InspectionTask.department_id == d.id)
            .order_by(InspectionTask.id.desc())
            .first()
        )
        dept_list.append(
            {
                "id": d.id,
                "code": d.code,
                "name": d.name,
                "agent_name": d.agent_name,
                "folder_name": d.folder_name,
                "responsibility": d.responsibility,
                "total_tasks": total_d,
                "errors": err_d,
                "verified": ver_d,
                "latest_status": latest_task.status if latest_task else "IDLE / READY",
            }
        )

    inspections = db.query(InspectionTask).order_by(InspectionTask.id.desc()).limit(50).all()
    inspection_list = []
    for t in inspections:
        dept = db.query(Department).filter(Department.id == t.department_id).first()
        rep = (
            db.query(InspectionReport)
            .filter(InspectionReport.inspection_id == t.id)
            .order_by(InspectionReport.id.desc())
            .first()
        )
        rev = (
            db.query(HumanReview)
            .filter(HumanReview.inspection_id == t.id)
            .order_by(HumanReview.id.desc())
            .first()
        )
        mismatches = []
        if rep and rep.mismatches_json:
            try:
                mismatches = json.loads(rep.mismatches_json)
            except Exception:
                mismatches = []

        inspection_list.append(
            {
                "id": t.id,
                "task_code": t.task_code,
                "department_id": t.department_id,
                "department_name": dept.name if dept else "Unknown",
                "agent_name": dept.agent_name if dept else "Agent",
                "uploaded_filename": t.uploaded_filename,
                "product_name": t.product_name,
                "product_code": t.product_code,
                "serial_number": t.serial_number,
                "barcode_value": t.barcode_value,
                "order_number": t.order_number,
                "batch_number": t.batch_number,
                "material": t.material,
                "dimensions_recorded": t.dimensions_recorded,
                "quantity": t.quantity,
                "production_stage": t.production_stage,
                "checklist_reference": t.checklist_reference,
                "status": t.status,
                "created_at": t.created_at.strftime("%Y-%m-%d %H:%M:%S") if t.created_at else "",
                "report": {
                    "summary": rep.summary,
                    "mismatches": mismatches,
                    "visual_findings": rep.visual_findings,
                    "applied_doc_version": rep.applied_doc_version,
                    "confidence_note": rep.confidence_note,
                }
                if rep
                else None,
                "human_review": {
                    "reviewer_name": rev.reviewer_name,
                    "decision": rev.decision,
                    "notes": rev.reviewer_notes,
                    "reviewed_at": rev.reviewed_at.strftime("%Y-%m-%d %H:%M:%S"),
                }
                if rev
                else None,
            }
        )

    kb_docs = db.query(KnowledgeDocument).order_by(KnowledgeDocument.id.desc()).all()
    kb_list = []
    for k in kb_docs:
        dept = db.query(Department).filter(Department.id == k.department_id).first()
        kb_list.append(
            {
                "id": k.id,
                "department_id": k.department_id,
                "department_name": dept.name if dept else "Unknown",
                "doc_name": k.doc_name,
                "doc_type": k.doc_type,
                "version": k.version,
                "approval_status": k.approval_status,
                "effective_date": k.effective_date,
                "authorized_owner": k.authorized_owner,
            }
        )

    token_logs = db.query(TokenUsageLog).order_by(TokenUsageLog.id.desc()).limit(30).all()
    token_log_list = [
        {
            "id": x.id,
            "provider": x.provider,
            "model_name": x.model_name,
            "agent_name": x.agent_name,
            "total_tokens": x.total_tokens,
            "status": x.status,
            "error_detail": x.error_detail,
            "created_at": x.created_at.strftime("%Y-%m-%d %H:%M:%S") if x.created_at else "",
        }
        for x in token_logs
    ]

    audits = db.query(AuditLog).order_by(AuditLog.id.desc()).limit(40).all()
    audit_list = [
        {
            "id": a.id,
            "actor": a.actor,
            "action": a.action,
            "target": a.target,
            "details": a.details,
            "created_at": a.created_at.strftime("%Y-%m-%d %H:%M:%S") if a.created_at else "",
        }
        for a in audits
    ]

    return {
        "overview": overview,
        "tokens": tokens,
        "departments": dept_list,
        "inspections": inspection_list,
        "knowledge_base": kb_list,
        "token_logs": token_log_list,
        "audit_logs": audit_list,
    }


@app.post("/api/inspections/upload")
async def upload_and_inspect(
    department_id: int = Form(...),
    auto_run: bool = Form(True),
    document_file: UploadFile = File(...),
    image_file: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
):
    safe_doc_name = f"{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}_{document_file.filename}"
    doc_path = os.path.join("uploads", safe_doc_name)
    with open(doc_path, "wb") as buffer:
        shutil.copyfileobj(document_file.file, buffer)

    img_path = None
    if image_file and image_file.filename:
        safe_img_name = f"{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}_{image_file.filename}"
        img_path = os.path.join("uploads", safe_img_name)
        with open(img_path, "wb") as buffer:
            shutil.copyfileobj(image_file.file, buffer)

    task = CentralFactoryManagerAgent.create_inspection_task(
        db=db,
        department_id=department_id,
        uploaded_filename=document_file.filename,
        uploaded_file_path=doc_path,
        image_file_path=img_path,
    )

    if auto_run:
        try:
            result = DepartmentInspectionAgent.run_inspection(db, task.id)
            return {"message": "Document uploaded and inspected successfully.", "task_id": task.id, "result": result}
        except Exception as exc:
            task.status = "NEEDS HUMAN INSPECTION"
            db.commit()
            CentralFactoryManagerAgent.log_audit(
                db,
                actor="System Error Handler",
                action="INSPECTION_RUNTIME_ERROR",
                target=task.task_code,
                details=str(exc),
            )
            return {"message": f"Uploaded, but AI inspection encountered an error: {str(exc)}", "task_id": task.id}

    return {"message": "Document queued for inspection.", "task_id": task.id, "task_code": task.task_code}


@app.post("/api/inspections/{task_id}/run")
def run_existing_inspection(task_id: int, db: Session = Depends(get_db)):
    try:
        result = DepartmentInspectionAgent.run_inspection(db, task_id)
        return {"message": "Inspection completed.", "result": result}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/inspections/{task_id}/review")
def submit_human_review(task_id: int, payload: HumanDecisionRequest, db: Session = Depends(get_db)):
    try:
        task = CentralFactoryManagerAgent.record_human_decision(
            db=db,
            inspection_id=task_id,
            reviewer_name=payload.reviewer_name,
            decision=payload.decision,
            notes=payload.notes or "",
        )
        return {"message": "Supervisor decision recorded.", "task_code": task.task_code, "new_status": task.status}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/knowledge-base/upload")
async def upload_knowledge_document(
    department_id: int = Form(...),
    doc_name: str = Form(...),
    doc_type: str = Form("SOP & Checklist"),
    version: str = Form("v1.0"),
    approval_status: str = Form("APPROVED"),
    authorized_owner: str = Form("Quality Manager"),
    sop_file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    dept = db.query(Department).filter(Department.id == department_id).first()
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found.")

    kb_dir = os.path.join("Knowledge_Base", dept.folder_name)
    os.makedirs(kb_dir, exist_ok=True)
    save_path = os.path.join(kb_dir, f"{version}_{sop_file.filename}")
    with open(save_path, "wb") as buffer:
        shutil.copyfileobj(sop_file.file, buffer)

    extracted = extract_text_from_file(save_path)
    if not extracted.strip():
        raise HTTPException(status_code=400, detail="Could not extract readable text from uploaded SOP file.")

    kb_doc = KnowledgeDocument(
        department_id=dept.id,
        doc_name=doc_name,
        doc_type=doc_type,
        version=version,
        approval_status=approval_status,
        effective_date=datetime.utcnow().strftime("%Y-%m-%d"),
        source="Authorized Factory Upload",
        authorized_owner=authorized_owner,
        content_text=extracted,
        file_path=save_path,
    )
    db.add(kb_doc)
    db.commit()

    CentralFactoryManagerAgent.log_audit(
        db,
        actor=authorized_owner,
        action="KNOWLEDGE_DOC_ADDED",
        target=f"{dept.name} ({version})",
        details=f"Added {doc_name} [{approval_status}]",
    )
    return {"message": f"SOP '{doc_name}' ({version}) added to {dept.name} Knowledge Base."}


@app.put("/api/departments/{dept_id}")
def update_department(dept_id: int, payload: DepartmentUpdateRequest, db: Session = Depends(get_db)):
    dept = db.query(Department).filter(Department.id == dept_id).first()
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found.")
    dept.name = payload.name.strip()
    dept.agent_name = payload.agent_name.strip()
    dept.responsibility = payload.responsibility.strip()
    db.commit()

    CentralFactoryManagerAgent.log_audit(
        db,
        actor="Admin",
        action="DEPARTMENT_UPDATED",
        target=dept.code,
        details=f"Updated to {dept.agent_name} ({dept.name})",
    )
    return {"message": "Department updated successfully."}
