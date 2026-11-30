from pathlib import Path
from urllib.parse import urlparse

import pandas as pd


DATA_DIR = Path(__file__).resolve().parent / "Data"


FILES = {
    "careers": "GoalMate_careers.csv",
    "skills": "GoalMate_skills.csv",
    "career_skills": "GoalMate_career_skills.csv",
    "resources": "GoalMate_resources.csv",
    "projects": "projects_master.csv",
    "project_skills": "project_skills.csv",
    "skill_aliases": "GoalMate_skill_aliases.csv",
}


def load_csv(name, errors):
    path = DATA_DIR / FILES[name]
    if not path.exists():
        errors.append(f"missing file: {path}")
        return pd.DataFrame()
    return pd.read_csv(path).fillna("")


def require_columns(df, columns, label, errors):
    missing = [column for column in columns if column not in df.columns]
    if missing:
        errors.append(f"{label}: missing columns {missing}")


def check_unique(df, column, label, errors):
    if column not in df.columns:
        return
    dupes = df[df[column].astype(str).duplicated()][column].astype(str).tolist()
    if dupes:
        errors.append(f"{label}: duplicate {column} values {dupes[:10]}")


def check_fk(df, column, valid_values, label, errors):
    if column not in df.columns:
        return
    invalid = sorted(set(df[column].astype(str)) - valid_values - {""})
    if invalid:
        errors.append(f"{label}: invalid {column} references {invalid[:10]}")


def valid_url(value):
    parsed = urlparse(str(value))
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def main():
    errors = []
    careers = load_csv("careers", errors)
    skills = load_csv("skills", errors)
    skills_master = pd.read_csv(DATA_DIR / "GoalMate_skills_master_filled.csv").fillna("") if (DATA_DIR / "GoalMate_skills_master_filled.csv").exists() else pd.DataFrame()
    career_skills = load_csv("career_skills", errors)
    resources = load_csv("resources", errors)
    projects = load_csv("projects", errors)
    project_skills = load_csv("project_skills", errors)
    aliases = load_csv("skill_aliases", errors)

    require_columns(careers, ["career_id"], "careers", errors)
    require_columns(skills, ["skill_id"], "skills", errors)
    require_columns(career_skills, ["career_id", "skill_id", "importance"], "career_skills", errors)
    require_columns(resources, ["resource_id", "skill_id", "url"], "resources", errors)
    require_columns(projects, ["project_id"], "projects", errors)
    require_columns(project_skills, ["project_id", "skill_id"], "project_skills", errors)
    require_columns(aliases, ["alias", "skill_id"], "skill_aliases", errors)

    for label, df, column in [
        ("careers", careers, "career_id"),
        ("skills", skills, "skill_id"),
        ("career_skills", career_skills, "career_skill_id"),
        ("resources", resources, "resource_id"),
        ("projects", projects, "project_id"),
        ("project_skills", project_skills, "project_skill_id"),
        ("skill_aliases", aliases, "alias_id"),
    ]:
        check_unique(df, column, label, errors)

    skill_ids = set(skills.get("skill_id", pd.Series(dtype=str)).astype(str))
    career_ids = set(careers.get("career_id", pd.Series(dtype=str)).astype(str))

    check_fk(career_skills, "career_id", career_ids, "career_skills", errors)
    check_fk(career_skills, "skill_id", skill_ids, "career_skills", errors)
    check_fk(resources, "skill_id", skill_ids, "resources", errors)
    check_fk(project_skills, "project_id", set(projects.get("project_id", pd.Series(dtype=str)).astype(str)), "project_skills", errors)
    project_skill_ids = set(skills_master.get("skill_id", pd.Series(dtype=str)).astype(str)) or skill_ids
    check_fk(project_skills, "skill_id", project_skill_ids, "project_skills", errors)

    milestones_path = DATA_DIR / "project_milestones.csv"
    if milestones_path.exists():
        milestones = pd.read_csv(milestones_path).fillna("")
        require_columns(milestones, ["milestone_id", "project_id", "milestone_order", "milestone_title"], "project_milestones", errors)
        check_fk(milestones, "project_id", set(projects.get("project_id", pd.Series(dtype=str)).astype(str)), "project_milestones", errors)
    check_fk(aliases, "skill_id", skill_ids, "skill_aliases", errors)

    if "importance" in career_skills.columns:
        bad = []
        for value in career_skills["importance"]:
            try:
                number = float(value)
            except ValueError:
                bad.append(value)
                continue
            if number < 1 or number > 5:
                bad.append(value)
        if bad:
            errors.append(f"career_skills: invalid importance values {bad[:10]}")

    if "required_level" in career_skills.columns:
        allowed = {"Beginner", "Intermediate", "Advanced", ""}
        bad = sorted(set(career_skills["required_level"].astype(str)) - allowed)
        if bad:
            errors.append(f"career_skills: invalid required_level values {bad}")

    for label, df in [("resources", resources), ("projects", projects)]:
        if "url" not in df.columns:
            continue
        bad_urls = [url for url in df["url"].astype(str) if url and not valid_url(url)]
        if bad_urls:
            errors.append(f"{label}: invalid URLs {bad_urls[:10]}")

    for label, df in [("resources", resources), ("projects", projects), ("skill_aliases", aliases)]:
        if "source" in df.columns:
            missing = df[df["source"].astype(str).str.strip() == ""]
            if len(missing):
                errors.append(f"{label}: {len(missing)} rows missing source/provenance")

    if errors:
        print("Dataset validation failed:")
        for error in errors:
            print(f"- {error}")
        raise SystemExit(1)

    print("Dataset validation passed.")


if __name__ == "__main__":
    main()
