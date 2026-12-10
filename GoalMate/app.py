import os
import asyncio
import tempfile
import hashlib
import secrets
import threading
import time
import json
import re
import csv
from functools import lru_cache
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse
from fastapi import FastAPI, File, UploadFile, Form, HTTPException, Depends, Header, Cookie, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from sqlalchemy import func
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

import models
from database import DatabaseConnectionError, check_database_connection, get_db
from engine.pipeline import GoalMateEngine

if os.name == "nt" and hasattr(asyncio, "WindowsSelectorEventLoopPolicy"):
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

app = FastAPI(title="GoalMate Backend")

SESSION_COOKIE = "goalmate_session"
SESSION_DAYS = 14
MAX_UPLOAD_BYTES = 4 * 1024 * 1024
PASSWORD_MIN_LENGTH = 12
PASSWORD_MAX_LENGTH = 128
PBKDF2_ITERATIONS = 600_000
LOGIN_RATE_WINDOW_SECONDS = 15 * 60
LOGIN_RATE_MAX_FAILURES = 5
_login_failures = {}
_login_failures_lock = threading.Lock()


@app.on_event("startup")
def verify_database_on_startup():
    # Schema creation is deliberately handled by init_postgres.py, not by
    # serverless cold starts. This check only confirms connectivity.
    check_database_connection()

def _trusted_origins():
    return {origin.strip().rstrip("/") for origin in os.getenv("GOALMATE_CORS_ORIGINS", "").split(",") if origin.strip()}


_configured_origins = _trusted_origins()
if _configured_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=sorted(_configured_origins),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization"],
    )


@app.middleware("http")
async def same_origin_cookie_guard(request: Request, call_next):
    if request.method in {"POST", "PUT", "PATCH", "DELETE"} and request.cookies.get(SESSION_COOKIE):
        origin = request.headers.get("origin")
        if origin:
            request_origin = f"{request.url.scheme}://{request.url.netloc}".rstrip("/")
            if origin.rstrip("/") != request_origin and origin.rstrip("/") not in _trusted_origins():
                return Response("{\"detail\":\"Request origin is not allowed\"}", status_code=403, media_type="application/json")
    return await call_next(request)

# ── Health check ──
@app.get("/api/health")
def health_check():
    try:
        check_database_connection()
    except DatabaseConnectionError as exc:
        raise HTTPException(status_code=503, detail="Database is temporarily unavailable") from exc
    return {"status": "ok"}

def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${key.hex()}"

def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        if not hashed_password:
            return False
        if hashed_password.startswith("pbkdf2_sha256$"):
            _, iterations, salt, key_hex = hashed_password.split("$", 3)
            key = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt.encode("utf-8"), int(iterations))
            return secrets.compare_digest(key.hex(), key_hex)
        if "$" in hashed_password:
            salt, key_hex = hashed_password.split("$", 1)
            key = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt.encode("utf-8"), 100000)
            return secrets.compare_digest(key.hex(), key_hex)
        return False
    except Exception:
        return False

goalmate_engine = GoalMateEngine()

import math

def sanitize_nan(obj):
    """Recursively replace NaN/Inf float values with None so the response
    can be serialized to JSON (NaN is not valid JSON)."""
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, dict):
        return {k: sanitize_nan(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [sanitize_nan(item) for item in obj]
    return obj

CAREER_ALIASES = {
    "AI / ML Engineer": "Machine Learning Engineer",
    "AI/ML Engineer": "Machine Learning Engineer",
    "Software Engineer": "Full Stack Developer",
    "Cybersecurity Engineer": "Cybersecurity Engineer",
    "Cloud Engineer": "Cloud Engineer",
    "UI / UX Designer": "UI / UX Designer",
}

# Pydantic models for Auth
class SignupRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH)
    year: str = Field(min_length=1, max_length=40)
    branch: str = Field(min_length=1, max_length=120)
    target: str = Field(min_length=1, max_length=160)

class SkillInput(BaseModel):
    name: str
    proficiency: int = 0

class SkillsUpdateRequest(BaseModel):
    skills: list[SkillInput] = []

class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    # Keep room for accounts created before the new signup length rule.
    password: str = Field(min_length=1, max_length=1024)

class RoadmapItemInput(BaseModel):
    title: str
    item_type: str = "skill"
    description: str = ""
    skill_id: str | None = None
    resource_id: str | None = None
    project_id: str | None = None
    recommendation_id: int | None = None
    semester: int | None = None
    priority: int = 3
    estimated_hours: float = 4

class RoadmapPatch(BaseModel):
    progress: int | None = None
    status: str | None = None
    priority: int | None = None
    position: int | None = None

class DailyPlanInput(BaseModel):
    title: str = "Today's learning plan"
    total_minutes: int = 60
    roadmap_item_id: int | None = None
    task_id: int | None = None
    skill_name: str = ""
    start_time: str = ""
    end_time: str = ""
    plan_date: str = ""

class DailyPlanItemPatch(BaseModel):
    status: str

class CareerInput(BaseModel):
    target_career: str

class ProfileUpdateRequest(BaseModel):
    name: str | None = None
    year: str | None = None
    branch: str | None = None
    target_career: str | None = None

class UserProjectInput(BaseModel):
    title: str
    description: str = ""
    target_skill: str = ""
    start_date: str  # ISO date string e.g. "2026-10-06"
    end_date: str = ""
    source_project_id: str | None = None

class UserProjectPatch(BaseModel):
    status: str | None = None
    progress: int | None = None

class ProjectSubmissionInput(BaseModel):
    github_url: str
    demo_url: str = ""
    description: str = ""
    screenshot_urls: list[str] = Field(default_factory=list)
    technologies: list[str] | None = None

class ProjectTrackInput(BaseModel):
    project_id: str = ""
    status: str = "saved"

class SkillDayPlanInput(BaseModel):
    day_number: int
    plan_date: str = ""
    skill_name: str
    topic: str = ""
    description: str = ""
    duration_minutes: int = 60

class SkillDayPlanPatch(BaseModel):
    status: str  # pending, in_progress, completed, skipped

class LearningLogInput(BaseModel):
    skill_name: str
    activity_type: str = "study"  # study, video, documentation, project, quiz
    title: str = ""
    duration_minutes: int = 0
    notes: str = ""
    resource_url: str = ""
    roadmap_item_id: int | None = None
    project_id: int | None = None
    day_plan_id: int | None = None

class LearningResourceProgressInput(BaseModel):
    resource_id: str
    skill_name: str
    activity_type: str = "resource"
    title: str
    duration_minutes: int = 0
    notes: str = ""
    resource_url: str = ""
    status: str

class ProjectTaskSkillInput(BaseModel):
    skill_id: str = ""
    skill_name: str
    learning_type: str = "Practice"
    learning_outcome: str = ""

class ProjectTaskInput(BaseModel):
    project_id: int
    title: str
    description: str = ""
    status: str = "todo"
    priority: str = "medium"
    due_date: str = ""
    estimated_minutes: int = 60
    milestone_id: int | None = None
    skills: list[ProjectTaskSkillInput] = []

class ProjectTaskPatch(BaseModel):
    title: str | None = None
    description: str | None = None
    status: str | None = None
    priority: str | None = None
    due_date: str | None = None
    estimated_minutes: int | None = None
    milestone_id: int | None = None
    is_completed: bool | None = None
    skills: list[ProjectTaskSkillInput] | None = None

class ProjectMilestonePatch(BaseModel):
    status: str | None = None
    notes: str | None = None

class DailyPlanTaskInput(BaseModel):
    plan_date: str = ""

def _token_digest(token: str) -> str:
    return "sha256$" + hashlib.sha256(token.encode("utf-8")).hexdigest()


def make_session(user, db):
    token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=SESSION_DAYS)
    db.add(models.SessionToken(user_id=user.id, token=_token_digest(token), expires_at=expires_at))
    db.commit()
    return token


def set_session_cookie(response: Response, token: str, request: Request):
    secure = os.getenv("COOKIE_SECURE", "").lower() == "true" or bool(os.getenv("VERCEL")) or request.url.scheme == "https"
    response.set_cookie(
        SESSION_COOKIE, token, max_age=SESSION_DAYS * 24 * 60 * 60, httponly=True,
        secure=secure, samesite="lax", path="/",
    )


def current_user(
    request: Request,
    response: Response,
    authorization: str | None = Header(default=None),
    cookie_token: str | None = Cookie(default=None, alias=SESSION_COOKIE),
    db: Session = Depends(get_db),
):
    token = (cookie_token or "").strip()
    if not token and authorization:
        scheme, _, supplied = authorization.partition(" ")
        if scheme.lower() == "bearer":
            token = supplied.strip()
    if not token:
        raise HTTPException(status_code=401, detail="Sign in to continue")

    session = db.query(models.SessionToken).filter(models.SessionToken.token == _token_digest(token)).first()
    legacy_token = False
    if not session:
        session = db.query(models.SessionToken).filter(models.SessionToken.token == token).first()
        legacy_token = bool(session)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if not session or session.expires_at.replace(tzinfo=None) < now:
        raise HTTPException(status_code=401, detail="Sign in to continue")
    user = db.query(models.User).filter(models.User.id == session.user_id).first()
    if not user:
        raise HTTPException(status_code=401, detail="Sign in to continue")
    if legacy_token:
        session.token = _token_digest(token)
        db.commit()
        set_session_cookie(response, token, request)
    return user


def _normalized_email(email: str) -> str:
    normalized = email.strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", normalized):
        raise HTTPException(status_code=422, detail="Enter a valid email address")
    return normalized


def _login_rate_key(request: Request, email: str) -> str:
    return f"{request.client.host if request.client else 'unknown'}:{email}"


def _check_login_rate_limit(request: Request, email: str):
    key = _login_rate_key(request, email)
    now = time.monotonic()
    with _login_failures_lock:
        for stale_key, (count, first_seen) in list(_login_failures.items()):
            if now - first_seen >= LOGIN_RATE_WINDOW_SECONDS:
                _login_failures.pop(stale_key, None)
        attempts = _login_failures.get(key)
        if attempts and attempts[0] >= LOGIN_RATE_MAX_FAILURES:
            raise HTTPException(status_code=429, detail="Too many login attempts. Try again later.")
    return key


def _record_login_failure(key: str):
    now = time.monotonic()
    with _login_failures_lock:
        count, first_seen = _login_failures.get(key, (0, now))
        _login_failures[key] = (count + 1, first_seen)


def _clear_login_failures(key: str):
    with _login_failures_lock:
        _login_failures.pop(key, None)

def notify(db, user_id, title, message, entity_type="", entity_id=""):
    db.add(models.Notification(user_id=user_id, title=title, message=message,
        related_entity_type=entity_type, related_entity_id=str(entity_id)))

def skill_learning_links(skill_id, skill_name=""):
    if not skill_id:
        return {}
    return goalmate_engine.recommender.learning_links_for_name(skill_name, skill_id) if skill_name else goalmate_engine.recommender.learning_links_for_skill(skill_id)

def serialize_item(item):
    learning_links = (goalmate_engine.recommender.learning_links_for_skill(item.skill_id)
                      if item.item_type == "resource" else skill_learning_links(item.skill_id, item.title))
    return {"id": item.id, "title": item.title, "type": item.item_type, "description": item.description or "",
        "skill_id": item.skill_id, "resource_id": item.resource_id, "project_id": item.project_id,
        "roadmap_id": item.roadmap_id, "recommendation_id": item.recommendation_id,
        "semester": item.semester or 1, "category": item.category or item.item_type,
        "source": item.source or "generated",
        "priority": item.priority, "status": item.status, "progress": item.progress,
        "estimated_hours": item.estimated_hours, "completed_hours": item.completed_hours,
        "documentation_url": learning_links.get("documentation_url", ""),
        "video_url": learning_links.get("video_url", ""),
        "video_title": learning_links.get("video_title", ""),
        "video_creator": learning_links.get("video_creator", ""),
        "start_date": item.start_date.isoformat() if item.start_date else None,
        "target_date": item.target_date.isoformat() if item.target_date else None,
        "completed_at": item.completed_at.isoformat() if item.completed_at else None,
        "position": item.position}

def serialize_recommendation(rec, added_ids=None):
    added_ids = added_ids or set()
    identity = (rec.recommendation_type, rec.skill_id or "", rec.resource_id or "", rec.project_id or "")
    learning_links = skill_learning_links(rec.skill_id, rec.title)
    return {
        "id": rec.id,
        "type": rec.recommendation_type,
        "title": rec.title,
        "description": rec.description or "",
        "documentation_url": learning_links.get("documentation_url", ""),
        "video_url": learning_links.get("video_url", ""),
        "video_title": learning_links.get("video_title", ""),
        "video_creator": learning_links.get("video_creator", ""),
        "category": learning_links.get("category", ""),
        "video_match_scope": learning_links.get("video_match_scope", ""),
        "skill_id": rec.skill_id,
        "resource_id": rec.resource_id,
        "project_id": rec.project_id,
        "target_role_id": rec.target_role_id,
        "target_role_name": rec.target_role_name,
        "reason": rec.reason,
        "priority": rec.priority,
        "source": rec.source,
        "status": rec.status,
        "roadmap_item_id": rec.roadmap_item_id,
        "recommended_at": rec.recommended_at.isoformat() if rec.recommended_at else None,
        "added": bool(rec.roadmap_item_id) or identity in added_ids,
    }

def log_roadmap_activity(db, user_id, roadmap_id=None, item_id=None, recommendation_id=None, action="", old_status="", new_status="", details=""):
    db.add(models.RoadmapActivity(
        user_id=user_id,
        roadmap_id=roadmap_id,
        roadmap_item_id=item_id,
        recommendation_id=recommendation_id,
        action=action,
        old_status=old_status or "",
        new_status=new_status or "",
        details=details or "",
    ))

