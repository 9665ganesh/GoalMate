from datetime import datetime

from sqlalchemy import Column, Integer, String, Float, Boolean, ForeignKey, DateTime, Text, UniqueConstraint
from sqlalchemy.orm import relationship
from database import Base

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, index=True)
    email = Column(String, unique=True, index=True)
    password_hash = Column(String)
    year = Column(String)
    branch = Column(String)
    target_career = Column(String)
    streak = Column(Integer, default=0)
    learning_hours = Column(Float, default=0.0)

    skills = relationship("UserSkill", back_populates="user")

class UserSkill(Base):
    __tablename__ = "user_skills"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    skill_name = Column(String, index=True)
    proficiency = Column(Integer, default=0) # 0 to 100

    user = relationship("User", back_populates="skills")


class SessionToken(Base):
    __tablename__ = "session_tokens"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    token = Column(String, unique=True, index=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=False)

    user = relationship("User")


class RoadmapItem(Base):
    __tablename__ = "roadmap_items"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    roadmap_id = Column(Integer, ForeignKey("student_roadmaps.id"), index=True)
    recommendation_id = Column(Integer, ForeignKey("student_recommendations.id"), index=True)
    semester = Column(Integer, default=1, index=True)
    title = Column(String, nullable=False)
    item_type = Column(String, nullable=False, default="skill")
    category = Column(String, default="skill")
    description = Column(Text, default="")
    skill_id = Column(String)
    resource_id = Column(String)
    project_id = Column(String)
    priority = Column(Integer, default=3)
    status = Column(String, default="not_started")
    progress = Column(Integer, default=0)
    source = Column(String, default="generated")
    estimated_hours = Column(Float, default=4.0)
    completed_hours = Column(Float, default=0.0)
    start_date = Column(DateTime)
    target_date = Column(DateTime)
    completed_at = Column(DateTime)
    position = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class StudentRoadmap(Base):
    __tablename__ = "student_roadmaps"
    __table_args__ = (UniqueConstraint("user_id", "version", name="uq_user_roadmap_version"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    target_role_id = Column(String, default="")
    target_role_name = Column(String, default="")
    current_semester = Column(Integer, default=1)
    # Retained for compatibility with existing GoalMate SQLite schemas.
    active_plan_semester = Column(Integer, default=1, server_default="1")
    branch_id = Column(String, default="")
    version = Column(Integer, default=1)
    is_current = Column(Boolean, default=True)
    status = Column(String, default="active")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    items = relationship("RoadmapItem")


class StudentRecommendation(Base):
    __tablename__ = "student_recommendations"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    roadmap_id = Column(Integer, ForeignKey("student_roadmaps.id"), index=True)
    recommendation_type = Column(String, nullable=False)
    title = Column(String, nullable=False)
    description = Column(Text, default="")
    skill_id = Column(String, index=True)
    resource_id = Column(String, index=True)
    project_id = Column(String, index=True)
    target_role_id = Column(String, default="")
    target_role_name = Column(String, default="")
    required_level = Column(String, default="")
    current_level = Column(String, default="")
    gap = Column(String, default="")
    reason = Column(Text, default="")
    priority = Column(Integer, default=3)
    source = Column(String, default="engine")
    status = Column(String, default="pending")
    # This back-reference completes a cycle with RoadmapItem.recommendation_id.
    # Add it after both tables exist so SQLAlchemy can sort table creation cleanly.
    roadmap_item_id = Column(
        Integer,
        ForeignKey(
            "roadmap_items.id",
            use_alter=True,
            name="fk_student_recommendations_roadmap_item_id",
        ),
    )
    recommended_at = Column(DateTime, default=datetime.utcnow)
    accepted_at = Column(DateTime)
    completed_at = Column(DateTime)
    skipped_at = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class RoadmapActivity(Base):
    __tablename__ = "roadmap_activity"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    roadmap_id = Column(Integer, ForeignKey("student_roadmaps.id"), index=True)
    roadmap_item_id = Column(Integer, ForeignKey("roadmap_items.id"), index=True)
    recommendation_id = Column(Integer, ForeignKey("student_recommendations.id"), index=True)
    action = Column(String, nullable=False)
    old_status = Column(String, default="")
    new_status = Column(String, default="")
    details = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)


class StudentSemesterStatus(Base):
    __tablename__ = "student_semester_statuses"
    __table_args__ = (UniqueConstraint("user_id", "roadmap_id", "semester", name="uq_user_roadmap_semester"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    roadmap_id = Column(Integer, ForeignKey("student_roadmaps.id"), index=True, nullable=False)
    semester = Column(Integer, nullable=False)
    status = Column(String, default="upcoming")
    progress = Column(Integer)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class DailyPlan(Base):
    __tablename__ = "daily_plans"
    __table_args__ = (UniqueConstraint("user_id", "plan_date", name="uq_user_daily_plan"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    plan_date = Column(String, index=True, nullable=False)
    title = Column(String, default="Today's learning plan")
    total_minutes = Column(Integer, default=0)
    status = Column(String, default="active")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    items = relationship("DailyPlanItem", cascade="all, delete-orphan")


class DailyPlanItem(Base):
    __tablename__ = "daily_plan_items"

    id = Column(Integer, primary_key=True)
    daily_plan_id = Column(Integer, ForeignKey("daily_plans.id"), index=True, nullable=False)
    roadmap_item_id = Column(Integer, ForeignKey("roadmap_items.id"))
    task_id = Column(Integer, ForeignKey("project_tasks.id"), index=True)
    skill_name = Column(String, default="")
    title = Column(String, nullable=False)
    start_time = Column(String, default="")
    end_time = Column(String, default="")
    duration = Column(Integer, default=30)
    status = Column(String, default="not_started")
    completed_at = Column(DateTime)


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    notification_type = Column(String, default="update")
    title = Column(String, nullable=False)
    message = Column(Text, nullable=False)
    related_entity_type = Column(String, default="")
    related_entity_id = Column(String, default="")
    is_read = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class UserProject(Base):
    """Tracks a user's project with start day and daily skill focus."""
    __tablename__ = "user_projects"
    __table_args__ = (UniqueConstraint("user_id", "source_project_id", name="uq_user_source_project"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    title = Column(String, nullable=False)
    description = Column(Text, default="")
    target_skill = Column(String, default="")
    source_project_id = Column(String, index=True)
    difficulty = Column(String, default="Intermediate")
    technologies = Column(Text, default="[]")
    required_skills = Column(Text, default="[]")
    estimated_hours = Column(Float, default=20.0)
    start_date = Column(String, nullable=False)  # ISO date string
    end_date = Column(String, default="")
    status = Column(String, default="selected")  # selected, in_progress, paused, archived, submitted, completed
    progress = Column(Integer, default=0)
    github_url = Column(String, default="")
    demo_url = Column(String, default="")
    submission_description = Column(Text, default="")
    screenshot_urls = Column(Text, default="[]")
    submitted_at = Column(DateTime)
    completed_at = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    days = relationship("SkillDayPlan", back_populates="project", cascade="all, delete-orphan")
    milestones = relationship("ProjectMilestone", back_populates="project", cascade="all, delete-orphan", order_by="ProjectMilestone.order")


class ProjectMilestone(Base):
    """Milestone within a user's project roadmap."""
    __tablename__ = "project_milestones"
    __table_args__ = (UniqueConstraint("project_id", "order", name="uq_project_milestone_order"),)

    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("user_projects.id"), index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    title = Column(String, nullable=False)
    description = Column(Text, default="")
    objective = Column(Text, default="")
    instructions = Column(Text, default="[]")
    expected_output = Column(Text, default="")
    completion_criteria = Column(Text, default="[]")
    notes = Column(Text, default="")
    order = Column(Integer, default=1)
    status = Column(String, default="pending")  # pending, in_progress, completed
    created_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime)

    project = relationship("UserProject", back_populates="milestones")
    tasks = relationship("ProjectTask", back_populates="milestone", cascade="all, delete-orphan")


class SkillDayPlan(Base):
    """What skill/topic to learn on a specific day of a project."""
    __tablename__ = "skill_day_plans"
    __table_args__ = (UniqueConstraint("project_id", "day_number", name="uq_project_day"),)

    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("user_projects.id"), index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    day_number = Column(Integer, nullable=False)  # Day 1, Day 2, ...
    plan_date = Column(String, default="")  # ISO date string for the actual date
    skill_name = Column(String, nullable=False)
    topic = Column(String, default="")
    description = Column(Text, default="")
    duration_minutes = Column(Integer, default=60)
    status = Column(String, default="pending")  # pending, in_progress, completed, skipped
    completed_at = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)

    project = relationship("UserProject", back_populates="days")


class LearningLog(Base):
    """Tracks completed learning sessions and stats after task completion."""
    __tablename__ = "learning_logs"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    skill_name = Column(String, nullable=False)
    activity_type = Column(String, default="study")  # study, video, documentation, project, quiz
    title = Column(String, default="")
    duration_minutes = Column(Integer, default=0)
    notes = Column(Text, default="")
    resource_url = Column(String, default="")
    resource_id = Column(String, index=True)
    status = Column(String, default="completed")  # resource: not_started/in_progress/completed; session rows: session
    project_id = Column(Integer, ForeignKey("user_projects.id"))
    day_plan_id = Column(Integer, ForeignKey("skill_day_plans.id"))
    completed_at = Column(DateTime, default=datetime.utcnow)
    created_at = Column(DateTime, default=datetime.utcnow)


class ProjectTask(Base):
    """User-specific tasks for a project."""
    __tablename__ = "project_tasks"
    __table_args__ = (UniqueConstraint("project_id", "milestone_id", "title", name="uq_project_milestone_task_title"),)

    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("user_projects.id"), index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    milestone_id = Column(Integer, ForeignKey("project_milestones.id"), index=True, nullable=True)
    title = Column(String, nullable=False)
    description = Column(Text, default="")
    status = Column(String, default="todo")  # todo, in_progress, completed
    priority = Column(String, default="medium")  # low, medium, high
    due_date = Column(String, default="")
    estimated_minutes = Column(Integer, default=60)
    created_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime)

    project = relationship("UserProject")
    milestone = relationship("ProjectMilestone", back_populates="tasks")
    skills = relationship("ProjectTaskSkill", back_populates="task", cascade="all, delete-orphan")


class ProjectTaskSkill(Base):
    """Skills practiced by a project task."""
    __tablename__ = "project_task_skills"

    id = Column(Integer, primary_key=True)
    task_id = Column(Integer, ForeignKey("project_tasks.id"), index=True, nullable=False)
    skill_id = Column(String, index=True, nullable=False)
    skill_name = Column(String, nullable=False)
    learning_type = Column(String, default="Practice")
    learning_outcome = Column(Text, default="")

    task = relationship("ProjectTask", back_populates="skills")


class SkillProgress(Base):
    """Evidence-based skill progress, not automatic mastery."""
    __tablename__ = "skill_progress"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    skill_id = Column(String, index=True, nullable=False)
    skill_name = Column(String, nullable=False)
    current_level = Column(String, default="Beginner")
    target_level = Column(String, default="Intermediate")
    progress_percentage = Column(Integer, default=0)
    evidence_type = Column(String, default="Manual")
    evidence_reference = Column(String, default="")
    last_updated = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
