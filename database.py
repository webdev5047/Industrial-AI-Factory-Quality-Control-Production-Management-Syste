from datetime import datetime
from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    String,
    Text,
    Boolean,
    DateTime,
    ForeignKey,
)
from sqlalchemy.orm import declarative_base, sessionmaker
from app.config import settings

connect_args = {"check_same_thread": False} if settings.DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(settings.DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class Department(Base):
    __tablename__ = "departments"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(50), unique=True, nullable=False)
    name = Column(String(120), unique=True, nullable=False)
    agent_name = Column(String(120), nullable=False)
    folder_name = Column(String(120), nullable=False)
    responsibility = Column(Text, nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_docs"

    id = Column(Integer, primary_key=True, index=True)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=False)
    doc_name = Column(String(200), nullable=False)
    doc_type = Column(String(80), default="SOP")
    version = Column(String(30), default="v1.0")
    approval_status = Column(String(50), default="APPROVED")
    effective_date = Column(String(40), default="2026-11-25")
    source = Column(String(150), default="Factory Quality Engineering")
    authorized_owner = Column(String(120), default="Quality Manager")
    content_text = Column(Text, nullable=False)
    file_path = Column(String(300), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class InspectionTask(Base):
    __tablename__ = "inspections"

    id = Column(Integer, primary_key=True, index=True)
    task_code = Column(String(60), unique=True, index=True, nullable=False)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=False)
    uploaded_filename = Column(String(255), nullable=False)
    uploaded_file_path = Column(String(350), nullable=False)
    image_file_path = Column(String(350), nullable=True)

    product_name = Column(String(150), nullable=True)
    product_code = Column(String(100), nullable=True)
    serial_number = Column(String(100), nullable=True)
    barcode_value = Column(String(150), nullable=True)
    order_number = Column(String(100), nullable=True)
    batch_number = Column(String(100), nullable=True)
    material = Column(String(120), nullable=True)
    dimensions_recorded = Column(String(120), nullable=True)
    quantity = Column(String(60), nullable=True)
    production_stage = Column(String(100), nullable=True)
    checklist_reference = Column(String(120), nullable=True)

    status = Column(String(80), default="PENDING")
    extracted_raw_text = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class InspectionReport(Base):
    __tablename__ = "inspection_reports"

    id = Column(Integer, primary_key=True, index=True)
    inspection_id = Column(Integer, ForeignKey("inspections.id"), nullable=False)
    agent_name = Column(String(120), nullable=False)
    applied_doc_version = Column(String(120), nullable=True)
    summary = Column(Text, nullable=False)
    mismatches_json = Column(Text, default="[]")
    visual_findings = Column(Text, nullable=True)
    confidence_note = Column(String(200), default="Verified strictly against documented rules")
    recommendation = Column(String(100), default="REQUIRES SUPERVISOR APPROVAL")
    created_at = Column(DateTime, default=datetime.utcnow)


class HumanReview(Base):
    __tablename__ = "human_reviews"

    id = Column(Integer, primary_key=True, index=True)
    inspection_id = Column(Integer, ForeignKey("inspections.id"), nullable=False)
    reviewer_name = Column(String(120), nullable=False)
    decision = Column(String(60), nullable=False)
    reviewer_notes = Column(Text, nullable=True)
    reviewed_at = Column(DateTime, default=datetime.utcnow)


class TokenUsageLog(Base):
    __tablename__ = "token_usage_logs"

    id = Column(Integer, primary_key=True, index=True)
    provider = Column(String(50), nullable=False)
    model_name = Column(String(80), nullable=False)
    agent_name = Column(String(120), nullable=False)
    input_tokens = Column(Integer, default=0)
    output_tokens = Column(Integer, default=0)
    total_tokens = Column(Integer, default=0)
    status = Column(String(40), default="SUCCESS")
    error_detail = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    actor = Column(String(120), nullable=False)
    action = Column(String(150), nullable=False)
    target = Column(String(150), nullable=True)
    details = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


DEFAULT_DEPARTMENTS = [
    ("DEPT-01", "Metal Painting", "Agent 1: Metal Painting", "01_Metal_Painting", "Metal surface coating, color code verification, and paint defect inspection."),
    ("DEPT-02", "Nitowanie", "Agent 2: Nitowanie", "02_Nitowanie", "Riveting, screw-cover fastening, and metal joint integrity inspection."),
    ("DEPT-03", "Wooden Painting and Packing", "Agent 3: Wooden Painting and Packing", "03_Wooden_Painting_Packing", "Wood finishing, painting quality, and final protective packaging verification."),
    ("DEPT-04", "Karuzela", "Agent 4: Karuzela", "04_Karuzela", "Rotary workstation processing, batch sequence, and component checks."),
    ("DEPT-05", "Park", "Agent 5: Park", "05_Park", "Finished goods staging, set completeness, and dispatch readiness checks."),
    ("DEPT-06", "M5", "Agent 6: M5", "06_M5", "M5 production line specification, serial tracking, and assembly validation."),
    ("DEPT-07", "Lina", "Agent 7: Lina", "07_Lina", "Rope, cable, and line assembly tension/component checklist verification."),
    ("DEPT-08", "Zabudowa", "Agent 8: Zabudowa", "08_Zabudowa", "Structural enclosure and housing assembly verification against drawings."),
    ("DEPT-09", "Preparation Department", "Agent 9: Preparation Department", "09_Preparation", "Raw material preparation, cutting lists, and pre-production checklist audit."),
]


def init_db():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        for code, name, agent_name, folder_name, resp in DEFAULT_DEPARTMENTS:
            exists = db.query(Department).filter(Department.code == code).first()
            if not exists:
                db.add(
                    Department(
                        code=code,
                        name=name,
                        agent_name=agent_name,
                        folder_name=folder_name,
                        responsibility=resp,
                    )
                )
        db.commit()
    finally:
        db.close()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