def current_semester_from_user(user):
    value = str(user.year or "").strip().lower()
    for token in value.replace("-", " ").split():
        if token.isdigit():
            number = int(token)
            if 1 <= number <= 8 and "sem" in value:
                return number
            if 1 <= number <= 4:
                return max(1, min(8, (number * 2) - 1))
    year_words = {"first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "fourth": 4, "4th": 4}
    for word, year_number in year_words.items():
        if word in value:
            return max(1, min(8, (year_number * 2) - 1))
    return 1

def career_identity(career_name):
    resolved = resolve_career_name(career_name)
    analyzer = goalmate_engine.gap_analyzer
    career_id = ""
    try:
        career_id = str(analyzer._get_career_id(resolved))
    except Exception:
        career_id = resolved
    return career_id, resolved

def ensure_semesters(db, user, roadmap):
    existing = {
        row.semester: row
        for row in db.query(models.StudentSemesterStatus).filter_by(user_id=user.id, roadmap_id=roadmap.id).all()
    }
    last_item_semester = db.query(models.RoadmapItem.semester).filter_by(
        user_id=user.id, roadmap_id=roadmap.id
    ).order_by(models.RoadmapItem.semester.desc()).first()
    last_semester = max(8, int(last_item_semester[0] or 1) if last_item_semester else 1)
    for semester in range(1, last_semester + 1):
        status = "not_tracked" if semester < roadmap.current_semester else "current" if semester == roadmap.current_semester else "upcoming"
        row = existing.get(semester)
        if row:
            row.status = status
            row.progress = None if status == "not_tracked" else row.progress
        else:
            db.add(models.StudentSemesterStatus(
                user_id=user.id,
                roadmap_id=roadmap.id,
                semester=semester,
                status=status,
                progress=None if status == "not_tracked" else 0,
            ))

def get_current_roadmap_record(db, user, create=True, version_bump=False):
    target_role_id, target_role_name = career_identity(user.target_career)
    current_semester = current_semester_from_user(user)
    branch_id = (user.branch or "").strip()
    roadmap = db.query(models.StudentRoadmap).filter_by(user_id=user.id, is_current=True).first()
    needs_new = (
        roadmap is None
        or version_bump
        or roadmap.target_role_id != target_role_id
        or roadmap.current_semester != current_semester
        or (roadmap.branch_id or "") != branch_id
    )
    if not create and needs_new:
        return roadmap
    if needs_new:
        previous_roadmap = roadmap
        version = (db.query(models.StudentRoadmap).filter_by(user_id=user.id).count() or 0) + 1
        if roadmap:
            roadmap.is_current = False
            roadmap.status = "superseded"
        roadmap = models.StudentRoadmap(
            user_id=user.id,
            target_role_id=target_role_id,
            target_role_name=target_role_name,
            current_semester=current_semester,
            branch_id=branch_id,
            version=version,
            is_current=True,
            status="active",
        )
        db.add(roadmap)
        db.flush()
        # A role change creates a new recommendation context. Carrying every
        # old roadmap item forward makes the new roadmap look role-specific
        # while still showing recommendations from the previous career.
        role_changed = bool(previous_roadmap and previous_roadmap.target_role_id != target_role_id)
        if version_bump and not role_changed:
            previous_items = db.query(models.RoadmapItem).filter_by(user_id=user.id, roadmap_id=previous_roadmap.id).filter(models.RoadmapItem.status.in_(["recommended", "planned", "not_started", "in_progress", "started", "completed"])).all() if previous_roadmap else []
            for old_item in previous_items:
                duplicate = find_roadmap_duplicate(db, user.id, roadmap.id, old_item.item_type, old_item.skill_id, old_item.resource_id, old_item.project_id, old_item.title)
                if duplicate:
                    continue
                clone = models.RoadmapItem(
                    user_id=user.id,
                    roadmap_id=roadmap.id,
                    semester=old_item.semester,
                    title=old_item.title,
                    item_type=old_item.item_type,
                    category=old_item.category,
                    description=old_item.description,
                    skill_id=old_item.skill_id,
                    resource_id=old_item.resource_id,
                    project_id=old_item.project_id,
                    priority=old_item.priority,
                    status=old_item.status,
                    progress=old_item.progress,
                    source="preserved",
                    estimated_hours=old_item.estimated_hours,
                    completed_hours=old_item.completed_hours,
                    start_date=old_item.start_date,
                    target_date=old_item.target_date,
                    completed_at=old_item.completed_at,
                    position=old_item.position,
                )
                db.add(clone)
        log_roadmap_activity(db, user.id, roadmap.id, action="created" if version == 1 else "recalculated", details=f"Roadmap version {version}")
    else:
        roadmap.target_role_name = target_role_name
        roadmap.updated_at = datetime.utcnow()
    db.flush()
    ensure_semesters(db, user, roadmap)
    return roadmap

def semester_for_position(current_semester, index, total):
    active_semesters = max(1, 9 - current_semester)
    per_semester = max(1, (max(total, 1) + active_semesters - 1) // active_semesters)
    return min(8, current_semester + (index // per_semester))

def find_roadmap_duplicate(db, user_id, roadmap_id, item_type, skill_id=None, resource_id=None, project_id=None, title=""):
    query = db.query(models.RoadmapItem).filter_by(user_id=user_id, roadmap_id=roadmap_id, item_type=item_type)
    if skill_id:
        return query.filter_by(skill_id=skill_id).first()
    if resource_id:
        return query.filter_by(resource_id=resource_id).first()
    if project_id:
        return query.filter_by(project_id=project_id).first()
    if title:
        return query.filter(models.RoadmapItem.title.ilike(title.strip())).first()
    return None

def snapshot_recommendation(db, user, roadmap, recommendation_type, title, reason, priority=3, description="", skill_id=None, resource_id=None, project_id=None, source="engine", required_level="", current_level="", gap=""):
    query = db.query(models.StudentRecommendation).filter_by(
        user_id=user.id,
        roadmap_id=roadmap.id,
        recommendation_type=recommendation_type,
        skill_id=skill_id,
        resource_id=resource_id,
        project_id=project_id,
    )
    if not (skill_id or resource_id or project_id):
        query = query.filter(models.StudentRecommendation.title.ilike(title.strip()))
    existing = query.first()
    if existing:
        existing.updated_at = datetime.utcnow()
        return existing
    rec = models.StudentRecommendation(
        user_id=user.id,
        roadmap_id=roadmap.id,
        recommendation_type=recommendation_type,
        title=title.strip(),
        description=description or "",
        skill_id=skill_id,
        resource_id=resource_id,
        project_id=project_id,
        target_role_id=roadmap.target_role_id,
        target_role_name=roadmap.target_role_name,
        required_level=required_level or "",
        current_level=current_level or "",
        gap=str(gap or ""),
        reason=reason or "Recommended for the selected target role.",
        priority=max(1, min(5, int(priority or 3))),
        source=source,
        status="pending",
    )
    db.add(rec)
    db.flush()
    log_roadmap_activity(db, user.id, roadmap.id, recommendation_id=rec.id, action="recommended", new_status="pending", details=rec.reason)
    return rec

def roadmap_item_from_recommendation(db, user, roadmap, rec, status="planned"):
    duplicate = find_roadmap_duplicate(db, user.id, roadmap.id, rec.recommendation_type, rec.skill_id, rec.resource_id, rec.project_id, rec.title)
    if duplicate:
        if not rec.roadmap_item_id:
            rec.roadmap_item_id = duplicate.id
        if rec.status == "pending":
            rec.status = "accepted"
            rec.accepted_at = datetime.utcnow()
        return duplicate, False
    position = db.query(models.RoadmapItem).filter_by(user_id=user.id, roadmap_id=roadmap.id).count()
    item = models.RoadmapItem(
        user_id=user.id,
        roadmap_id=roadmap.id,
        recommendation_id=rec.id,
        semester=semester_for_position(roadmap.current_semester, position, position + 1),
        title=rec.title,
        item_type=rec.recommendation_type,
        category=rec.recommendation_type,
        description=rec.description,
        skill_id=rec.skill_id,
        resource_id=rec.resource_id,
        project_id=rec.project_id,
        priority=rec.priority,
        status=status,
        progress=0,
        source="recommendation",
        estimated_hours=4,
        position=position,
    )
    db.add(item)
    db.flush()
    rec.roadmap_item_id = item.id
    rec.status = "accepted"
    rec.accepted_at = datetime.utcnow()
    log_roadmap_activity(db, user.id, roadmap.id, item.id, rec.id, "added", "", item.status, rec.reason)
    return item, True

def generate_roadmap_snapshots(db, user, roadmap, create_items=False):
    profile = build_learning_profile(user, db)
    missing = profile["gap"].get("missing_skills", [])
    missing = sorted(missing, key=lambda skill: (
        0 if str(skill.get("stage") or "").lower() == "foundation" else 1,
        int(skill.get("path_order") or 999999),
        -float(skill.get("importance") or 0),
        str(skill.get("skill_name") or "").lower(),
    ))
    skill_recs = {}
    for skill in missing:
        title = skill.get("skill_name") or "Career skill"
        current_level = "Not assessed"
        user_skill = next((s for s in profile.get("skills", []) if str(s.get("skill_id")) == str(skill.get("skill_id"))), None)
        if user_skill:
            current_level = str(user_skill.get("proficiency", 0))
        reason = f"Required for {roadmap.target_role_name}; current level {current_level}, priority {skill.get('importance', 3)}."
        rec = snapshot_recommendation(
            db, user, roadmap, "skill", title, reason,
            priority=round(float(skill.get("importance", 3))),
            skill_id=str(skill.get("skill_id")) if skill.get("skill_id") else None,
            source="skill_gap",
            required_level=str(skill.get("proficiency_required", "")),
            current_level=current_level,
            gap="missing" if current_level == "Not assessed" else "",
        )
        skill_recs[str(skill.get("skill_id") or "")] = (rec, skill)
    resources = profile.get("resources", [])
    resource_recs = []
    for row in resources:
        title = str(row.get("title") or "Learning resource")
        skill_id = str(row.get("skill_id") or "") or None
        reason = row.get("recommendation_reason") or "Resource matches a skill needed for the selected target role."
        rec = snapshot_recommendation(db, user, roadmap, "resource", title, reason, priority=3, description=str(row.get("url") or row.get("description") or ""), skill_id=skill_id, resource_id=str(row.get("resource_id") or title), source="resource_dataset")
        resource_recs.append((rec, row))
    projects = profile.get("projects", [])
    project_recs = []
    for row in projects:
        title = str(row.get("title") or row.get("project_title") or "Recommended project")
        reason = row.get("recommendation_reason") or "Project builds practical evidence for the selected target role."
        rec = snapshot_recommendation(db, user, roadmap, "project", title, reason, priority=4, description=str(row.get("description") or ""), project_id=str(row.get("project_id") or title), source="project_dataset")
        project_recs.append((rec, row))
    if create_items:
        db.flush()
        sequence = []
        sequence.extend((rec, skill, 1) for rec, skill in skill_recs.values())
        sequence.extend((rec, row, 2) for rec, row in resource_recs)
        sequence.extend((rec, row, 3) for rec, row in project_recs)
        sequence.sort(key=lambda entry: (entry[2], int(entry[1].get("path_order") or 999999) if isinstance(entry[1], dict) else 999999, str(entry[1].get("skill_name") or entry[1].get("title") or "").lower()))
        current_skills = {str(skill.get("skill_id")) for skill in profile.get("skills", []) if int(skill.get("proficiency") or 0) >= 100}
        user_skill_by_id = {str(skill.get("skill_id")): skill for skill in profile.get("skills", [])}
        existing_resource_progress = {
            row.resource_id: row.status
            for row in db.query(models.LearningLog).filter_by(user_id=user.id).filter(models.LearningLog.resource_id.isnot(None)).all()
            if row.status != "session"
        }
        for position, (rec, source_row, kind_order) in enumerate(sequence):
            default_status = "recommended" if rec.recommendation_type == "project" else "not_started"
            item, _ = roadmap_item_from_recommendation(db, user, roadmap, rec, status=default_status)
            item.semester = roadmap.current_semester  # retained as secondary academic context only
            item.position = position
            item.category = str(source_row.get("category") or rec.recommendation_type)
            if rec.recommendation_type == "skill":
                skill_id = str(rec.skill_id or "")
                skill_profile = user_skill_by_id.get(skill_id, {})
                if skill_id in current_skills or int(skill_profile.get("proficiency") or 0) >= 100:
                    item.status = "completed"
                    item.progress = 100
                elif item.status == "locked":
                    item.status = "not_started"
                item.estimated_hours = max(1, float(source_row.get("estimated_hours") or 4))
            elif rec.recommendation_type == "resource":
                learned_status = existing_resource_progress.get(str(rec.resource_id or ""))
                if learned_status == "completed":
                    item.status = "completed"
                    item.progress = 100
                elif item.status == "locked":
                    item.status = "not_started"
                item.estimated_hours = max(1, float(source_row.get("estimated_hours") or 1))
            else:
                if item.status == "locked":
                    item.status = "recommended"
                item.estimated_hours = max(1, float(source_row.get("estimated_hours") or 4))
        ensure_semesters(db, user, roadmap)
        db.query(models.RoadmapItem).filter_by(
            user_id=user.id, roadmap_id=roadmap.id, status="locked"
        ).update({"status": "not_started"}, synchronize_session=False)
    db.flush()
    return profile

def refresh_role_recommendations(db, user, version_bump=False):
    completed_tasks = db.query(models.ProjectTask).filter_by(user_id=user.id, status="completed").all()
    for task in completed_tasks:
        update_skill_evidence_from_task(db, task)
    roadmap = get_current_roadmap_record(db, user, version_bump=version_bump)
    profile = generate_roadmap_snapshots(db, user, roadmap, create_items=True)
    log_roadmap_activity(db, user.id, roadmap.id, action="recalculated", details=f"Roadmap version {roadmap.version}")
    db.flush()
    return roadmap, profile

def sync_item_recommendation_status(db, item, new_status):
    if not item.recommendation_id:
        return
    rec = db.query(models.StudentRecommendation).filter_by(id=item.recommendation_id, user_id=item.user_id).first()
    if not rec:
        return
    if new_status == "completed":
        rec.status = "completed"
        rec.completed_at = datetime.utcnow()
    elif new_status == "skipped":
        rec.status = "skipped"
        rec.skipped_at = datetime.utcnow()

def serialize_milestone(milestone, tasks=None):
    m_tasks = [t for t in (tasks or []) if getattr(t, "milestone_id", None) == milestone.id]
    m_completed = sum(1 for t in m_tasks if t.status == "completed")
    m_total = len(m_tasks)
    status = milestone.status or "not_started"
    if status == "pending":
        status = "not_started"
    return {
        "id": milestone.id,
        "project_id": milestone.project_id,
        "title": milestone.title,
        "description": milestone.description,
        "objective": milestone.objective or milestone.description or "",
        "instructions": json.loads(milestone.instructions or "[]"),
        "expected_output": milestone.expected_output or "",
        "completion_criteria": json.loads(milestone.completion_criteria or "[]"),
        "notes": milestone.notes or "",
        "order": milestone.order,
        "status": status,
        "completed_at": milestone.completed_at.isoformat() if milestone.completed_at else None,
        "completed_tasks": m_completed,
        "pending_tasks": m_total - m_completed,
        "total_tasks": m_total,
        "tasks": [serialize_task(t) for t in m_tasks],
    }

def serialize_user_project(proj, db=None):
    tasks = []
    milestones = []
    progress = proj.progress or 0
    if db is not None:
        tasks = db.query(models.ProjectTask).filter_by(project_id=proj.id, user_id=proj.user_id).order_by(models.ProjectTask.id).all()
        milestones = db.query(models.ProjectMilestone).filter_by(project_id=proj.id, user_id=proj.user_id).order_by(models.ProjectMilestone.order).all()
        
        # Existing task-only project records keep their history while adopting a milestone roadmap.
        if not milestones and tasks:
            m_default = {
                "id": 0,
                "project_id": proj.id,
                "title": "Milestone 1: Project Implementation",
                "description": "Tasks for this project",
                "order": 1,
                "status": "completed" if all(t.status == "completed" for t in tasks) else ("in_progress" if any(t.status == "completed" for t in tasks) else "pending"),
                "completed_tasks": sum(1 for t in tasks if t.status == "completed"),
                "pending_tasks": sum(1 for t in tasks if t.status != "completed"),
                "total_tasks": len(tasks),
                "tasks": [serialize_task(t) for t in tasks]
            }
            serialized_milestones = [m_default]
        else:
            serialized_milestones = [serialize_milestone(m, tasks) for m in milestones]
            
        total_tasks = len(tasks)
        completed_tasks = sum(1 for t in tasks if t.status == "completed")
        pending_tasks = total_tasks - completed_tasks
        total_milestones = len(milestones)
        completed_milestones = sum(1 for m in milestones if m.status == "completed")
        pending_milestones = total_milestones - completed_milestones

        stored_status = proj.status or "selected"
        if stored_status == "active":
            stored_status = "in_progress"
            proj.status = stored_status
        elif stored_status in {"saved", "not_started"}:
            stored_status = "selected"
            proj.status = stored_status
        if total_milestones > 0:
            progress = round((completed_milestones / total_milestones) * 100)
            proj.progress = progress
            if stored_status in {"in_progress", "paused", "archived", "submitted", "completed"}:
                status = stored_status
            elif completed_milestones == total_milestones:
                # Full milestone progress is required before submission; the student
                # still needs to attach portfolio evidence before completion.
                status = "in_progress"
            elif completed_milestones > 0 or any(m.status == "in_progress" for m in milestones):
                status = "in_progress"
            else:
                status = "selected"
            if status == "completed" and not proj.completed_at:
                proj.completed_at = datetime.utcnow()
            proj.status = status
        else:
            total_milestones = 0
            completed_milestones = 0
            pending_milestones = 0
            status = proj.status or "not_started"
    else:
        serialized_milestones = []
        total_tasks = len(tasks)
        completed_tasks = 0
        pending_tasks = 0
        total_milestones = completed_milestones = pending_milestones = 0
        status = proj.status or "not_started"

    # Friendly display status
    if status == "completed":
        display_status = "Completed"
    elif status == "submitted":
        display_status = "Submitted"
    elif status == "paused":
        display_status = "Paused"
    elif status == "archived":
        display_status = "Archived"
    elif status in {"in_progress", "active"}:
        display_status = "Ready to submit" if progress >= 100 else "In Progress"
    else:
        display_status = "Selected"

    source_data = dataset_project(proj.source_project_id) if proj.source_project_id else {}

    return {
        "id": proj.id,
        "user_id": proj.user_id,
        "title": proj.title,
        "description": proj.description,
        "target_skill": proj.target_skill,
        "source_project_id": proj.source_project_id,
        "difficulty": getattr(proj, "difficulty", None) or "Intermediate",
        "technologies": json.loads(getattr(proj, "technologies", None) or "[]"),
        "required_skills": json.loads(getattr(proj, "required_skills", None) or "[]"),
        "estimated_hours": getattr(proj, "estimated_hours", None) or 20,
        "target_career": source_data.get("target_career", "") if source_data else "",
        "problem_statement": source_data.get("problem_statement", "") if source_data else "",
        "prerequisites": source_data.get("prerequisites", "") if source_data else "",
        "tools_and_technologies": source_data.get("tools_and_technologies", "") if source_data else "",
        "expected_outcome": source_data.get("expected_outcome", "") if source_data else "",
        "dataset_name": source_data.get("dataset_name", "") if source_data else "",
        "dataset_url_status": source_data.get("dataset_url_status", "") if source_data else "",
        "dataset_url": source_data.get("dataset_url", "") if source_data and str(source_data.get("dataset_url_status", "")).upper() != "BROKEN_URL" else "",
        "project_type": source_data.get("project_type", "") if source_data else "",
        "github_url": getattr(proj, "github_url", "") or "",
        "demo_url": getattr(proj, "demo_url", "") or "",
        "submission_description": getattr(proj, "submission_description", "") or "",
        "screenshot_urls": json.loads(getattr(proj, "screenshot_urls", None) or "[]"),
        "submitted_at": proj.submitted_at.isoformat() if getattr(proj, "submitted_at", None) else None,
        "resources": project_resources([str(skill.get("skill_id", "")) for skill in json.loads(getattr(proj, "required_skills", None) or "[]") if isinstance(skill, dict)]),
        "start_date": proj.start_date,
        "end_date": proj.end_date,
        "status": status,
        "display_status": display_status,
        "progress": progress,
        "completed_tasks": completed_tasks,
        "pending_tasks": pending_tasks,
        "total_tasks": total_tasks,
        "completed_milestones": completed_milestones,
        "pending_milestones": pending_milestones,
        "total_milestones": total_milestones,
        "completed_at": proj.completed_at.isoformat() if proj.completed_at else None,
        "created_at": proj.created_at.isoformat() if proj.created_at else None,
        "days": [serialize_day_plan(d) for d in (proj.days or [])],
        "tasks": [serialize_task(task) for task in tasks],
        "milestones": serialized_milestones,
    }

def serialize_day_plan(day):
    return {
        "id": day.id, "day_number": day.day_number, "plan_date": day.plan_date,
        "skill_name": day.skill_name, "topic": day.topic, "description": day.description,
        "duration_minutes": day.duration_minutes, "status": day.status,
        "completed_at": day.completed_at.isoformat() if day.completed_at else None
    }

def serialize_learning_log(log):
    return {
        "id": log.id, "skill_name": log.skill_name, "activity_type": log.activity_type,
        "title": log.title, "duration_minutes": log.duration_minutes,
        "notes": log.notes, "resource_url": log.resource_url,
        "resource_id": getattr(log, "resource_id", None), "status": getattr(log, "status", "completed"),
        "project_id": log.project_id, "day_plan_id": log.day_plan_id,
        "completed_at": log.completed_at.isoformat() if log.completed_at else None
    }

def serialize_task(task):
    is_completed = (task.status == "completed")
    return {
        "id": task.id,
        "project_id": task.project_id,
        "milestone_id": getattr(task, "milestone_id", None),
        "title": task.title,
        "description": task.description,
        "status": task.status,
        "is_completed": is_completed,
        "priority": task.priority,
        "due_date": task.due_date,
        "estimated_minutes": task.estimated_minutes,
        "created_at": task.created_at.isoformat() if task.created_at else None,
        "completed_at": task.completed_at.isoformat() if task.completed_at else None,
        "skills": [
            {
                "id": skill.id,
                "skill_id": skill.skill_id,
                "skill_name": skill.skill_name,
                "learning_type": skill.learning_type,
                "learning_outcome": skill.learning_outcome,
            }
            for skill in (task.skills or [])
        ],
    }

def dataset_project(project_id):
    projects = goalmate_engine.recommender.projects
    project_id_col = goalmate_engine.recommender._find_column(projects, ["project_id", "id", "projectId"])
    if not project_id_col:
        return None
    rows = projects[projects[project_id_col].astype(str) == str(project_id)]
    if len(rows) == 0:
        return None
    return sanitize_nan(rows.iloc[0].fillna("").to_dict())

def project_skill_details(project_id):
    project_skills = goalmate_engine.recommender.project_skills
    if len(project_skills) == 0:
        return []
    project_id_col = goalmate_engine.recommender._find_column(project_skills, ["project_id", "projectId"])
    skill_id_col = goalmate_engine.recommender._find_column(project_skills, ["skill_id", "skillId"])
    importance_col = goalmate_engine.recommender._find_column(project_skills, ["importance", "priority", "weight"])
    if not project_id_col or not skill_id_col:
        return []
    skill_table = goalmate_engine.gap_analyzer.skills
    id_col = goalmate_engine.gap_analyzer.skill_id_col
    name_col = goalmate_engine.gap_analyzer.skill_name_col
    category_col = goalmate_engine.gap_analyzer._find_column(skill_table, ["category"]) if hasattr(goalmate_engine.gap_analyzer, "_find_column") else None
    details = []
    rows = project_skills[project_skills[project_id_col].astype(str) == str(project_id)]
    for _, row in rows.iterrows():
        skill_id = str(row[skill_id_col])
        skill_rows = skill_table[skill_table[id_col].astype(str) == skill_id] if id_col else []
        skill_name = str(row.get("skill_name") or skill_id)
        category = ""
        if len(skill_rows):
            skill_name = str(skill_rows.iloc[0][name_col])
            if category_col:
                category = str(skill_rows.iloc[0].get(category_col, ""))
        # New project links use High/Medium/Low; the UI expects a 1–5 priority.
        raw_importance = str(row.get(importance_col, "3") if importance_col else "3").strip().lower()
        importance = {"high": 5, "medium": 3, "low": 1}.get(raw_importance)
        if importance is None:
            try:
                importance = max(1, min(5, int(float(raw_importance))))
            except (TypeError, ValueError):
                importance = 3
        details.append({
            "skill_id": skill_id,
            "skill_name": skill_name,
            "category": category,
            "skill_type": str(row.get("skill_type", "required") or "required"),
            "importance": importance,
        })
    return details

def project_resources(skill_ids, limit=5):
    resources_df = goalmate_engine.recommender.resources
    skill_col = goalmate_engine.recommender._find_column(resources_df, ["skill_id", "skill", "skills", "skill_name"])
    wanted = {str(skill_id).lower() for skill_id in skill_ids}
    resources = []
    seen_urls = set()
    if skill_col:
        for _, row in resources_df.iterrows():
            if str(row.get(skill_col, "")).lower() in wanted:
                item = sanitize_nan(row.fillna("").to_dict())
                url = str(item.get("url") or item.get("documentation_url") or item.get("video_url") or "")
                if url and url not in seen_urls:
                    resources.append(item)
                    seen_urls.add(url)
    for skill_id in skill_ids:
        learning = goalmate_engine.recommender.learning_links_for_skill(skill_id)
        for url_field, title_field, kind in (
            ("documentation_url", "documentation_title", "documentation"),
            ("video_url", "video_title", "video"),
        ):
            url = str(learning.get(url_field) or "").strip()
            if url.startswith(("https://", "http://")) and url not in seen_urls:
                resources.append({
                    "skill_id": str(skill_id),
                    "title": learning.get(title_field) or f"{kind.title()} for {learning.get('skill_name') or 'this skill'}",
                    "url": url,
                    "content_type": kind,
                })
                seen_urls.add(url)
        if len(resources) >= limit:
            break
    return resources[:limit]

@lru_cache(maxsize=1)
def load_project_milestone_rows():
    milestone_path = Path(__file__).resolve().parent / "Data" / "project_milestones.csv"
    if not milestone_path.exists():
        return {}
    grouped = {}
    with milestone_path.open("r", newline="", encoding="utf-8-sig") as source:
        for row in csv.DictReader(source):
            grouped.setdefault(row.get("project_id", ""), []).append(row)
    return grouped


def generate_project_roadmap_blueprint(project, skills=None):
    title = str(project.get("title") or project.get("project_title") or "Engineering Project").strip()
    description = str(project.get("description") or "").strip()
    domain = str(project.get("domain") or "Applied Engineering").strip()
    difficulty = str(project.get("difficulty") or "Intermediate").strip()
    skill_list = skills or []
    tech_names = list(dict.fromkeys(s.get("skill_name") for s in skill_list if s.get("skill_name")))
    tech_stack = ", ".join(tech_names[:4]) or domain
    lead_tech = tech_names[0] if tech_names else domain
    context = f"Project brief: {description}" if description else f"Project domain: {domain}."
    project_id = str(project.get("project_id") or "")
    if project_id:
        source_rows = load_project_milestone_rows().get(project_id, [])
        if source_rows:
            result = []
            for index, row in enumerate(sorted(source_rows, key=lambda item: int(item.get("milestone_order") or 0)), start=1):
                milestone_title = row.get("milestone_title") or f"Milestone {index}"
                milestone_description = row.get("milestone_description") or ""
                deliverable = row.get("expected_deliverable") or "Completed milestone deliverable"
                try:
                    days = max(1, int(float(row.get("estimated_days") or 1)))
                except (TypeError, ValueError):
                    days = 1
                skill = skill_list[min(index - 1, len(skill_list) - 1)] if skill_list else {}
                result.append({
                    "order": index,
                    "title": milestone_title,
                    "objective": milestone_description or milestone_title,
                    "description": milestone_description,
                    "instructions": [milestone_description] if milestone_description else [],
                    "expected_output": deliverable,
                    "completion_criteria": [f"Deliver: {deliverable}"],
                    "task_title": milestone_title,
                    "task_description": milestone_description or deliverable,
                    "minutes": days * 240,
                    "estimated_hours": days * 4,
                    "tasks": [{
                        "title": milestone_title,
                        "description": milestone_description or deliverable,
                        "priority": "high" if index == 1 else "medium",
                        "estimated_minutes": days * 240,
                        "skill_name": skill.get("skill_name") or lead_tech,
                        "skill_id": skill.get("skill_id", ""),
                    }],
                })
            return result
    stages = [
        {
            "title": f"Define success for {title}",
            "objective": f"Turn the project brief into a small, testable scope for {title}.",
            "description": f"Clarify what the finished {title} must do before implementation begins.",
            "instructions": [f"Rewrite the brief as user-visible behavior: {description or title}.", "List inputs, expected outputs, constraints, and at least three acceptance checks.", "Choose one measurable baseline or success metric and record its value or target.", "Keep a short out-of-scope list; do not add features that are not needed to prove the brief."],
            "expected_output": f"A one-page scope and acceptance checklist for {title}.",
            "completion_criteria": ["The scope describes one clear end-to-end outcome.", "Inputs, outputs, constraints, and measurable checks are recorded.", "Out-of-scope work is written down."],
            "task_title": f"Write the {title} acceptance checklist",
            "task_description": f"Define verifiable inputs, outputs, and success checks for {title}.",
            "minutes": 45,
        },
        {
            "title": f"Prepare the data and foundation for {title}",
            "objective": f"Create reliable project inputs and a reproducible development setup suited to {domain}.",
            "description": f"Prepare only the data, interfaces, and environment needed to validate {context}",
            "instructions": [f"Create a clean project structure and pin the {tech_stack} dependencies or versions.", "Use a documented, licensed dataset or clearly defined sample inputs; preserve a raw copy and record its source.", "Inspect missing values, class balance, schema, or API payload shape before transforming anything.", "Add validation for malformed inputs; do not silently discard records or leak secrets into source control."],
            "expected_output": f"A reproducible {tech_stack} setup with validated sample inputs and a data/schema note.",
            "completion_criteria": ["A fresh environment can run the project setup steps.", "Sample inputs pass documented schema checks.", "Data provenance and any cleaning decisions are recorded."],
            "task_title": f"Prepare validated inputs for {title}",
            "task_description": f"Set up {tech_stack} and verify representative inputs for {title}.",
            "minutes": 75,
        },
        {
            "title": f"Build the core {title} workflow",
            "objective": f"Implement the principal behavior described for {title} using {tech_stack}.",
            "description": f"Build the smallest working end-to-end version of {title} in its {domain} context.",
            "instructions": [f"Implement one vertical path from input to the promised output using {lead_tech}.", "Separate input validation, core logic, and presentation/API boundaries so each can be checked.", "Keep configuration outside code and add useful errors for invalid input.", "Do not claim unsupported results, hard-code the sample answer, or add unrelated features."],
            "expected_output": f"A runnable first version of {title} that produces the expected result from a representative input.",
            "completion_criteria": ["The end-to-end happy path runs locally.", "The output matches the scope checklist for at least one representative input.", "Invalid input fails clearly without crashing silently."],
            "task_title": f"Implement the main {title} workflow",
            "task_description": f"Build and run the end-to-end behavior in {tech_stack}.",
            "minutes": 120,
        },
        {
            "title": f"Verify and refine {title}",
            "objective": f"Demonstrate that {title} is correct, robust, and appropriate for its {difficulty.lower()} scope.",
            "description": f"Test the project against its acceptance checks and representative edge cases.",
            "instructions": ["Create automated checks for the acceptance checklist and at least two edge cases.", "Compare output with a known answer, labeled sample, or independently checked expectation.", f"Measure the chosen quality metric and record the result for {title}.", "Fix root causes before tuning; do not tune against the final evaluation examples or hide failed cases."],
            "expected_output": f"A repeatable test/evaluation report with the measured result and known limitations for {title}.",
            "completion_criteria": ["Acceptance checks and edge cases have repeatable tests.", "The measured metric and test results are recorded.", "Known limitations and any remaining failures are documented."],
            "task_title": f"Test and evaluate {title}",
            "task_description": "Run acceptance and edge-case checks, then record results and limitations.",
            "minutes": 90,
        },
        {
            "title": f"Package and present {title}",
            "objective": f"Make {title} reproducible and easy for another person to review.",
            "description": "Prepare the final working project and concise evidence of its behavior.",
            "instructions": ["Write setup, run, and test steps that work from a clean checkout.", "Include a short architecture note and representative output or screenshots.", "Remove credentials, private data, temporary files, and unused dependencies.", "Do not describe unimplemented features as complete; state limitations honestly."],
            "expected_output": f"A clean repository for {title} with setup instructions and a short demonstration.",
            "completion_criteria": ["A reviewer can follow the setup and reproduce the main output.", "The repository contains no secrets or private source data.", "The demonstration and limitations match the checked-in implementation."],
            "task_title": f"Document and demonstrate {title}",
            "task_description": "Prepare reproducible setup instructions and portfolio evidence.",
            "minutes": 60,
        },
    ]
    if difficulty.lower() == "advanced":
        stages.insert(3, {
            "title": f"Integrate and harden {title}",
            "objective": f"Connect the {title} components and verify reliability under realistic use.",
            "description": f"Integrate the {tech_stack} components behind stable interfaces.",
            "instructions": ["Define and validate contracts between the data, core, and serving components.", "Exercise a realistic multi-step workflow with logging and failure recovery.", "Measure latency, throughput, or resource use against a stated target.", "Do not introduce infrastructure that has no measurable need or expose secrets in logs."],
            "expected_output": f"An integrated {title} workflow with a recorded reliability/performance check.",
            "completion_criteria": ["Components communicate through validated interfaces.", "A realistic workflow and one failure path are tested.", "Performance or reliability results are recorded against a target."],
            "task_title": f"Integrate and harden {title}",
            "task_description": f"Integrate {tech_stack} components and verify failure handling.",
            "minutes": 120,
        })
    result = []
    for index, stage in enumerate(stages, start=1):
        skill = skill_list[min(index - 1, len(skill_list) - 1)] if skill_list else {}
        result.append({
            "order": index,
            **stage,
            "instructions": stage["instructions"],
            "completion_criteria": stage["completion_criteria"],
            "tasks": [{
                "title": stage["task_title"],
                "description": stage["task_description"],
                "priority": "high" if index <= 3 else "medium",
                "estimated_minutes": stage["minutes"],
                "skill_name": skill.get("skill_name") or lead_tech,
                "skill_id": skill.get("skill_id", ""),
            }],
        })
    return result

def project_milestones(project, skills=None):
    return generate_project_roadmap_blueprint(project, skills)

def tracked_project_for_dataset(db, user_id, project_id):
    return db.query(models.UserProject).filter_by(user_id=user_id, source_project_id=str(project_id)).first()

def serialize_project_recommendation(project, user=None, db=None):
    project_id = str(project.get("project_id") or project.get("id") or project.get("title") or "")
    skills = project_skill_details(project_id)
    current_skill_map = {}
    if user and db:
        current_skill_map = {
            re.sub(r"[^a-z0-9]+", "", item.skill_name.lower()): int(item.proficiency or 0)
            for item in db.query(models.UserSkill).filter_by(user_id=user.id).all()
        }
    for skill in skills:
        key = re.sub(r"[^a-z0-9]+", "", str(skill.get("skill_name", "")).lower())
        skill["current_proficiency"] = current_skill_map.get(key, 0)
        skill["learning_status"] = "acquired" if skill["current_proficiency"] >= 100 else "learning" if skill["current_proficiency"] else "not_started"
    skill_ids = [skill["skill_id"] for skill in skills]
    tracked = tracked_project_for_dataset(db, user.id, project_id) if user and db and project_id else None
    blueprint = generate_project_roadmap_blueprint(project, skills)
    
    # Calculate technologies and duration
    domain = str(project.get("domain") or "Engineering")
    tech_list = list(dict.fromkeys([domain] + [s["skill_name"] for s in skills if s.get("skill_name")]))
    tech_str = ", ".join(tech_list)
    est_hours = project.get("estimated_hours") or 20
    
    payload = sanitize_nan({
        **project,
        "project_id": project_id,
        "title": project.get("title") or project.get("project_title") or "Recommended project",
        "description": project.get("description") or "",
        "difficulty": str(project.get("difficulty") or "Intermediate"),
        "domain": domain,
        "estimated_hours": est_hours,
        "estimated_duration": f"{est_hours} hours",
        "technologies": tech_list,
        "technologies_str": tech_str,
        "skills": skills,
        "required_skills": skills,
        "skills_required": project.get("skills_required") or [skill["skill_name"] for skill in skills if skill.get("skill_type", "required").lower() == "required"],
        "skills_learned": project.get("skills_learned") or [skill["skill_name"] for skill in skills],
        "skills_to_learn": project.get("skills_to_learn") or [skill["skill_name"] for skill in skills if skill.get("current_proficiency", 0) < 100],
        "skill_names": ", ".join(skill["skill_name"] for skill in skills),
        "resources": project_resources(skill_ids),
        "dataset_url": project.get("dataset_url", "") if str(project.get("dataset_url_status", "")).upper() != "BROKEN_URL" else "",
        "milestones": blueprint,
        "roadmap": blueprint,
        "is_tracked": tracked is not None,
        "tracking": serialize_user_project(tracked, db) if tracked else None,
        "tracking_status": tracked.status if tracked else "recommended",
    })
    return payload

def create_default_project_tasks(db, user, project, tracked_project):
    # Refresh generated guidance in place while preserving milestone status and student notes.
    existing_rows = db.query(models.ProjectMilestone).filter_by(
        project_id=tracked_project.id, user_id=user.id
    ).order_by(models.ProjectMilestone.order).all()
    had_milestones = bool(existing_rows)
    skills = project.get("skills") or project_skill_details(project.get("project_id"))
    if not skills:
        try:
            skills = json.loads(tracked_project.required_skills or "[]")
        except (TypeError, ValueError):
            skills = []
    if not skills and tracked_project.target_skill:
        skills = [{"skill_id": "", "skill_name": tracked_project.target_skill}]
    blueprint = generate_project_roadmap_blueprint(project, skills)
    for index, m_data in enumerate(blueprint):
        if index < len(existing_rows):
            milestone = existing_rows[index]
            milestone.title = m_data["title"]
            milestone.description = m_data["description"]
            milestone.objective = m_data["objective"]
            milestone.instructions = json.dumps(m_data["instructions"], ensure_ascii=False)
            milestone.expected_output = m_data["expected_output"]
            milestone.completion_criteria = json.dumps(m_data["completion_criteria"], ensure_ascii=False)
        else:
            milestone = models.ProjectMilestone(
                project_id=tracked_project.id,
                user_id=user.id,
                title=m_data["title"],
                description=m_data["description"],
                objective=m_data["objective"],
                instructions=json.dumps(m_data["instructions"], ensure_ascii=False),
                expected_output=m_data["expected_output"],
                completion_criteria=json.dumps(m_data["completion_criteria"], ensure_ascii=False),
                order=m_data["order"],
                status="not_started"
            )
            db.add(milestone)
            db.flush()
        if db.query(models.ProjectTask).filter_by(project_id=tracked_project.id, user_id=user.id, milestone_id=milestone.id).first():
            continue
        for t_data in m_data["tasks"]:
            duplicate = db.query(models.ProjectTask).filter_by(
                project_id=tracked_project.id,
                user_id=user.id,
                milestone_id=milestone.id,
                title=t_data["title"],
            ).first()
            if duplicate:
                continue
            task = models.ProjectTask(
                project_id=tracked_project.id,
                user_id=user.id,
                milestone_id=milestone.id,
                title=t_data["title"],
                description=t_data["description"],
                status="todo",
                priority=t_data.get("priority", "medium"),
                estimated_minutes=t_data.get("estimated_minutes", 60)
            )
            db.add(task)
            db.flush()
            skill_name = t_data.get("skill_name") or tracked_project.target_skill or "Project skill"
            skill_id = t_data.get("skill_id") or ""
            sync_task_skills(db, task, [ProjectTaskSkillInput(
                skill_id=skill_id,
                skill_name=skill_name,
                learning_type="Build",
                learning_outcome=t_data["description"]
            )])
    prior_progress = max(0, min(100, int(tracked_project.progress or 0)))
    if not had_milestones and (tracked_project.status == "completed" or prior_progress >= 100):
        for milestone in db.query(models.ProjectMilestone).filter_by(project_id=tracked_project.id, user_id=user.id).all():
            milestone.status = "completed"
            milestone.completed_at = tracked_project.completed_at or datetime.utcnow()
    elif not had_milestones and prior_progress > 0:
        generated = db.query(models.ProjectMilestone).filter_by(project_id=tracked_project.id, user_id=user.id).order_by(models.ProjectMilestone.order).all()
        completed_before = round(len(generated) * prior_progress / 100)
        for index, milestone in enumerate(generated):
            if index < completed_before:
                milestone.status = "completed"
                milestone.completed_at = datetime.utcnow()
            elif index == completed_before:
                milestone.status = "in_progress"
    refresh_project_milestone_progress(db, tracked_project)

def ensure_user_project_roadmap(db, user, tracked_project):
    source = dataset_project(tracked_project.source_project_id) if tracked_project.source_project_id else None
    if source:
        source["project_id"] = tracked_project.source_project_id
        source["skills"] = project_skill_details(tracked_project.source_project_id)
    else:
        try:
            skills = json.loads(tracked_project.required_skills or "[]")
        except (TypeError, ValueError):
            skills = []
        if not skills and tracked_project.target_skill:
            skills = [{"skill_id": "", "skill_name": tracked_project.target_skill}]
        technologies = []
        try:
            technologies = json.loads(tracked_project.technologies or "[]")
        except (TypeError, ValueError):
            pass
        source = {
            "project_id": tracked_project.source_project_id or tracked_project.title,
            "title": tracked_project.title,
            "description": tracked_project.description or "",
            "difficulty": tracked_project.difficulty or "Intermediate",
            "domain": ", ".join(technologies) or tracked_project.target_skill or "Student project",
            "estimated_hours": tracked_project.estimated_hours or 20,
            "skills": skills,
        }
    create_default_project_tasks(db, user, source, tracked_project)

def normalize_task_status(status):
    st = str(status or "").strip().lower()
    if st in {"completed", "done", "complete"}:
        return "completed"
    if st in {"todo", "pending", "incomplete", "not_started"}:
        return "todo"
    if st in {"in_progress", "active"}:
        return "in_progress"
    return "todo"

def normalize_priority(priority):
    if priority not in {"low", "medium", "high"}:
        raise HTTPException(422, "Invalid task priority")
    return priority

def canonical_skill_from_name(name):
    skill_table = goalmate_engine.gap_analyzer.skills
    id_col = goalmate_engine.gap_analyzer.skill_id_col
    name_col = goalmate_engine.gap_analyzer.skill_name_col
    requested = re.sub(r"[^a-z0-9]+", "", (name or "").lower())
    normalized = skill_table[name_col].astype(str).str.lower().str.replace(r"[^a-z0-9]+", "", regex=True)
    rows = skill_table[normalized == requested]
    if len(rows):
        return str(rows.iloc[0][id_col]), str(rows.iloc[0][name_col])
    return name.strip(), name.strip()

def sync_task_skills(db, task, skills):
    db.query(models.ProjectTaskSkill).filter_by(task_id=task.id).delete()
    if not skills:
        project = db.query(models.UserProject).filter_by(id=task.project_id, user_id=task.user_id).first()
        default_skill = (project.target_skill if project else "").strip()
        if default_skill:
            skill_id, skill_name = canonical_skill_from_name(default_skill)
            skills = [ProjectTaskSkillInput(skill_id=skill_id, skill_name=skill_name, learning_type="Apply")]
    for item in skills or []:
        skill_name = item.skill_name.strip()
        if not skill_name:
            continue
        skill_id = item.skill_id.strip() if item.skill_id else canonical_skill_from_name(skill_name)[0]
        db.add(models.ProjectTaskSkill(
            task_id=task.id,
            skill_id=skill_id,
            skill_name=skill_name,
            learning_type=item.learning_type or "Practice",
            learning_outcome=item.learning_outcome or f"Practice {skill_name} through project work.",
        ))

def update_skill_evidence_from_task(db, task):
    for skill in task.skills or []:
        progress = db.query(models.SkillProgress).filter_by(
            user_id=task.user_id,
            skill_id=skill.skill_id,
            evidence_type="Project Task",
            evidence_reference=str(task.id),
        ).first()
        if not progress:
            progress = models.SkillProgress(
                user_id=task.user_id,
                skill_id=skill.skill_id,
                skill_name=skill.skill_name,
                evidence_type="Project Task",
                evidence_reference=str(task.id),
            )
            db.add(progress)
        progress.progress_percentage = min(100, max(progress.progress_percentage or 0, 20))
        progress.last_updated = datetime.utcnow()

def project_progress(db, project_id, user_id):
    tasks = db.query(models.ProjectTask).filter_by(project_id=project_id, user_id=user_id).all()
    if not tasks:
        return 0
    completed = sum(task.status == "completed" for task in tasks)
    return round(completed / len(tasks) * 100)

def refresh_project_milestone_progress(db, project):
    milestones = db.query(models.ProjectMilestone).filter_by(
        project_id=project.id, user_id=project.user_id
    ).all()
    total = len(milestones)
    completed = sum(m.status == "completed" for m in milestones)
    progress = round(completed / total * 100) if total else 0
    current_status = project.status or "selected"
    if current_status in {"active", "in_progress", "paused", "archived"}:
        pass
    elif current_status == "completed" and total and completed == total:
        # Preserve historical completions; new completions go through submission.
        project.completed_at = project.completed_at or datetime.utcnow()
    elif current_status == "submitted" and total and completed == total:
        pass
    elif completed == total and total:
        project.status = "in_progress"  # 100% milestones; waiting on portfolio submission.
        project.completed_at = None
    elif completed or any(m.status == "in_progress" for m in milestones):
        project.status = "in_progress"
        project.completed_at = None
    else:
        project.status = "selected"
        project.completed_at = None
    project.progress = progress
    sync_project_roadmap_progress(db, project)
    return progress, completed, total

def sync_project_roadmap_progress(db, project):
    """Mirror milestone completion into the student's current career roadmap item."""
    user = db.query(models.User).filter_by(id=project.user_id).first()
    if not user:
        return None
    roadmap = get_current_roadmap_record(db, user)
    if not db.query(models.RoadmapItem).filter_by(user_id=user.id, roadmap_id=roadmap.id).first():
        generate_roadmap_snapshots(db, user, roadmap, create_items=True)
    item = find_roadmap_duplicate(
        db,
        user.id,
        roadmap.id,
        "project",
        project_id=project.source_project_id,
        title=project.title,
    )
    if not item:
        position = db.query(models.RoadmapItem).filter_by(user_id=user.id, roadmap_id=roadmap.id).count()
        item = models.RoadmapItem(
            user_id=user.id,
            roadmap_id=roadmap.id,
            semester=semester_for_position(roadmap.current_semester, position, position + 1),
            title=project.title,
            item_type="project",
            category="project",
            description=project.description or "",
            project_id=project.source_project_id,
            priority=3,
            status="planned",
            progress=0,
            source="project_plan",
            estimated_hours=max(1, float(project.estimated_hours or 20)),
            position=position,
        )
        db.add(item)
        db.flush()
    item.title = project.title
    item.description = project.description or ""
    item.progress = max(0, min(100, int(project.progress or 0)))
    item.completed_hours = item.estimated_hours * item.progress / 100
    item.status = (
        "completed" if project.status == "completed"
        else "in_progress" if project.status in {"in_progress", "submitted"}
        else "planned"
    )
    item.completed_at = project.completed_at if project.status == "completed" else None
    if item.status == "in_progress" and not item.start_date:
        item.start_date = datetime.utcnow()
    return item

def resolve_career_name(career_name: str) -> str:
    requested = (career_name or "").strip()
    if not requested:
        careers_list = all_careers()
        return careers_list[0] if careers_list else "AI/ML Engineer"

    if requested in CAREER_ALIASES:
        return CAREER_ALIASES[requested]

    careers = goalmate_engine.gap_analyzer.careers
    name_col = goalmate_engine.gap_analyzer.career_name_col
    if name_col:
        exact = careers[
            careers[name_col].astype(str).str.lower() == requested.lower()
        ]
        if len(exact) > 0:
            return str(exact.iloc[0][name_col])

        partial = careers[
            careers[name_col].astype(str).str.lower().str.contains(requested.lower(), regex=False)
        ]
        if len(partial) > 0:
            return str(partial.iloc[0][name_col])

    careers_list = all_careers()
    return careers_list[0] if careers_list else requested

def all_careers():
    careers = goalmate_engine.gap_analyzer.careers
    name_col = goalmate_engine.gap_analyzer.career_name_col
    if not name_col:
        return []
    return careers[name_col].dropna().astype(str).tolist()

def user_skill_records(skills):
    skill_table = goalmate_engine.gap_analyzer.skills
    id_col = goalmate_engine.gap_analyzer.skill_id_col
    name_col = goalmate_engine.gap_analyzer.skill_name_col
    records = []
    seen = set()

    for user_skill in skills:
        skill_id, skill_name = canonical_skill_from_name(user_skill.skill_name)
        if skill_id in seen:
            continue
        seen.add(skill_id)
        records.append({
            "skill_id": skill_id,
            "skill_name": skill_name,
            "proficiency": user_skill.proficiency,
        })

    return records

def build_learning_profile(user, db):
    skills = db.query(models.UserSkill).filter(models.UserSkill.user_id == user.id).all()
    user_skills = user_skill_records(skills)
    target_career = resolve_career_name(user.target_career)
    assigned_project_ids = {
        str(project.source_project_id).lower()
        for project in db.query(models.UserProject).filter_by(user_id=user.id).all()
        if project.source_project_id
    }

    gap_result = goalmate_engine.gap_analyzer.analyze(user_skills, target_career)
    for group_name in ("required_skills", "missing_skills", "unassessed_skills"):
        for skill in gap_result.get(group_name, []):
            links = goalmate_engine.recommender.learning_links_for_name(skill.get("skill_name"), skill.get("skill_id"))
            for field in ("category", "documentation_url", "video_url", "video_title", "video_creator", "video_match_scope"):
                skill[field] = links.get(field, "")
    focus_skills = gap_result["missing_skills"]
    recommendation_context = "gap"
    if not focus_skills:
        focus_skills = user_skills
        recommendation_context = "confirmed"
    projects = goalmate_engine.recommender.recommend_projects(
        focus_skills,
        context=recommendation_context,
        exclude_project_ids=assigned_project_ids,
        target_career=target_career,
        current_skills=user_skills,
    )
    resources = goalmate_engine.recommender.recommend_resources(
        focus_skills,
        context=recommendation_context
    )

    career_matches = goalmate_engine.gap_analyzer.match_all_careers(
        {skill["skill_id"] for skill in user_skills if int(skill.get("proficiency") or 0) >= 100}
    )
    career_matches.sort(key=lambda item: item["match_percentage"], reverse=True)

    return sanitize_nan({
        "user": {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "target": user.target_career,
            "resolved_target": target_career,
            "branch": user.branch,
            "year": user.year,
            "streak": user.streak,
            "learning_hours": user.learning_hours,
        },
        "skills": user_skills,
        "gap": gap_result,
        "projects": projects,
        "resources": resources,
        "career_matches": career_matches[:4],
    })


CAREER_STAGE_META = {
    "foundation": ("Foundation Building", "Build the fundamentals that support the rest of your career path."),
    "analysis": ("Data Analysis Skills", "Learn to clean, explore, and interpret data for useful decisions."),
    "core": ("Core Career Skills", "Develop the main skills employers expect for this role."),
    "visualization": ("Visualization & BI", "Turn analysis into clear dashboards, reports, and decisions."),
    "advanced": ("Advanced Specialization", "Build deeper expertise in the tools and methods used in this field."),
    "projects": ("Real-world Projects", "Apply your skills in practical work and build portfolio evidence."),
    "job_readiness": ("Job Readiness", "Bring your skills and project evidence together for your next career move."),
}

def career_stage_key(skill):
    stage = str(skill.get("stage") or "").lower()
    category = str(skill.get("category") or "").lower()
    name = str(skill.get("skill_name") or "").lower()
    text_value = f"{stage} {category} {name}"
    if any(word in text_value for word in ("visualization", "visualisation", "power bi", "tableau", "dashboard", "business intelligence")) or re.search(r"\bbi\b", text_value):
        return "visualization"
    if any(word in stage for word in ("advanced", "specialization", "deep learning", "generative", "fine-tuning", "deployment", "ml tools", "rag")):
        return "advanced"
    if any(word in text_value for word in ("data analysis", "data analytics", "statistical analysis", "business analysis", "data cleaning", "exploratory data", "hypothesis testing", "a/b testing")) or name == "statistics":
        return "analysis"
    if any(word in text_value for word in ("foundation", "fundamental", "beginner", "programming basics")):
        return "foundation"
    return "core"

def learning_streak_from_logs(logs, today=None):
    today = today or datetime.now().date()
    active_days = set()
    for log in logs:
        if (log.duration_minutes or 0) <= 0 or log.status not in {"session", "completed"} or not log.completed_at:
            continue
        active_days.add(log.completed_at.date())
    cursor = today if today in active_days else today - timedelta(days=1)
    streak = 0
    while cursor in active_days:
        streak += 1
        cursor -= timedelta(days=1)
    return streak

def build_career_journey(user, db, profile=None):
    profile = profile or build_learning_profile(user, db)
    gap = profile.get("gap", {})
    required = gap.get("required_skills", [])
    profile_skills = profile.get("skills", [])
    current_by_id = {str(row.get("skill_id")): row for row in profile_skills}
    skill_progress_rows = db.query(models.SkillProgress).filter_by(user_id=user.id).all()
    evidence_by_id = {}
    for row in skill_progress_rows:
        evidence_by_id[row.skill_id] = max(evidence_by_id.get(row.skill_id, 0), int(row.progress_percentage or 0))
    roadmap = db.query(models.StudentRoadmap).filter_by(user_id=user.id, is_current=True).first()
    roadmap_items = db.query(models.RoadmapItem).filter_by(
        user_id=user.id, roadmap_id=roadmap.id
    ).all() if roadmap else []
    skill_items = {str(item.skill_id): item for item in roadmap_items if item.item_type == "skill" and item.skill_id}
    logs = db.query(models.LearningLog).filter_by(user_id=user.id).order_by(models.LearningLog.completed_at.desc()).all()
    latest_resource_status = {}
    for log in logs:
        if log.resource_id and log.status != "session" and log.resource_id not in latest_resource_status:
            latest_resource_status[log.resource_id] = log.status

    by_stage = {key: [] for key in ("foundation", "analysis", "core", "visualization", "advanced")}
    resource_lookup = {}
    for resource in profile.get("resources", []):
        resource_lookup.setdefault(str(resource.get("skill_id") or ""), []).append({
            **resource,
            "status": latest_resource_status.get(str(resource.get("resource_id") or ""), "not_started"),
        })

    mastered_ids = set()
    learning_ids = set()
    for skill in required:
        skill_id = str(skill.get("skill_id") or "")
        current = current_by_id.get(skill_id, {})
        item = skill_items.get(skill_id)
        proficiency = max(int(current.get("proficiency") or 0), evidence_by_id.get(skill_id, 0))
        mastered = int(current.get("proficiency") or 0) >= 100 or bool(item and item.status == "completed")
        if mastered:
            proficiency = 100
            mastered_ids.add(skill_id)
            status = "mastered"
        else:
            # Project evidence can show learning progress, but only an explicit
            # skill confirmation or completed skill step counts as mastery.
            proficiency = min(proficiency, 99)
        if not mastered and (proficiency > 0 or (item and item.status in {"in_progress", "started"})):
            learning_ids.add(skill_id)
            status = "learning"
        elif not mastered:
            status = "missing"
        dataset_skill = goalmate_engine.recommender.dataset_skill(skill)
        dataset_id = str(dataset_skill.get("skill_id") or "") if dataset_skill else ""
        stage_key = career_stage_key(skill)
        by_stage[stage_key].append({
            **skill,
            "status": status,
            "progress": max(0, min(100, proficiency)),
            "documentation_url": skill.get("documentation_url") or (dataset_skill or {}).get("documentation_url", ""),
            "video_url": skill.get("video_url") or (dataset_skill or {}).get("video_url", ""),
            "video_title": skill.get("video_title") or (dataset_skill or {}).get("video_title", ""),
            "video_creator": skill.get("video_creator") or (dataset_skill or {}).get("video_creator", ""),
            "video_match_scope": skill.get("video_match_scope") or (dataset_skill or {}).get("video_match_scope", ""),
            "estimated_hours": max(1, float(skill.get("estimated_hours") or 4)),
            "resources": resource_lookup.get(dataset_id, []),
            "roadmap_item_id": item.id if item else None,
        })

    tracked_projects = db.query(models.UserProject).filter_by(user_id=user.id).order_by(models.UserProject.updated_at.desc()).all()
    serialized_projects = [serialize_user_project(project, db) for project in tracked_projects]
    progress_projects = [project for project in tracked_projects if project.status != "archived"]
    project_progress = round(sum(int(project.progress or 0) for project in progress_projects) / len(progress_projects)) if progress_projects else 0
    completed_projects = sum(project.status == "completed" for project in tracked_projects)
    project_ids = {str(project.source_project_id or "") for project in tracked_projects}
    milestone_rows = db.query(models.ProjectMilestone).filter_by(user_id=user.id).all()
    completed_project_milestones = sum(row.status == "completed" for row in milestone_rows)

    project_recommendations = [serialize_project_recommendation(project, user, db) for project in profile.get("projects", [])[:10]]
    for project in project_recommendations:
        matched = str(project.get("matched_skills") or project.get("skill_names") or "").lower()
        project["is_tracked"] = str(project.get("project_id") or "") in project_ids

    readiness_score = int(gap.get("match_percentage") or 0)
    journey_progress = round(readiness_score * 0.75 + project_progress * 0.25) if required else project_progress
    definitions = [key for key in ("foundation", "analysis", "core", "visualization", "advanced") if by_stage[key]]
    stage_keys = definitions + ["projects", "job_readiness"]
    stages = []
    for order, key in enumerate(stage_keys, start=1):
        title, description = CAREER_STAGE_META[key]
        stage_skills = by_stage.get(key, [])
        if key in by_stage:
            stage_value = round(sum(skill["progress"] for skill in stage_skills) / len(stage_skills)) if stage_skills else 0
            stage_resources = [resource for skill in stage_skills for resource in skill.get("resources", [])]
            stage_projects = [project for project in project_recommendations if any(
                name and name in str(project.get("matched_skills") or project.get("skill_names") or "").lower()
                for name in [str(skill.get("skill_name") or "").lower() for skill in stage_skills]
            )]
            stage_tasks = []
            estimated_hours = sum(float(skill.get("estimated_hours") or 0) for skill in stage_skills)
        elif key == "projects":
            stage_value = project_progress
            stage_resources = []
            stage_projects = project_recommendations
            stage_tasks = [
                {"title": milestone["title"], "status": milestone["status"], "project_title": project["title"]}
                for project in serialized_projects for milestone in project.get("milestones", [])
            ]
            estimated_hours = sum(float(project.get("estimated_hours") or 0) for project in project_recommendations)
        else:
            stage_value = round(readiness_score * 0.75 + project_progress * 0.25)
            stage_resources = []
            stage_projects = []
            stage_tasks = [{"title": "Complete remaining role skills", "status": "completed" if readiness_score == 100 else "in_progress" if readiness_score else "not_started"},
                           {"title": "Complete a portfolio project", "status": "completed" if completed_projects else "in_progress" if project_progress else "not_started"}]
            estimated_hours = 0
        stage_value = max(0, min(100, int(stage_value)))
        status = "completed" if stage_value == 100 and (key != "projects" or tracked_projects) else "in_progress" if stage_value > 0 else "upcoming"
        stages.append({
            "id": key, "order": order, "title": title, "description": description,
            "progress": stage_value, "status": status, "is_complete": status == "completed",
            "skills": stage_skills, "resources": stage_resources, "projects": stage_projects,
            "tasks": stage_tasks, "estimated_hours": round(estimated_hours, 1),
            "completed_skills": sum(skill["status"] == "mastered" for skill in stage_skills),
            "total_skills": len(stage_skills),
        })

    next_skill = next((skill for key in definitions for skill in by_stage[key] if skill["status"] != "mastered"), None)
    continue_item = next((item for item in roadmap_items if item.status in {"in_progress", "started"}), None)
    if continue_item:
        next_step = {"type": continue_item.item_type, "title": continue_item.title, "item_id": continue_item.id,
                     "skill_id": continue_item.skill_id, "status": continue_item.status}
    elif next_skill:
        next_step = {"type": "skill", "title": next_skill["skill_name"], "skill_name": next_skill["skill_name"],
                     "item_id": next_skill.get("roadmap_item_id"), "skill_id": next_skill.get("skill_id"),
                     "documentation_url": next_skill.get("documentation_url"), "video_url": next_skill.get("video_url"),
                     "status": next_skill["status"]}
    else:
        next_project = next((project for project in project_recommendations if not project.get("is_tracked")), None)
        next_step = {"type": "project", "title": next_project["title"], "project_id": next_project["project_id"]} if next_project else None
    return sanitize_nan({
        "target": profile.get("user", {}).get("resolved_target") or user.target_career or "",
        "overall_progress": journey_progress,
        "career_readiness": readiness_score,
        "skills_mastered": len(mastered_ids),
        "skills_currently_learning": len(learning_ids),
        "skills_required": len(required),
        "projects_completed": completed_projects,
        "projects_tracked": len(tracked_projects),
        "project_progress": project_progress,
        "milestones_completed": sum(stage["is_complete"] for stage in stages),
        "milestones_total": len(stages),
        "job_readiness_progress": round(readiness_score * 0.75 + project_progress * 0.25),
        "next_step": next_step,
        "stages": stages,
        "projects": serialized_projects[:4],
        "recent_activity": [serialize_learning_log(log) for log in logs if log.status in {"session", "completed"}][:5],
    })

@app.post("/api/signup")
def signup(req: SignupRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    email = _normalized_email(req.email)
    user = db.query(models.User).filter(func.lower(models.User.email) == email).first()
    if user:
        raise HTTPException(status_code=409, detail="This email is already registered. Please log in instead.")
    
    hashed_password = hash_password(req.password)
    new_user = models.User(
        name=req.name,
        email=email,
        password_hash=hashed_password,
        year=req.year,
        branch=req.branch,
        target_career=req.target,
        streak=0,
        learning_hours=0.0
    )
    db.add(new_user)
    try:
        db.commit()
    except Exception as exc:
        db.rollback()
        # A concurrent duplicate signup may win between the lookup and insert.
        if db.query(models.User).filter(func.lower(models.User.email) == email).first():
            raise HTTPException(status_code=409, detail="This email is already registered. Please log in instead.") from exc
        raise HTTPException(status_code=500, detail="Could not create account") from exc
    db.refresh(new_user)
    
    token = make_session(new_user, db)
    set_session_cookie(response, token, request)
    return {"user": {"id": new_user.id, "name": new_user.name, "email": new_user.email, "target": new_user.target_career, "branch": new_user.branch, "year": new_user.year}}

@app.get("/api/bootstrap")
def bootstrap():
    return {"careers": all_careers()}

@app.post("/api/login")
def login(req: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    email = _normalized_email(req.email)
    rate_key = _check_login_rate_limit(request, email)
    user = db.query(models.User).filter(func.lower(models.User.email) == email).first()
    if not user or not verify_password(req.password, user.password_hash):
        _record_login_failure(rate_key)
        raise HTTPException(status_code=400, detail="Invalid email or password")
    _clear_login_failures(rate_key)
    if not user.password_hash.startswith("pbkdf2_sha256$"):
        user.password_hash = hash_password(req.password)
        db.commit()
    token = make_session(user, db)
    set_session_cookie(response, token, request)
    return {"user": {"id": user.id, "name": user.name, "email": user.email, "target": user.target_career, "branch": user.branch, "year": user.year}}


@app.post("/api/logout")
def logout(
    request: Request,
    response: Response,
    authorization: str | None = Header(default=None),
    cookie_token: str | None = Cookie(default=None, alias=SESSION_COOKIE),
    db: Session = Depends(get_db),
):
    token = (cookie_token or "").strip()
    if not token and authorization:
        scheme, _, supplied = authorization.partition(" ")
        if scheme.lower() == "bearer":
            token = supplied.strip()
    if token:
        session = db.query(models.SessionToken).filter(models.SessionToken.token.in_([token, _token_digest(token)])).first()
        if session:
            db.delete(session)
            db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, secure=bool(os.getenv("VERCEL")) or request.url.scheme == "https", samesite="lax")
    return {"status": "ok"}

@app.get("/api/dashboard/{user_id}")
def get_dashboard(user_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    if user_id != user.id:
        raise HTTPException(status_code=404, detail="User not found")
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
        
    try:
        profile = build_learning_profile(user, db)
        gap_result = profile["gap"]
        next_skill = gap_result["missing_skills"][0] if gap_result["missing_skills"] else None
    except Exception as e:
        gap_result = {"match_percentage": 0, "missing_skills": []}
        next_skill = None

    return {
        "streak": user.streak,
        "learning_hours": user.learning_hours,
        "skills_completed": len(user.skills),
        "total_skills": len(user.skills) + len(gap_result["missing_skills"]),
        "readiness": gap_result["match_percentage"],
        "skill_gaps": gap_result["missing_skills"],
        "next_skill": next_skill["skill_name"] if next_skill else "All caught up!",
        "next_skill_reason": "Highest priority missing skill for " + user.target_career if next_skill else ""
    }

@app.get("/api/profile/{user_id}")
def get_learning_profile(user_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    if user_id != user.id:
        raise HTTPException(status_code=404, detail="User not found")
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    return build_learning_profile(user, db)

@app.put("/api/profile/{user_id}/skills")
def update_profile_skills(user_id: int, req: SkillsUpdateRequest, user=Depends(current_user), db: Session = Depends(get_db)):
    if user_id != user.id:
        raise HTTPException(status_code=404, detail="User not found")
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    skill_table = goalmate_engine.gap_analyzer.skills
    skill_name_col = goalmate_engine.gap_analyzer.skill_name_col
    db.query(models.UserSkill).filter(models.UserSkill.user_id == user.id).delete()
    seen = set()
    for item in req.skills:
        name = item.name.strip()
        if not name:
            continue
        _, canonical_name = canonical_skill_from_name(name)
        key = re.sub(r"[^a-z0-9]+", "", canonical_name.lower())
        if not key or key in seen:
            continue
        seen.add(key)
        db.add(models.UserSkill(
            user_id=user.id,
            skill_name=canonical_name,
            proficiency=max(0, min(100, int(item.proficiency or 0)))
        ))
    db.commit()
    return build_learning_profile(user, db)

@app.get("/api/projects/{user_id}")
def get_projects(user_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    if user_id != user.id:
        raise HTTPException(status_code=404, detail="User not found")
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
        
    try:
        profile = build_learning_profile(user, db)
        gap_result = profile["gap"]
        focus_skills = gap_result["missing_skills"] or profile["skills"]
        recommended_projects = goalmate_engine.recommender.recommend_projects(
            focus_skills,
            context="gap" if gap_result["missing_skills"] else "confirmed",
            target_career=profile["user"]["resolved_target"],
            current_skills=profile["skills"],
        )
    except:
        recommended_projects = []
        
    return sanitize_nan({"projects": recommended_projects})

@app.get("/api/me/project-recommendations")
def get_my_project_recommendations(user=Depends(current_user), db: Session = Depends(get_db)):
    profile = build_learning_profile(user, db)
    projects = [
        serialize_project_recommendation(project, user, db)
        for project in profile.get("projects", [])
    ]
    return {
        "target": profile["user"]["resolved_target"],
        "gap_skills": profile["gap"].get("missing_skills", []),
        "projects": projects,
    }

@app.get("/api/me/project-recommendations/{project_id}")
def get_my_project_recommendation(project_id: str, user=Depends(current_user), db: Session = Depends(get_db)):
    project = dataset_project(project_id)
    if not project:
        raise HTTPException(404, "Project not found")
    return serialize_project_recommendation(project, user, db)

@app.post("/api/me/project-recommendations/{project_id}/track")
def track_project_recommendation(project_id: str, req: ProjectTrackInput | None = None, user=Depends(current_user), db: Session = Depends(get_db)):
    project = dataset_project(project_id)
    if not project:
        raise HTTPException(404, "Project not found")
    raw_status = (req.status if req else "not_started") or "not_started"
    if raw_status in {"active", "start", "started"}:
        requested_status = "in_progress"
    elif raw_status in {"saved", "save", "selected", "not_started"}:
        requested_status = "selected"
    elif raw_status == "in_progress":
        requested_status = raw_status
    else:
        raise HTTPException(422, "A project must be selected or started here. Complete it through its milestone and portfolio submission flow.")

    tracked = tracked_project_for_dataset(db, user.id, project_id)
    skills = project_skill_details(project_id)
    target_skill = ", ".join(skill["skill_name"] for skill in skills[:3]) if skills else str(project.get("domain", "Engineering"))
    technology_names = list(dict.fromkeys([str(project.get("domain") or "Engineering")] + [s["skill_name"] for s in skills if s.get("skill_name")]))

    if not tracked:
        tracked = models.UserProject(
            user_id=user.id,
            title=str(project.get("title") or project.get("project_title") or "Recommended project"),
            description=str(project.get("description") or ""),
            target_skill=target_skill,
            source_project_id=str(project_id),
            difficulty=str(project.get("difficulty") or "Intermediate"),
            technologies=json.dumps(technology_names),
            required_skills=json.dumps(skills),
            estimated_hours=float(project.get("estimated_hours") or 20),
            start_date=datetime.now().date().isoformat(),
            status=requested_status,
            progress=0,
        )
        db.add(tracked)
        db.flush()
        create_default_project_tasks(db, user, {**project, "project_id": str(project_id)}, tracked)
    else:
        # Refresh descriptive metadata from the recommendation dataset while preserving task progress.
        tracked.difficulty = str(project.get("difficulty") or tracked.difficulty or "Intermediate")
        tracked.technologies = json.dumps(technology_names)
        tracked.required_skills = json.dumps(skills)
        tracked.estimated_hours = float(project.get("estimated_hours") or tracked.estimated_hours or 20)
        # Prevent duplicates: project already exists! Ensure tasks/milestones exist
        create_default_project_tasks(db, user, {**project, "project_id": str(project_id)}, tracked)
        if requested_status == "in_progress" and tracked.status in {"selected", "not_started", "paused"}:
            tracked.status = "in_progress"
    refresh_project_milestone_progress(db, tracked)

    notify(db, user.id, "Project roadmap ready", f"{tracked.title} roadmap and tasks are tracked.", "project", tracked.id)
    db.commit()
    return serialize_user_project(tracked, db)

@app.post("/api/me/user-projects/{project_id}/submit")
def submit_user_project(project_id: int, req: ProjectSubmissionInput, user=Depends(current_user), db: Session = Depends(get_db)):
    project = db.query(models.UserProject).filter_by(id=project_id, user_id=user.id).first()
    if not project:
        raise HTTPException(404, "Project not found")
    milestones = db.query(models.ProjectMilestone).filter_by(project_id=project.id, user_id=user.id).all()
    if not milestones or any(milestone.status != "completed" for milestone in milestones):
        raise HTTPException(409, "Complete every project milestone before submitting portfolio work")

    github_url = req.github_url.strip()
    parsed_github = urlparse(github_url)
    if parsed_github.scheme != "https" or parsed_github.hostname not in {"github.com", "www.github.com"}:
        raise HTTPException(422, "Enter a valid HTTPS GitHub repository URL")
    demo_url = req.demo_url.strip()
    if demo_url:
        parsed_demo = urlparse(demo_url)
        if parsed_demo.scheme not in {"https", "http"} or not parsed_demo.hostname:
            raise HTTPException(422, "Enter a valid live demo URL")
    screenshot_urls = []
    for image_url in req.screenshot_urls:
        image_url = image_url.strip()
        if not image_url:
            continue
        parsed_image = urlparse(image_url)
        if parsed_image.scheme not in {"https", "http"} or not parsed_image.hostname:
            raise HTTPException(422, "Screenshot links must be valid HTTP or HTTPS URLs")
        screenshot_urls.append(image_url)

    project.github_url = github_url
    project.demo_url = demo_url
    project.submission_description = req.description.strip()
    project.screenshot_urls = json.dumps(screenshot_urls, ensure_ascii=False)
    if req.technologies is not None:
        project.technologies = json.dumps(list(dict.fromkeys(item.strip() for item in req.technologies if item.strip())), ensure_ascii=False)
    project.submitted_at = datetime.utcnow()
    project.status = "submitted"
    project.progress = 100
    sync_project_roadmap_progress(db, project)
    db.commit()
    return serialize_user_project(project, db)

@app.post("/api/analyze_cv")
async def analyze_cv(
    file: UploadFile = File(...),
    target_career: str = Form(...)
):
    temp_path = None
    try:
        suffix = Path(file.filename).suffix
        if suffix.lower() not in [".pdf", ".doc", ".docx", ".txt"]:
            raise HTTPException(status_code=400, detail="Unsupported file format. Please upload PDF, DOCX or TXT.")

        fd, temp_path = tempfile.mkstemp(suffix=suffix)
        total_bytes = 0
        with os.fdopen(fd, "wb") as target:
            while chunk := await file.read(64 * 1024):
                total_bytes += len(chunk)
                if total_bytes > MAX_UPLOAD_BYTES:
                    raise HTTPException(status_code=413, detail="File is too large. Maximum upload size is 4 MB.")
                target.write(chunk)

        if total_bytes == 0:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")

        result = goalmate_engine.analyze_cv(temp_path, resolve_career_name(target_career))
        return sanitize_nan(result)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Could not analyze this file. Please check the file and try again.")
    finally:
        try:
            await file.close()
        except Exception:
            pass
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass

# ── Careers list ──
@app.get("/api/careers")
def get_careers():
    return {"careers": all_careers()}

# ── Resources list ──
@app.get("/api/resources")
def get_resources(skill: str = None):
    resources_df = goalmate_engine.recommender.resources
    skill_col = goalmate_engine.recommender._find_column(
        resources_df,
        ["skill_id", "skill", "skills", "skill_name"]
    )
    results = []
    for _, row in resources_df.iterrows():
        item = row.to_dict()
        searchable = " ".join(str(v) for v in item.values()).lower()
        if skill and skill_col:
            requested_skill = skill.lower()
            if requested_skill not in str(item.get(skill_col, "")).lower() and requested_skill not in searchable:
                continue
        # Ensure NaN → None for JSON serialization
        results.append({k: (v if v == v else None) for k, v in item.items()})
        if len(results) >= 50:
            break
    return {"resources": results}

# Authenticated application APIs. All user state is scoped by the session token,
# never by a user id supplied by the browser.
@app.get("/api/me")
def get_me(user=Depends(current_user)):
    return {"id": user.id, "name": user.name, "email": user.email, "target": user.target_career, "branch": user.branch, "year": user.year}

@app.get("/api/me/profile")
def get_my_profile(user=Depends(current_user), db: Session = Depends(get_db)):
    return build_learning_profile(user, db)

@app.put("/api/me/profile")
def update_my_profile(req: ProfileUpdateRequest, user=Depends(current_user), db: Session = Depends(get_db)):
    old_target = user.target_career
    if req.name is not None and req.name.strip():
        user.name = req.name.strip()
    if req.year is not None:
        user.year = req.year.strip()
    if req.branch is not None:
        user.branch = req.branch.strip()
    if req.target_career is not None and req.target_career.strip():
        user.target_career = resolve_career_name(req.target_career)
    if user.target_career != old_target:
        roadmap, profile = refresh_role_recommendations(db, user, version_bump=True)
        notify(db, user.id, "Career goal updated", f"Your roadmap now reflects {user.target_career}.", "career")
        db.commit()
        profile["roadmap_update"] = {
            "roadmap_id": roadmap.id,
            "target_role_name": roadmap.target_role_name,
            "version": roadmap.version,
        }
        return profile
    else:
        notify(db, user.id, "Profile updated", "Your profile changes were saved.", "profile")
    db.commit()
    return build_learning_profile(user, db)

@app.get("/api/me/skills")
def get_my_skills(user=Depends(current_user), db: Session = Depends(get_db)):
    return build_learning_profile(user, db)["skills"]

@app.put("/api/me/skills")
def put_my_skills(req: SkillsUpdateRequest, user=Depends(current_user), db: Session = Depends(get_db)):
    db.query(models.UserSkill).filter(models.UserSkill.user_id == user.id).delete()
    seen = set()
    for item in req.skills:
        name = item.name.strip()
        if name:
            _, canonical_name = canonical_skill_from_name(name)
            key = re.sub(r"[^a-z0-9]+", "", canonical_name.lower())
            if not key or key in seen:
                continue
            seen.add(key)
            db.add(models.UserSkill(user_id=user.id, skill_name=canonical_name, proficiency=max(0, min(100, item.proficiency))))
    notify(db, user.id, "Skills updated", "Your skill profile and recommendations were recalculated.", "skills")
    db.commit()
    return build_learning_profile(user, db)

@app.put("/api/me/career")
def put_my_career(req: CareerInput, user=Depends(current_user), db: Session = Depends(get_db)):
    old_target = user.target_career
    user.target_career = resolve_career_name(req.target_career)
    roadmap = None
    if user.target_career != old_target:
        roadmap, _ = refresh_role_recommendations(db, user, version_bump=True)
    notify(db, user.id, "Career goal updated", f"Your roadmap now reflects {user.target_career}.", "career")
    db.commit()
    return {
        "target": user.target_career,
        "roadmap": {
            "id": roadmap.id,
            "target_role_name": roadmap.target_role_name,
            "version": roadmap.version,
        } if roadmap else None,
    }

@app.get("/api/skills")
def get_skills():
    table = goalmate_engine.gap_analyzer.skills
    return {"skills": table.fillna("").to_dict(orient="records")}

@app.get("/api/skills/{skill_id}")
def get_skill(skill_id: str, user=Depends(current_user), db: Session = Depends(get_db)):
    analyzer = goalmate_engine.gap_analyzer
    rows = analyzer.skills[analyzer.skills[analyzer.skill_id_col].astype(str) == skill_id]
    if len(rows) == 0: raise HTTPException(404, "Skill not found")
    skill = rows.iloc[0].fillna().to_dict()
    skill.update(skill_learning_links(skill_id))
    name = str(skill[analyzer.skill_name_col])
    current = next((s.proficiency for s in user.skills if s.skill_name.lower() == name.lower()), 0)
    profile = build_learning_profile(user, db)
    gap = next((g for g in profile["gap"]["required_skills"] if str(g["skill_id"]) == skill_id), None)
    resources = [x for x in profile["resources"] if skill_id in str(x)]
    projects = [x for x in profile["projects"] if skill_id in str(x)]
    return {"skill": skill, "current_proficiency": current, "gap": gap, "resources": resources, "projects": projects}

@app.get("/api/me/recommendations")
def get_recommendations(user=Depends(current_user), db: Session = Depends(get_db)):
    roadmap = get_current_roadmap_record(db, user)
    generate_roadmap_snapshots(db, user, roadmap, create_items=False)
    db.commit()
    added = {
        (i.item_type, i.skill_id or "", i.resource_id or "", i.project_id or "")
        for i in db.query(models.RoadmapItem).filter_by(user_id=user.id, roadmap_id=roadmap.id).all()
    }
    rows = db.query(models.StudentRecommendation).filter_by(user_id=user.id, roadmap_id=roadmap.id).order_by(models.StudentRecommendation.recommended_at.desc()).all()
    payload = {"skills": [], "resources": [], "projects": [], "items": []}
    for rec in rows:
        item = serialize_recommendation(rec, added)
        payload["items"].append(item)
        payload[f"{rec.recommendation_type}s"].append(item)
    return payload

@app.get("/api/me/roadmap")
def get_roadmap(user=Depends(current_user), db: Session = Depends(get_db)):
    return _build_roadmap_payload(user, db)[0]

def _build_roadmap_payload(user, db):
    roadmap = get_current_roadmap_record(db, user)
    # Snapshot generation builds a full recommendation profile and can be expensive.
    # Only do that work on first load or when one half of the roadmap is missing;
    # normal reads can use the saved recommendation and item rows directly.
    has_recommendations = db.query(models.StudentRecommendation.id).filter_by(
        user_id=user.id, roadmap_id=roadmap.id
    ).first()
    has_items = db.query(models.RoadmapItem.id).filter_by(
        user_id=user.id, roadmap_id=roadmap.id
    ).first()
    if not has_recommendations or not has_items:
        generate_roadmap_snapshots(db, user, roadmap, create_items=True)
        db.commit()
    items = db.query(models.RoadmapItem).filter_by(user_id=user.id, roadmap_id=roadmap.id).order_by(models.RoadmapItem.semester, models.RoadmapItem.position, models.RoadmapItem.created_at).all()
    profile = build_learning_profile(user, db)
    journey = build_career_journey(user, db, profile)
    progress = journey["overall_progress"]
    semesters = db.query(models.StudentSemesterStatus).filter_by(user_id=user.id, roadmap_id=roadmap.id).order_by(models.StudentSemesterStatus.semester).all()
    recommendations = db.query(models.StudentRecommendation).filter_by(user_id=user.id, roadmap_id=roadmap.id).order_by(models.StudentRecommendation.recommended_at.desc()).all()
    added = {(i.item_type, i.skill_id or "", i.resource_id or "", i.project_id or "") for i in items}
    payload = {
        "roadmap": {
            "id": roadmap.id,
            "student_id": roadmap.user_id,
            "target_role_id": roadmap.target_role_id,
            "target_role_name": roadmap.target_role_name,
            "current_semester": roadmap.current_semester,
            "branch_id": roadmap.branch_id,
            "version": roadmap.version,
            "status": roadmap.status,
            "created_at": roadmap.created_at.isoformat() if roadmap.created_at else None,
            "updated_at": roadmap.updated_at.isoformat() if roadmap.updated_at else None,
        },
        "semesters": [{"semester": s.semester, "status": s.status, "progress": s.progress} for s in semesters],
        "items": [serialize_item(i) for i in items],
        "career_journey": journey,
        "recommendations": [serialize_recommendation(r, added) for r in recommendations],
        "progress": progress,
        "completed": sum(i.status == "completed" for i in items),
        "active": sum(i.status in {"started", "in_progress"} for i in items),
    }
    return payload, profile

@app.post("/api/me/roadmap/items")
def add_roadmap_item(req: RoadmapItemInput, user=Depends(current_user), db: Session = Depends(get_db)):
    roadmap = get_current_roadmap_record(db, user)
    if req.recommendation_id:
        rec = db.query(models.StudentRecommendation).filter_by(id=req.recommendation_id, user_id=user.id, roadmap_id=roadmap.id).first()
        if not rec:
            raise HTTPException(404, "Recommendation not found")
        item, created = roadmap_item_from_recommendation(db, user, roadmap, rec)
        notify(db, user.id, "Added to roadmap" if created else "Already in roadmap", f"{item.title} is on your roadmap.", "roadmap", item.id)
        db.commit()
        return serialize_item(item)
    duplicate = find_roadmap_duplicate(db, user.id, roadmap.id, req.item_type, req.skill_id, req.resource_id, req.project_id, req.title)
    if duplicate: raise HTTPException(409, "This item is already on your roadmap")
    position = db.query(models.RoadmapItem).filter_by(user_id=user.id, roadmap_id=roadmap.id).count()
    item = models.RoadmapItem(
        user_id=user.id, roadmap_id=roadmap.id, semester=req.semester or semester_for_position(roadmap.current_semester, position, position + 1),
        title=req.title.strip(), item_type=req.item_type, category=req.item_type,
        description=req.description, skill_id=req.skill_id, resource_id=req.resource_id, project_id=req.project_id,
        priority=max(1,min(5,req.priority)), status="planned", source="manual",
        estimated_hours=max(1,req.estimated_hours), position=position
    )
    db.add(item); db.flush(); log_roadmap_activity(db, user.id, roadmap.id, item.id, action="added", new_status=item.status); notify(db, user.id, "Added to roadmap", f"{item.title} is ready when you are.", "roadmap", item.id); db.commit()
    return serialize_item(item)

@app.patch("/api/me/roadmap/items/{item_id}")
def patch_roadmap_item(item_id: int, req: RoadmapPatch, user=Depends(current_user), db: Session = Depends(get_db)):
    item = db.query(models.RoadmapItem).filter_by(id=item_id, user_id=user.id).first()
    if not item: raise HTTPException(404, "Roadmap item not found")
    old_status = item.status
    if req.progress is not None:
        item.progress = max(0, min(100, req.progress)); item.completed_hours = item.estimated_hours * item.progress / 100
        if item.progress == 100: req.status = "completed"
    if req.status is not None:
        normalized = "in_progress" if req.status == "started" else req.status
        if normalized not in {"recommended", "planned", "not_started", "in_progress", "completed", "skipped", "locked", "paused"}: raise HTTPException(422, "Invalid status")
        item.status = normalized
        if normalized == "in_progress" and not item.start_date: item.start_date = datetime.utcnow()
        if req.status == "completed": item.progress = 100; item.completed_at = datetime.utcnow(); item.completed_hours = item.estimated_hours
        if normalized == "completed" and item.item_type == "skill":
            skill_id, skill_name = canonical_skill_from_name(item.title)
            user_skill = next((skill for skill in user.skills if skill.skill_name.strip().lower() == skill_name.strip().lower()), None)
            if user_skill:
                user_skill.proficiency = 100
            else:
                db.add(models.UserSkill(user_id=user.id, skill_name=skill_name, proficiency=100))
        sync_item_recommendation_status(db, item, normalized)
    if req.priority is not None: item.priority = max(1, min(5, req.priority))
    if req.position is not None: item.position = max(0, req.position)
    log_roadmap_activity(db, user.id, item.roadmap_id, item.id, item.recommendation_id, "updated", old_status, item.status)
    notify(db, user.id, "Roadmap updated", f"{item.title} is now {item.progress}% complete.", "roadmap", item.id); db.commit()
    return serialize_item(item)

@app.delete("/api/me/roadmap/items/{item_id}")
def delete_roadmap_item(item_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    item = db.query(models.RoadmapItem).filter_by(id=item_id, user_id=user.id).first()
    if not item: raise HTTPException(404, "Roadmap item not found")
    if item.recommendation_id:
        rec = db.query(models.StudentRecommendation).filter_by(id=item.recommendation_id, user_id=user.id).first()
        if rec:
            rec.roadmap_item_id = None
            rec.status = "pending"
    log_roadmap_activity(db, user.id, item.roadmap_id, item.id, item.recommendation_id, "removed", item.status, "removed")
    db.delete(item); notify(db, user.id, "Roadmap item removed", "Your overall progress was recalculated.", "roadmap"); db.commit(); return {"ok": True}

@app.post("/api/me/roadmap/recalculate")
def recalculate_roadmap(user=Depends(current_user), db: Session = Depends(get_db)):
    refresh_role_recommendations(db, user, version_bump=True)
    db.commit()
    roadmap, profile = _build_roadmap_payload(user, db)
    return {"roadmap": roadmap, "profile": profile}

@app.get("/api/me/daily-plan")
def get_daily_plan(user=Depends(current_user), db: Session = Depends(get_db)):
    today = datetime.now().date().isoformat(); plan = db.query(models.DailyPlan).filter_by(user_id=user.id, plan_date=today).first()
    if not plan: return {"date": today, "items": [], "total_minutes": 0}
    return {"id": plan.id, "date": plan.plan_date, "title": plan.title, "total_minutes": plan.total_minutes, "items": [{"id": i.id, "title": i.title, "duration": i.duration, "status": i.status, "roadmap_item_id": i.roadmap_item_id, "task_id": i.task_id, "skill_name": i.skill_name} for i in plan.items]}

@app.post("/api/me/daily-plan")
def add_daily_plan_item(req: DailyPlanInput, user=Depends(current_user), db: Session = Depends(get_db)):
    today = req.plan_date or datetime.now().date().isoformat(); plan = db.query(models.DailyPlan).filter_by(user_id=user.id, plan_date=today).first()
    if not plan: plan = models.DailyPlan(user_id=user.id, plan_date=today, title=req.title); db.add(plan); db.flush()
    title = req.title
    skill_name = req.skill_name
    if req.roadmap_item_id:
        roadmap = db.query(models.RoadmapItem).filter_by(id=req.roadmap_item_id, user_id=user.id).first()
        if not roadmap: raise HTTPException(404, "Roadmap item not found")
        title = roadmap.title
    if req.task_id:
        task = db.query(models.ProjectTask).filter_by(id=req.task_id, user_id=user.id).first()
        if not task: raise HTTPException(404, "Project task not found")
        title = task.title
        skill_name = skill_name or (task.skills[0].skill_name if task.skills else "")
    item = models.DailyPlanItem(daily_plan_id=plan.id, roadmap_item_id=req.roadmap_item_id, task_id=req.task_id, skill_name=skill_name, title=title, start_time=req.start_time, end_time=req.end_time, duration=max(5, req.total_minutes))
    db.add(item); plan.total_minutes += item.duration; notify(db, user.id, "Plan updated", f"{title} was added to today's plan.", "daily_plan", plan.id); db.commit(); return get_daily_plan(user, db)

@app.patch("/api/me/daily-plan/items/{plan_item_id}")
def patch_daily_plan_item(plan_item_id: int, req: DailyPlanItemPatch, user=Depends(current_user), db: Session = Depends(get_db)):
    item = db.query(models.DailyPlanItem).join(models.DailyPlan).filter(models.DailyPlanItem.id == plan_item_id, models.DailyPlan.user_id == user.id).first()
    if not item: raise HTTPException(404, "Plan item not found")
    item.status = req.status
    if req.status == "completed":
        if item.completed_at is None:
            item.completed_at = datetime.utcnow()
        focus_log_key = f"daily_focus_item:{item.id}"
        focus_log = db.query(models.LearningLog).filter_by(user_id=user.id, notes=focus_log_key, status="session").first()
        if not focus_log:
            db.add(models.LearningLog(
                user_id=user.id, skill_name=item.skill_name or item.title,
                activity_type="study", title=item.title,
                duration_minutes=item.duration or 0, notes=focus_log_key,
                status="session", completed_at=datetime.utcnow(),
            ))
            user.learning_hours = (user.learning_hours or 0) + ((item.duration or 0) / 60)
        if item.roadmap_item_id:
            roadmap = db.query(models.RoadmapItem).filter_by(id=item.roadmap_item_id, user_id=user.id).first()
            if roadmap and roadmap.status not in {"completed", "skipped"}:
                roadmap.status = "in_progress"
                if not roadmap.start_date:
                    roadmap.start_date = datetime.utcnow()
        if item.task_id:
            task = db.query(models.ProjectTask).filter_by(id=item.task_id, user_id=user.id).first()
            if task:
                task.status = "completed"
                task.completed_at = datetime.utcnow()
                update_skill_evidence_from_task(db, task)
                project = db.query(models.UserProject).filter_by(id=task.project_id, user_id=user.id).first()
                if project:
                    project.progress = project_progress(db, project.id, user.id)
    notify(db, user.id, "Daily task updated", f"{item.title} was marked {req.status}.", "daily_plan", item.id); db.commit(); return get_daily_plan(user, db)

@app.delete("/api/me/daily-plan/items/{plan_item_id}")
def delete_daily_plan_item(plan_item_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    item = db.query(models.DailyPlanItem).join(models.DailyPlan).filter(models.DailyPlanItem.id == plan_item_id, models.DailyPlan.user_id == user.id).first()
    if not item: raise HTTPException(404, "Plan item not found")
    plan = db.query(models.DailyPlan).filter_by(id=item.daily_plan_id, user_id=user.id).first()
    if plan:
        plan.total_minutes = max(0, (plan.total_minutes or 0) - (item.duration or 0))
    db.delete(item)
    db.commit()
    return get_daily_plan(user, db)

@app.get("/api/me/notifications")
def get_notifications(user=Depends(current_user), db: Session = Depends(get_db)):
    items = db.query(models.Notification).filter_by(user_id=user.id).order_by(models.Notification.created_at.desc()).limit(30).all()
    return {"unread": sum(not n.is_read for n in items), "items": [{"id": n.id, "title": n.title, "message": n.message, "is_read": n.is_read, "created_at": n.created_at.isoformat(), "entity_type": n.related_entity_type, "entity_id": n.related_entity_id} for n in items]}

@app.patch("/api/me/notifications/{notification_id}/read")
def read_notification(notification_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    n = db.query(models.Notification).filter_by(id=notification_id, user_id=user.id).first()
    if not n: raise HTTPException(404, "Notification not found")
    n.is_read = True; db.commit(); return {"ok": True}

@app.post("/api/me/notifications/read-all")
def read_all_notifications(user=Depends(current_user), db: Session = Depends(get_db)):
    db.query(models.Notification).filter_by(user_id=user.id, is_read=False).update({"is_read": True}); db.commit(); return {"ok": True}

@app.get("/api/me/dashboard")
def get_my_dashboard(user=Depends(current_user), db: Session = Depends(get_db)):
    roadmap, profile = _build_roadmap_payload(user, db); plan = get_daily_plan(user, db)
    projects = db.query(models.UserProject).filter_by(user_id=user.id).all()
    tasks = db.query(models.ProjectTask).filter_by(user_id=user.id).all()
    logs = db.query(models.LearningLog).filter_by(user_id=user.id).order_by(models.LearningLog.completed_at.desc()).all()
    journey = roadmap.get("career_journey") or build_career_journey(user, db, profile)
    focus_items = [item for item in plan.get("items", []) if item.get("status") != "completed"]
    focus_suggestion = None
    if not focus_items and journey.get("next_step"):
        next_step = journey["next_step"]
        focus_suggestion = {"title": next_step["title"], "skill_name": next_step.get("skill_name") or next_step["title"],
                            "duration": 30, "roadmap_item_id": next_step.get("item_id"),
                            "documentation_url": next_step.get("documentation_url", ""),
                            "video_url": next_step.get("video_url", ""), "suggested": True}
    recent_activity = [serialize_learning_log(log) for log in logs if log.status in {"session", "completed"}][:5]
    skills_mastered = sum(int(skill.get("proficiency") or 0) >= 100 for skill in profile.get("skills", []))
    learning_skill_names = {str(skill.get("skill_name") or "").lower() for skill in profile.get("skills", []) if 0 < int(skill.get("proficiency") or 0) < 100}
    learning_skill_names.update(str(item.get("title") or "").lower() for item in roadmap.get("items", [])
                                if item.get("type") == "skill" and item.get("status") in {"in_progress", "started"})
    upcoming_milestones = [stage for stage in journey.get("stages", []) if stage.get("status") != "completed"][:3]
    return {
        "roadmap": roadmap,
        "career_journey": journey,
        "readiness": profile["gap"]["match_percentage"],
        "skills_mastered": skills_mastered,
        "skills_currently_learning": len(learning_skill_names),
        "skills_learned": skills_mastered,
        "skills_remaining": len(profile["gap"]["missing_skills"]),
        "skill_gaps": profile["gap"]["missing_skills"],
        "today": {**plan, "focus_items": focus_items, "suggestion": focus_suggestion},
        "continue_learning": journey.get("next_step"),
        "upcoming_milestones": upcoming_milestones,
        "recent_activity": recent_activity,
        "learning_streak_days": learning_streak_from_logs(logs),
        "target": user.target_career,
        "student": {"name": user.name or "Student", "target": user.target_career or "Choose a career goal",
                    "branch": user.branch or "", "year": user.year or "",
                    "current_semester": current_semester_from_user(user)},
        "active_projects": sum(p.status == "in_progress" for p in projects),
        "selected_projects": sum(p.status == "selected" for p in projects),
        "submitted_projects": sum(p.status == "submitted" for p in projects),
        "archived_projects": sum(p.status == "archived" for p in projects),
        "completed_projects": sum(p.status == "completed" for p in projects),
        "projects": journey.get("projects", []),
        "milestones_completed": journey.get("milestones_completed", 0),
        "milestones_total": journey.get("milestones_total", 0),
        "pending_tasks": sum(t.status != "completed" for t in tasks),
        "completed_tasks": sum(t.status == "completed" for t in tasks),
        "recent_learning_activity": len(logs),
    }

def build_progress_report_data(user, db):
    roadmap = get_roadmap(user, db)
    profile = build_learning_profile(user, db)
    projects = db.query(models.UserProject).filter_by(user_id=user.id).order_by(models.UserProject.created_at.desc()).all()
    logs = db.query(models.LearningLog).filter_by(user_id=user.id).order_by(models.LearningLog.completed_at.desc()).limit(30).all()
    items = roadmap.get("items", [])
    return {
        "student": {
            "name": user.name or "Student",
            "email": user.email or "",
            "branch": user.branch or "Not provided",
            "year": user.year or "Not provided",
            "target": profile["user"]["resolved_target"],
        },
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "roadmap": {
            "progress": roadmap.get("progress", 0),
            "completed": [item for item in items if item.get("status") == "completed"],
            "in_progress": [item for item in items if item.get("status") in {"started", "in_progress"}],
            "pending": [item for item in items if item.get("status") not in {"completed", "skipped", "locked", "started", "in_progress"}],
        },
        "skills": {
            "acquired": [skill for skill in profile.get("skills", []) if int(skill.get("proficiency") or 0) >= 100],
            "learning": [skill for skill in profile.get("skills", []) if int(skill.get("proficiency") or 0) < 100],
            "gaps": profile.get("gap", {}).get("missing_skills", []),
        },
        "projects": [serialize_user_project(project, db) for project in projects],
        "recent_logs": [serialize_learning_log(log) for log in logs],
    }

def report_lines(data):
    student = data["student"]
    lines = [
        "GoalMate Progress Report",
        f"Student: {student['name']} ({student['email']})",
        f"Branch / Year: {student['branch']} / {student['year']}",
        f"Target role: {student['target']}",
        f"Generated: {data['generated_at']}",
        "",
        f"Overall roadmap completion: {data['roadmap']['progress']}%",
        f"Completed roadmap tasks: {len(data['roadmap']['completed'])}",
        f"In-progress roadmap tasks: {len(data['roadmap']['in_progress'])}",
        f"Pending roadmap tasks: {len(data['roadmap']['pending'])}",
        "",
        "Completed and in-progress roadmap tasks:",
    ]
    for item in (data["roadmap"]["completed"] + data["roadmap"]["in_progress"])[:12]:
        lines.append(f"- {item['title']} ({item['status']}, {item.get('progress', 0)}%)")
    if not data["roadmap"]["completed"] and not data["roadmap"]["in_progress"]:
        lines.append("- No completed or in-progress roadmap tasks yet.")
    lines.extend(["", "Skills:"])
    acquired = data["skills"]["acquired"]
    learning = data["skills"]["learning"]
    gaps = data["skills"]["gaps"]
    lines.append("Acquired: " + (", ".join(skill["skill_name"] for skill in acquired[:12]) if acquired else "None recorded yet."))
    lines.append("Currently learning: " + (", ".join(skill["skill_name"] for skill in learning[:12]) if learning else "None recorded yet."))
    lines.append("Remaining target gaps: " + (", ".join(skill["skill_name"] for skill in gaps[:12]) if gaps else "No open target gaps."))
    lines.extend(["", "Projects:"])
    for project in data["projects"][:12]:
        lines.append(f"- {project['title']} ({project['status']}, {project.get('progress', 0)}%)")
    if not data["projects"]:
        lines.append("- No tracked projects yet.")
    lines.extend(["", "Recommended next steps:"])
    if gaps:
        lines.append(f"- Learn {gaps[0]['skill_name']} next because it is still required for the target role.")
    if data["roadmap"]["pending"]:
        lines.append(f"- Continue roadmap task: {data['roadmap']['pending'][0]['title']}.")
    if not data["projects"]:
        lines.append("- Save or start one recommended project to build portfolio evidence.")
    if data["recent_logs"]:
        lines.extend(["", "Recent learning activity:"])
        for log in data["recent_logs"][:8]:
            lines.append(f"- {log['title'] or log['skill_name']} ({log['duration_minutes']} min)")
    return lines

def fallback_pdf(lines):
    def pdf_escape(value):
        return str(value).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    pages = []
    for start in range(0, len(lines), 42):
        content = ["BT", "/F1 11 Tf", "50 780 Td", "14 TL"]
        for index, line in enumerate(lines[start:start + 42]):
            if index:
                content.append("T*")
            content.append(f"({pdf_escape(line[:110])}) Tj")
        content.append("ET")
        pages.append("\n".join(content))

    objects = ["<< /Type /Catalog /Pages 2 0 R >>"]
    page_refs = []
    for page_index, content in enumerate(pages):
        content_obj_id = 3 + page_index * 2
        page_obj_id = content_obj_id + 1
        objects.append(f"<< /Length {len(content.encode('utf-8'))} >>\nstream\n{content}\nendstream")
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> /Contents {content_obj_id} 0 R >>")
        page_refs.append(f"{page_obj_id} 0 R")
    objects.insert(1, f"<< /Type /Pages /Kids [{' '.join(page_refs)}] /Count {len(page_refs)} >>")

    output = b"%PDF-1.4\n"
    offsets = [0]
    for obj_id, obj in enumerate(objects, 1):
        offsets.append(len(output))
        output += f"{obj_id} 0 obj\n{obj}\nendobj\n".encode("utf-8")
    xref_offset = len(output)
    output += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("utf-8")
    for offset in offsets[1:]:
        output += f"{offset:010d} 00000 n \n".encode("utf-8")
    output += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF".encode("utf-8")
    return output

def build_progress_pdf(data):
    lines = report_lines(data)
    try:
        from io import BytesIO
        from reportlab.lib.pagesizes import letter
        from reportlab.pdfgen import canvas
        buffer = BytesIO()
        c = canvas.Canvas(buffer, pagesize=letter)
        width, height = letter
        y = height - 50
        for line in lines:
            if y < 50:
                c.showPage()
                y = height - 50
            c.setFont("Helvetica-Bold" if line == "GoalMate Progress Report" or line.endswith(":") else "Helvetica", 14 if line == "GoalMate Progress Report" else 10)
            c.drawString(50, y, line[:115])
            y -= 16
        c.save()
        return buffer.getvalue()
    except Exception:
        return fallback_pdf(lines)

@app.get("/api/me/progress-report")
def download_progress_report(user=Depends(current_user), db: Session = Depends(get_db)):
    data = build_progress_report_data(user, db)
    pdf = build_progress_pdf(data)
    filename = f"GoalMate_Progress_Report_{user.id}_{datetime.now().date().isoformat()}.pdf"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

# ── Learning Hub: enriched resources with video & documentation ──
@app.get("/api/me/learning-hub")
def get_learning_hub(skill: str = None, resource_type: str = None, user=Depends(current_user), db: Session = Depends(get_db)):
    """Return role- and roadmap-ranked resources plus this student's saved progress."""
    profile = build_learning_profile(user, db)
    progress_logs = db.query(models.LearningLog).filter(
        models.LearningLog.user_id == user.id,
        models.LearningLog.resource_id.isnot(None),
        models.LearningLog.status != "session"
    ).all()
    progress_by_resource = {log.resource_id: serialize_learning_log(log) for log in progress_logs}
    all_logs = db.query(models.LearningLog).filter_by(user_id=user.id).all()
    resource_sessions = db.query(models.LearningLog).filter(
        models.LearningLog.user_id == user.id,
        models.LearningLog.resource_id.isnot(None),
        models.LearningLog.status == "session"
    ).order_by(models.LearningLog.completed_at.desc()).all()
    session_totals = {}
    for session in resource_sessions:
        session_totals[session.resource_id] = session_totals.get(session.resource_id, 0) + (session.duration_minutes or 0)
    for resource_id, progress in progress_by_resource.items():
        progress["duration_minutes"] = session_totals.get(resource_id, 0)
    all_resources = learning_resource_catalog()

    # Give active learning and the next unfinished roadmap skills the most weight,
    # followed by foundational/high-priority role gaps and the student's other skills.
    active_skill_names = []
    for log in sorted(progress_logs, key=lambda item: item.created_at or datetime.min, reverse=True):
        if log.status == "in_progress" and log.skill_name not in active_skill_names:
            active_skill_names.append(log.skill_name)
    roadmap_items = db.query(models.RoadmapItem).filter(
        models.RoadmapItem.user_id == user.id,
        models.RoadmapItem.item_type == "skill",
        models.RoadmapItem.status != "completed"
    ).order_by(models.RoadmapItem.position.asc(), models.RoadmapItem.priority.desc()).limit(30).all()
    roadmap_names = [item.title for item in roadmap_items]
    missing = profile.get("gap", {}).get("missing_skills", [])
    missing.sort(key=lambda row: (0 if str(row.get("stage", "")).lower() == "foundation" else 1, row.get("path_order", 999999), -float(row.get("importance") or 0)))
    missing_names = [item["skill_name"] for item in missing]
    user_skills = [item["skill_name"] for item in profile.get("skills", [])]
    priority_names = list(dict.fromkeys(active_skill_names + roadmap_names + missing_names + user_skills))
    # The master dataset has its own skill ID/name namespace. Include canonical dataset
    # names for career skills so alias/partial matches remain visible in the Learning Hub.
    dataset_name_by_career_name = {}
    for skill_row in profile.get("gap", {}).get("required_skills", []) + profile.get("skills", []):
        dataset_row = goalmate_engine.recommender.dataset_skill(skill_row)
        if dataset_row:
            dataset_name = str(dataset_row.get("skill_name") or "")
            dataset_name_by_career_name[str(skill_row.get("skill_name") or "").lower()] = dataset_name
            if dataset_name and dataset_name.lower() not in {name.lower() for name in priority_names}:
                priority_names.append(dataset_name)
    priority_by_name = {name.lower(): index for index, name in enumerate(priority_names)}
    reason_by_name = {}
    for name in active_skill_names:
        reason_by_name[name.lower()] = "Continue your in-progress learning"
    for item in roadmap_items:
        reason_by_name.setdefault(item.title.lower(), "Next skill on your roadmap")
    for item in missing:
        reason_by_name.setdefault(item["skill_name"].lower(), "Required for your target role" + (f" · {item['stage']} foundation" if str(item.get("stage", "")).lower() == "foundation" else ""))
        dataset_name = dataset_name_by_career_name.get(str(item.get("skill_name") or "").lower())
        if dataset_name:
            reason_by_name.setdefault(dataset_name.lower(), reason_by_name[item["skill_name"].lower()])

    selected = []
    seen = set()
    requested = (skill or "").strip().lower()
    allowed_ids = {str(item["skill_id"]).lower() for item in profile.get("gap", {}).get("required_skills", [])}
    allowed_ids.update(str(item.get("skill_id", "")).lower() for item in profile.get("skills", []))
    for skill_row in profile.get("gap", {}).get("required_skills", []) + profile.get("skills", []):
        dataset_row = goalmate_engine.recommender.dataset_skill(skill_row)
        if dataset_row:
            allowed_ids.add(str(dataset_row.get("skill_id") or "").lower())
    allowed_ids.update(str(item.skill_id or "").lower() for item in roadmap_items)
    for resource in all_resources:
        skill_id = str(resource.get("skill_id") or "").lower()
        skill_name = str(resource.get("skill_name") or "")
        if requested and requested not in skill_id and requested not in skill_name.lower():
            continue
        if not requested and skill_id not in allowed_ids and skill_name.lower() not in {name.lower() for name in priority_names}:
            continue
        if resource_type and resource_type.lower() not in resource["content_type"].lower():
            continue
        if resource["resource_id"] in seen:
            continue
        seen.add(resource["resource_id"])
        resource["status"] = progress_by_resource.get(resource["resource_id"], {}).get("status", "not_started")
        resource["learning_log"] = progress_by_resource.get(resource["resource_id"])
        resource["recommendation_reason"] = reason_by_name.get(skill_name.lower(), "Related to your selected career and skills")
        resource["recommendation_priority"] = priority_by_name.get(skill_name.lower(), len(priority_by_name) + 1)
        selected.append(resource)
    selected.sort(key=lambda item: (item["recommendation_priority"], item["title"].lower()))
    selected = selected[:80]
    completed_ids = {resource["resource_id"] for resource in selected if resource["status"] == "completed"}
    in_progress_ids = {resource["resource_id"] for resource in selected if resource["status"] == "in_progress"}
    return {
        "resources": selected,
        "videos": [item for item in selected if item["content_type"] == "video"],
        "documentation": [item for item in selected if item["content_type"] == "documentation"],
        "courses": [item for item in selected if item["content_type"] not in ("video", "documentation")],
        "skills": user_skills,
        "gap_skills": missing_names,
        "summary": {
            "total_resources": len(selected), "in_progress": len(in_progress_ids),
            "completed": len(completed_ids), "learning_minutes": sum(log.duration_minutes or 0 for log in all_logs),
        },
        "progress": progress_by_resource,
        "recent_learning": [serialize_learning_log(log) for log in resource_sessions[:8]],
    }


def learning_resource_catalog():
    """Create stable documentation and video entries from the runtime skills master CSV."""
    catalog, seen = [], set()
    for row in goalmate_engine.recommender.skills_master.to_dict("records"):
        for kind, url, title in (
            ("documentation", row.get("documentation_url"), f"{row.get('skill_name', '')} documentation"),
            ("video", row.get("video_url"), row.get("video_title")),
        ):
            url = str(url or "").strip()
            key = url.casefold().rstrip("/")
            if not url or key in seen:
                continue
            seen.add(key)
            catalog.append({
                "resource_id": f"{row.get('skill_id')}:{kind}", "skill_id": str(row.get("skill_id")),
                "skill_name": row.get("skill_name", ""), "category": row.get("category", ""),
                "title": title or ("Learning video" if kind == "video" else "Documentation"),
                "content_type": kind, "url": url, "documentation_url": row.get("documentation_url", ""),
                "video_url": row.get("video_url", ""), "video_title": row.get("video_title", ""),
                "video_creator": row.get("video_creator", ""), "video_match_scope": row.get("video_match_scope", ""),
                "difficulty": "Not specified", "estimated_hours": None,
                "platform": row.get("video_creator", "") if kind == "video" else "Official documentation",
                "thumbnail": _get_thumbnail(url, kind),
            })
    return catalog


def _classify_resource_type(type_str, url, title):
    """Classify a resource into video, documentation, course, etc."""
    type_lower = type_str.lower()
    url_lower = url.lower()
    title_lower = title.lower()

    if any(kw in url_lower for kw in ["youtube.com", "youtu.be", "vimeo.com"]):
        return "video"
    if any(kw in type_lower for kw in ["video", "tutorial video", "lecture"]):
        return "video"
    if any(kw in type_lower for kw in ["official doc", "documentation", "reference"]):
        return "documentation"
    if any(kw in url_lower for kw in ["docs.", "/docs/", "/documentation/", "/reference/"]):
        return "documentation"
    if any(kw in type_lower for kw in ["interactive", "course", "bootcamp", "mooc"]):
        return "course"
    if any(kw in type_lower for kw in ["blog", "article", "tutorial", "guide"]):
        return "article"
    if any(kw in url_lower for kw in ["kaggle.com/learn", "coursera.org", "udemy.com", "edx.org"]):
        return "course"
    return "resource"


def _get_thumbnail(url, content_type):
    """Generate a thumbnail URL for video resources."""
    if not url:
        return ""
    url_lower = url.lower()
    # Extract YouTube video ID for thumbnail
    if "youtube.com/watch" in url_lower:
        try:
            vid = url.split("v=")[1].split("&")[0]
            return f"https://img.youtube.com/vi/{vid}/mqdefault.jpg"
        except Exception:
            pass
    elif "youtu.be/" in url_lower:
        try:
            vid = url.split("youtu.be/")[1].split("?")[0]
            return f"https://img.youtube.com/vi/{vid}/mqdefault.jpg"
        except Exception:
            pass
    return ""


# ── User Projects: set project start day & skill focus ──

@app.get("/api/me/user-projects")
def get_user_projects(user=Depends(current_user), db: Session = Depends(get_db)):
    projects = db.query(models.UserProject).filter_by(user_id=user.id).order_by(models.UserProject.created_at.desc()).all()
    for proj in projects:
        ensure_user_project_roadmap(db, user, proj)
    db.commit()
    return {"projects": [serialize_user_project(p, db) for p in projects]}

@app.post("/api/me/user-projects")
def create_user_project(req: UserProjectInput, user=Depends(current_user), db: Session = Depends(get_db)):
    if req.source_project_id and tracked_project_for_dataset(db, user.id, req.source_project_id):
        raise HTTPException(409, "This recommended project is already saved")
    proj = models.UserProject(
        user_id=user.id, title=req.title.strip(), description=req.description,
        target_skill=req.target_skill, source_project_id=req.source_project_id,
        start_date=req.start_date, end_date=req.end_date
    )
    db.add(proj); db.flush()
    ensure_user_project_roadmap(db, user, proj)
    notify(db, user.id, "Project plan created", f"{proj.title} is ready to plan.", "project", proj.id)
    db.commit()
    return serialize_user_project(proj, db)

@app.get("/api/me/user-projects/{project_id}")
def get_user_project(project_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    proj = db.query(models.UserProject).filter_by(id=project_id, user_id=user.id).first()
    if not proj: raise HTTPException(404, "Project not found")
    ensure_user_project_roadmap(db, user, proj)
    db.commit()
    return serialize_user_project(proj, db)

@app.get("/api/me/user-projects/{project_id}/roadmap")
def get_user_project_roadmap(project_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    proj = db.query(models.UserProject).filter_by(id=project_id, user_id=user.id).first()
    if not proj:
        raise HTTPException(404, "Project not found")
    ensure_user_project_roadmap(db, user, proj)
    db.commit()
    return serialize_user_project(proj, db)

@app.patch("/api/me/project-milestones/{milestone_id}")
def patch_project_milestone(milestone_id: int, req: ProjectMilestonePatch, user=Depends(current_user), db: Session = Depends(get_db)):
    milestone = db.query(models.ProjectMilestone).filter_by(id=milestone_id, user_id=user.id).first()
    if not milestone:
        raise HTTPException(404, "Milestone not found")
    project = db.query(models.UserProject).filter_by(id=milestone.project_id, user_id=user.id).first()
    if not project:
        raise HTTPException(404, "Project not found")
    was_completed = project.status == "completed"
    if req.status is not None:
        status = req.status.strip().lower().replace(" ", "_")
        if status in {"done", "complete", "completed"}:
            milestone.status = "completed"
            milestone.completed_at = datetime.utcnow()
        elif status in {"not_done", "incomplete"}:
            milestone.status = "not_started"
            milestone.completed_at = None
        elif status == "in_progress":
            milestone.status = "in_progress"
            milestone.completed_at = None
        elif status in {"not_started", "pending"}:
            milestone.status = "not_started"
            milestone.completed_at = None
        else:
            raise HTTPException(422, "Invalid milestone status")
    if req.notes is not None:
        milestone.notes = req.notes.strip()
        if req.status is None and milestone.status == "not_started" and milestone.notes:
            milestone.status = "in_progress"
    progress, completed, total = refresh_project_milestone_progress(db, project)
    if project.status == "completed" and not was_completed:
        notify(db, user.id, "Project completed", f"Congratulations! You completed {project.title}.", "project", project.id)
    db.commit()
    db.refresh(milestone)
    return {
        **serialize_milestone(milestone, db.query(models.ProjectTask).filter_by(project_id=project.id, user_id=user.id).all()),
        "project_progress": progress,
        "project_status": project.status,
        "completed_milestones": completed,
        "total_milestones": total,
        "project": serialize_user_project(project, db),
    }

@app.patch("/api/me/user-projects/{project_id}")
def patch_user_project(project_id: int, req: UserProjectPatch, user=Depends(current_user), db: Session = Depends(get_db)):
    proj = db.query(models.UserProject).filter_by(id=project_id, user_id=user.id).first()
    if not proj: raise HTTPException(404, "Project not found")
    if req.status is not None:
        raw_status = req.status.lower()
        if raw_status in {"completed", "done"}:
            milestones = db.query(models.ProjectMilestone).filter_by(project_id=proj.id, user_id=user.id).all()
            if not milestones:
                raise HTTPException(409, "This project needs a roadmap before it can be completed")
            if not all(m.status == "completed" for m in milestones):
                raise HTTPException(409, "Complete every required milestone before completing this project")
            if proj.status != "submitted" or not proj.github_url:
                raise HTTPException(409, "Submit a GitHub repository after completing all milestones before marking the project complete")
            proj.status = "completed"
            proj.progress = 100
            proj.completed_at = datetime.utcnow()
        elif raw_status in {"not_started", "saved", "selected"}:
            if int(proj.progress or 0) > 0:
                raise HTTPException(409, "This project already has progress. Pause or archive it to switch recommendations without losing progress.")
            proj.status = "selected"
            proj.completed_at = None
        elif raw_status in {"in_progress", "active"}:
            proj.status = "in_progress"
            proj.completed_at = None
        elif raw_status == "paused":
            proj.status = "paused"
        elif raw_status == "archived":
            proj.status = "archived"
        elif raw_status == "resume":
            proj.status = "in_progress" if int(proj.progress or 0) > 0 else "selected"
            proj.completed_at = None
        else:
            raise HTTPException(422, "Invalid status")
    milestones = db.query(models.ProjectMilestone).filter_by(project_id=proj.id, user_id=user.id).count()
    if milestones:
        refresh_project_milestone_progress(db, proj)
    else:
        proj.progress = project_progress(db, proj.id, user.id)
        if proj.status == "completed" and proj.progress < 100:
            proj.status = "in_progress" if proj.progress else "not_started"
            proj.completed_at = None
    notify(db, user.id, "Project updated", f"{proj.title} is now {proj.progress}% complete.", "project", proj.id)
    db.commit()
    return serialize_user_project(proj, db)

@app.delete("/api/me/user-projects/{project_id}")
def delete_user_project(project_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    proj = db.query(models.UserProject).filter_by(id=project_id, user_id=user.id).first()
    if not proj: raise HTTPException(404, "Project not found")
    proj.status = "archived"
    db.commit()
    return {"ok": True, "archived": True, "message": "Project archived; milestone progress and submissions were preserved."}


# ── Project Tasks: user-specific project task management ──

@app.get("/api/me/project-tasks")
def get_project_tasks(project_id: int | None = None, status: str | None = None, user=Depends(current_user), db: Session = Depends(get_db)):
    query = db.query(models.ProjectTask).filter_by(user_id=user.id)
    if project_id is not None:
        project = db.query(models.UserProject).filter_by(id=project_id, user_id=user.id).first()
        if not project: raise HTTPException(404, "Project not found")
        query = query.filter(models.ProjectTask.project_id == project_id)
    if status:
        query = query.filter(models.ProjectTask.status == normalize_task_status(status))
    tasks = query.order_by(models.ProjectTask.created_at.desc()).all()
    return {"tasks": [serialize_task(task) for task in tasks]}

@app.post("/api/me/project-tasks")
def create_project_task(req: ProjectTaskInput, user=Depends(current_user), db: Session = Depends(get_db)):
    project = db.query(models.UserProject).filter_by(id=req.project_id, user_id=user.id).first()
    if not project: raise HTTPException(404, "Project not found")
    if req.milestone_id is not None and not db.query(models.ProjectMilestone).filter_by(id=req.milestone_id, project_id=project.id, user_id=user.id).first():
        raise HTTPException(404, "Milestone not found")
    normalized_title = req.title.strip()
    if not normalized_title:
        raise HTTPException(422, "Task title is required")
    duplicate_query = db.query(models.ProjectTask).filter(
        models.ProjectTask.project_id == project.id,
        models.ProjectTask.user_id == user.id,
        models.ProjectTask.title.ilike(normalized_title),
    )
    duplicate_query = duplicate_query.filter(models.ProjectTask.milestone_id == req.milestone_id)
    if duplicate_query.first():
        raise HTTPException(409, "This task already exists in the project")
    task = models.ProjectTask(
        project_id=project.id,
        user_id=user.id,
        milestone_id=req.milestone_id,
        title=normalized_title,
        description=req.description,
        status=normalize_task_status(req.status),
        priority=normalize_priority(req.priority),
        due_date=req.due_date,
        estimated_minutes=max(5, req.estimated_minutes),
    )
    db.add(task); db.flush()
    sync_task_skills(db, task, req.skills)
    if db.query(models.ProjectMilestone).filter_by(project_id=project.id, user_id=user.id).count():
        refresh_project_milestone_progress(db, project)
    else:
        project.progress = project_progress(db, project.id, user.id)
    notify(db, user.id, "Project task added", f"{task.title} was added to {project.title}.", "project_task", task.id)
    db.commit(); db.refresh(task)
    return serialize_task(task)

@app.post("/api/me/project-tasks/{task_id}/toggle")
def toggle_project_task(task_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    task = db.query(models.ProjectTask).filter_by(id=task_id, user_id=user.id).first()
    if not task:
        raise HTTPException(404, "Project task not found")
    new_status = "todo" if task.status == "completed" else "completed"
    return patch_project_task(task_id, ProjectTaskPatch(status=new_status), user=user, db=db)

@app.patch("/api/me/project-tasks/{task_id}")
def patch_project_task(task_id: int, req: ProjectTaskPatch, user=Depends(current_user), db: Session = Depends(get_db)):
    task = db.query(models.ProjectTask).filter_by(id=task_id, user_id=user.id).first()
    if not task: raise HTTPException(404, "Project task not found")
    if req.title is not None and req.title.strip(): task.title = req.title.strip()
    if req.description is not None: task.description = req.description
    if req.milestone_id is not None:
        milestone = db.query(models.ProjectMilestone).filter_by(
            id=req.milestone_id, project_id=task.project_id, user_id=user.id
        ).first()
        if not milestone:
            raise HTTPException(404, "Milestone not found")
        task.milestone_id = req.milestone_id
    
    # Handle completion status
    should_complete = None
    if req.is_completed is not None:
        should_complete = req.is_completed
    elif req.status is not None:
        st = req.status.strip().lower()
        if st in {"completed", "done", "complete"}:
            should_complete = True
        elif st in {"todo", "incomplete", "pending", "in_progress", "not_started"}:
            should_complete = False

    if should_complete is not None:
        if should_complete:
            task.status = "completed"
            task.completed_at = datetime.utcnow()
            update_skill_evidence_from_task(db, task)
        else:
            task.status = "todo"
            task.completed_at = None
    elif req.status is not None:
        task.status = normalize_task_status(req.status)
        task.completed_at = datetime.utcnow() if task.status == "completed" else None
        if task.status == "completed":
            update_skill_evidence_from_task(db, task)

    if req.priority is not None: task.priority = normalize_priority(req.priority)
    if req.due_date is not None: task.due_date = req.due_date
    if req.estimated_minutes is not None: task.estimated_minutes = max(5, req.estimated_minutes)
    if req.skills is not None: sync_task_skills(db, task, req.skills)

    project = db.query(models.UserProject).filter_by(id=task.project_id, user_id=user.id).first()
    completed_count = 0
    total_count = 0
    progress = 0
    if project:
        tasks = db.query(models.ProjectTask).filter_by(project_id=project.id, user_id=user.id).all()
        total_count = len(tasks)
        completed_count = sum(1 for t in tasks if t.status == "completed")
        progress = round((completed_count / total_count) * 100) if total_count > 0 else 0

        if getattr(task, "milestone_id", None):
            milestone = db.query(models.ProjectMilestone).filter_by(id=task.milestone_id, user_id=user.id).first()
            if milestone:
                m_tasks = db.query(models.ProjectTask).filter_by(milestone_id=milestone.id, user_id=user.id).all()
                m_completed = sum(t.status == "completed" for t in m_tasks)
                if m_tasks and m_completed == len(m_tasks):
                    milestone.status = "completed"
                    milestone.completed_at = datetime.utcnow()
                elif m_completed:
                    milestone.status = "in_progress"
                    milestone.completed_at = None
                else:
                    milestone.status = "not_started"
                    milestone.completed_at = None
        milestones = db.query(models.ProjectMilestone).filter_by(project_id=project.id, user_id=user.id).count()
        if milestones:
            progress, _, _ = refresh_project_milestone_progress(db, project)
        elif total_count > 0 and completed_count == total_count:
            project.status = "in_progress"
            project.completed_at = None
        elif completed_count > 0:
            project.status = "in_progress"
            project.completed_at = None
        else:
            project.status = "not_started"
            project.completed_at = None
            project.progress = 0

    notify(db, user.id, "Project task updated", f"{task.title} is now {task.status}.", "project_task", task.id)
    db.commit()
    db.refresh(task)
    return {
        **serialize_task(task),
        "is_completed": task.status == "completed",
        "project_id": task.project_id,
        "project_progress": progress,
        "project_status": project.status if project else "not_started",
        "completed_tasks": completed_count,
        "pending_tasks": total_count - completed_count,
        "total_tasks": total_count,
        "project": serialize_user_project(project, db) if project else None,
    }

@app.delete("/api/me/project-tasks/{task_id}")
def delete_project_task(task_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    task = db.query(models.ProjectTask).filter_by(id=task_id, user_id=user.id).first()
    if not task: raise HTTPException(404, "Project task not found")
    project_id = task.project_id
    db.query(models.DailyPlanItem).filter_by(task_id=task.id).delete()
    db.delete(task); db.flush()
    project = db.query(models.UserProject).filter_by(id=project_id, user_id=user.id).first()
    if project:
        if db.query(models.ProjectMilestone).filter_by(project_id=project.id, user_id=user.id).count():
            refresh_project_milestone_progress(db, project)
        else:
            project.progress = project_progress(db, project.id, user.id)
    db.commit()
    return {"ok": True}

@app.post("/api/me/project-tasks/{task_id}/today")
def add_project_task_to_today(task_id: int, req: DailyPlanTaskInput, user=Depends(current_user), db: Session = Depends(get_db)):
    task = db.query(models.ProjectTask).filter_by(id=task_id, user_id=user.id).first()
    if not task: raise HTTPException(404, "Project task not found")
    plan_date = req.plan_date or datetime.now().date().isoformat()
    return add_daily_plan_item(DailyPlanInput(
        title=task.title,
        total_minutes=task.estimated_minutes,
        task_id=task.id,
        skill_name=task.skills[0].skill_name if task.skills else "",
        plan_date=plan_date,
    ), user, db)


# ── Skill Day Plans: which skill to learn each day ──

@app.get("/api/me/user-projects/{project_id}/days")
def get_project_days(project_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    proj = db.query(models.UserProject).filter_by(id=project_id, user_id=user.id).first()
    if not proj: raise HTTPException(404, "Project not found")
    days = db.query(models.SkillDayPlan).filter_by(project_id=project_id, user_id=user.id).order_by(models.SkillDayPlan.day_number).all()
    return {"days": [serialize_day_plan(d) for d in days]}

@app.post("/api/me/user-projects/{project_id}/days")
def add_project_day(project_id: int, req: SkillDayPlanInput, user=Depends(current_user), db: Session = Depends(get_db)):
    proj = db.query(models.UserProject).filter_by(id=project_id, user_id=user.id).first()
    if not proj: raise HTTPException(404, "Project not found")
    existing = db.query(models.SkillDayPlan).filter_by(project_id=project_id, day_number=req.day_number).first()
    if existing: raise HTTPException(409, f"Day {req.day_number} already has a plan")
    day = models.SkillDayPlan(
        project_id=project_id, user_id=user.id, day_number=req.day_number,
        plan_date=req.plan_date, skill_name=req.skill_name, topic=req.topic,
        description=req.description, duration_minutes=max(5, req.duration_minutes)
    )
    db.add(day); db.flush()
    notify(db, user.id, "Day plan added", f"Day {req.day_number}: Learn {req.skill_name}", "day_plan", day.id)
    db.commit()
    return serialize_day_plan(day)

@app.patch("/api/me/day-plans/{day_id}")
def patch_day_plan(day_id: int, req: SkillDayPlanPatch, user=Depends(current_user), db: Session = Depends(get_db)):
    day = db.query(models.SkillDayPlan).filter_by(id=day_id, user_id=user.id).first()
    if not day: raise HTTPException(404, "Day plan not found")
    if req.status not in {"pending", "in_progress", "completed", "skipped"}: raise HTTPException(422, "Invalid status")
    day.status = req.status
    if req.status == "completed":
        day.completed_at = datetime.utcnow()
        # Auto-update project progress
        proj = db.query(models.UserProject).filter_by(id=day.project_id).first()
        if proj:
            total_days = db.query(models.SkillDayPlan).filter_by(project_id=proj.id).count()
            completed_days = db.query(models.SkillDayPlan).filter_by(project_id=proj.id, status="completed").count()
            proj.progress = round(completed_days / total_days * 100) if total_days else 0
    notify(db, user.id, "Day plan updated", f"Day {day.day_number} ({day.skill_name}) marked as {req.status}.", "day_plan", day.id)
    db.commit()
    return serialize_day_plan(day)

@app.get("/api/me/today-skill")
def get_today_skill(user=Depends(current_user), db: Session = Depends(get_db)):
    """Get the skill planned for today across all active projects."""
    today = datetime.now().date().isoformat()
    daily_plan = db.query(models.DailyPlan).filter_by(user_id=user.id, plan_date=today).first()
    if daily_plan:
        item = next((i for i in daily_plan.items if i.status != "completed"), None)
        if item:
            task = db.query(models.ProjectTask).filter_by(id=item.task_id, user_id=user.id).first() if item.task_id else None
            proj = db.query(models.UserProject).filter_by(id=task.project_id, user_id=user.id).first() if task else None
            return {
                "day": {
                    "id": item.id,
                    "plan_item_id": item.id,
                    "task_id": item.task_id,
                    "day_number": 1,
                    "plan_date": today,
                    "skill_name": item.skill_name or (task.skills[0].skill_name if task and task.skills else ""),
                    "topic": item.title,
                    "description": item.title,
                    "duration_minutes": item.duration,
                    "status": item.status,
                },
                "project": serialize_user_project(proj, db) if proj else None,
                "has_plan": True,
                "source": "daily_plan",
            }
    # Find day plan matching today's date
    day = db.query(models.SkillDayPlan).filter_by(user_id=user.id, plan_date=today).first()
    if day:
        proj = db.query(models.UserProject).filter_by(id=day.project_id).first()
        return {
            "day": serialize_day_plan(day),
            "project": serialize_user_project(proj, db) if proj else None,
            "has_plan": True
        }
    # If no exact date match, find next pending day in active projects
    active_projects = db.query(models.UserProject).filter_by(user_id=user.id, status="active").all()
    for proj in active_projects:
        next_day = db.query(models.SkillDayPlan).filter_by(
            project_id=proj.id, status="pending"
        ).order_by(models.SkillDayPlan.day_number).first()
        if next_day:
            return {
                "day": serialize_day_plan(next_day),
                "project": serialize_user_project(proj, db),
                "has_plan": True
            }
    return {"day": None, "project": None, "has_plan": False}


# ── Learning Logs: completion tracking with stats ──

@app.get("/api/me/learning-logs")
def get_learning_logs(user=Depends(current_user), db: Session = Depends(get_db)):
    logs = db.query(models.LearningLog).filter_by(user_id=user.id).order_by(models.LearningLog.completed_at.desc()).limit(50).all()
    return {"logs": [serialize_learning_log(l) for l in logs]}

@app.patch("/api/me/learning-hub/resources/{resource_id}")
def update_learning_resource_progress(resource_id: str, req: LearningResourceProgressInput, user=Depends(current_user), db: Session = Depends(get_db)):
    if req.resource_id != resource_id:
        raise HTTPException(422, "Resource identifier mismatch")
    status = req.status.strip().lower()
    if status not in {"not_started", "in_progress", "completed"}:
        raise HTTPException(422, "Status must be Not Started, In Progress, or Completed")
    if req.duration_minutes < 0 or req.duration_minutes > 1440:
        raise HTTPException(422, "Learning time must be between 0 and 1440 minutes")
    if status == "completed" and req.duration_minutes < 1:
        raise HTTPException(422, "Record at least one minute before completing a resource")
    if len(req.notes or "") > 4000:
        raise HTTPException(422, "Notes must be 4000 characters or fewer")

    resource = next((item for item in learning_resource_catalog() if item["resource_id"] == resource_id), None)
    if not resource:
        raise HTTPException(404, "Learning resource not found")
    existing = db.query(models.LearningLog).filter_by(user_id=user.id, resource_id=resource_id).first()
    was_completed = bool(existing and existing.status == "completed")
    if not existing:
        existing = models.LearningLog(
            user_id=user.id, resource_id=resource_id, skill_name=resource["skill_name"],
            activity_type=resource["content_type"], title=resource["title"],
            resource_url=resource["url"], duration_minutes=0, status="not_started",
        )
        db.add(existing)
        db.flush()
    # Repeating a completion request is idempotent; move it back to In Progress
    # before a later session can add additional learning time.
    added_minutes = 0 if was_completed and status == "completed" else req.duration_minutes
    if added_minutes:
        db.add(models.LearningLog(
            user_id=user.id, resource_id=resource_id, skill_name=resource["skill_name"],
            activity_type=resource["content_type"], title=resource["title"],
            duration_minutes=added_minutes, notes=(req.notes or "").strip(),
            resource_url=resource["url"], status="session",
        ))
    existing.status = status
    if req.notes is not None:
        existing.notes = req.notes.strip()
    existing.completed_at = datetime.utcnow() if status == "completed" else None
    user.learning_hours = (user.learning_hours or 0) + (added_minutes / 60)
    notify(db, user.id, "Learning progress saved", f"{resource['title']} is now {status.replace('_', ' ')}.", "learning_log", existing.id)
    db.commit()
    db.refresh(existing)
    return serialize_learning_log(existing)

@app.post("/api/me/learning-logs")
def add_learning_log(req: LearningLogInput, user=Depends(current_user), db: Session = Depends(get_db)):
    log = models.LearningLog(
        user_id=user.id, skill_name=req.skill_name, activity_type=req.activity_type,
        title=req.title, duration_minutes=req.duration_minutes, notes=req.notes,
        resource_url=req.resource_url, project_id=req.project_id, day_plan_id=req.day_plan_id
    )
    db.add(log); db.flush()

    # Update user learning hours
    user.learning_hours = (user.learning_hours or 0) + (req.duration_minutes / 60)

    # A completed lesson is learning evidence, not proof that its related skill
    # or roadmap requirement is already acquired. Students update those separately.

    # Auto-complete day plan if linked
    if req.day_plan_id:
        day = db.query(models.SkillDayPlan).filter_by(id=req.day_plan_id, user_id=user.id).first()
        if day and day.status != "completed":
            day.status = "completed"
            day.completed_at = datetime.utcnow()

    notify(db, user.id, "Learning logged", f"Completed {req.title or req.skill_name} ({req.duration_minutes}min)", "learning_log", log.id)
    db.commit()
    return serialize_learning_log(log)

@app.get("/api/me/learning-stats")
def get_learning_stats(user=Depends(current_user), db: Session = Depends(get_db)):
    """Get completion stats and achievements."""
    logs = db.query(models.LearningLog).filter_by(user_id=user.id).all()
    logs = [log for log in logs if not (log.resource_id and log.status != "session")]
    projects = db.query(models.UserProject).filter_by(user_id=user.id).all()

    total_minutes = sum(l.duration_minutes for l in logs)
    total_sessions = len(logs)
    skills_practiced = len(set(l.skill_name for l in logs))
    videos_watched = len([l for l in logs if l.activity_type == "video"])
    docs_read = len([l for l in logs if l.activity_type == "documentation"])
    projects_started = len([p for p in projects if p.status != "archived"])
    projects_completed = len([p for p in projects if p.status == "completed"])

    # Skill breakdown
    skill_stats = {}
    for log in logs:
        if log.skill_name not in skill_stats:
            skill_stats[log.skill_name] = {"minutes": 0, "sessions": 0}
        skill_stats[log.skill_name]["minutes"] += log.duration_minutes
        skill_stats[log.skill_name]["sessions"] += 1

    # Activity type breakdown
    activity_stats = {}
    for log in logs:
        if log.activity_type not in activity_stats:
            activity_stats[log.activity_type] = {"minutes": 0, "sessions": 0}
        activity_stats[log.activity_type]["minutes"] += log.duration_minutes
        activity_stats[log.activity_type]["sessions"] += 1

    # Last 7 days daily minutes
    daily_minutes = {}
    for i in range(7):
        day = (datetime.utcnow() - timedelta(days=i)).date().isoformat()
        daily_minutes[day] = 0
    for log in logs:
        day = log.completed_at.date().isoformat() if log.completed_at else ""
        if day in daily_minutes:
            daily_minutes[day] += log.duration_minutes

    # Achievements
    achievements = []
    if total_sessions >= 1: achievements.append({"title": "First Step", "icon": "🌱", "description": "Completed your first learning session"})
    if total_sessions >= 10: achievements.append({"title": "Getting Started", "icon": "🚀", "description": "10 learning sessions completed"})
    if total_sessions >= 50: achievements.append({"title": "Dedicated Learner", "icon": "🔥", "description": "50 learning sessions completed"})
    if total_minutes >= 60: achievements.append({"title": "Hour Power", "icon": "⏱️", "description": "1 hour of total learning time"})
    if total_minutes >= 600: achievements.append({"title": "10 Hour Club", "icon": "💪", "description": "10 hours of learning completed"})
    if skills_practiced >= 3: achievements.append({"title": "Multi-Skilled", "icon": "◇", "description": "Practiced 3+ different skills"})
    if skills_practiced >= 10: achievements.append({"title": "Polymath", "icon": "✦", "description": "Practiced 10+ different skills"})
    if videos_watched >= 5: achievements.append({"title": "Video Learner", "icon": "▶", "description": "Watched 5+ video tutorials"})
    if docs_read >= 5: achievements.append({"title": "Bookworm", "icon": "📖", "description": "Read 5+ documentation resources"})
    if projects_completed >= 1: achievements.append({"title": "Project Builder", "icon": "◈", "description": "Completed your first project"})

    return {
        "total_minutes": total_minutes,
        "total_hours": round(total_minutes / 60, 1),
        "total_sessions": total_sessions,
        "skills_practiced": skills_practiced,
        "videos_watched": videos_watched,
        "docs_read": docs_read,
        "projects_started": projects_started,
        "projects_completed": projects_completed,
        "skill_stats": skill_stats,
        "activity_stats": activity_stats,
        "daily_minutes": daily_minutes,
        "achievements": achievements,
    }

# Vercel runs the Python function with the project root as its working directory.
# In local development the module lives under GoalMate/, so retain that layout as
# a fallback when the project root does not contain the frontend.
def resolve_frontend_dir(cwd=None, module_file=None, vercel=None):
    cwd = Path.cwd() if cwd is None else Path(cwd)
    module_file = Path(__file__).resolve() if module_file is None else Path(module_file)
    candidates = (cwd / "site", module_file.resolve().parent.parent / "site")
    for candidate in candidates:
        if candidate.is_dir():
            return candidate

    is_vercel = bool(os.getenv("VERCEL")) if vercel is None else vercel
    if is_vercel:
        checked = ", ".join(str(path) for path in candidates)
        raise RuntimeError(
            "Required frontend directory is missing from the Vercel deployment; "
            f"checked: {checked}"
        )
    return candidates[0]


frontend_dir = resolve_frontend_dir()
if frontend_dir.is_dir():
    app.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8080)
