import json
from pathlib import Path

import pandas as pd

from engine.pipeline import GoalMateEngine


EVAL_DIR = Path(__file__).resolve().parent / "evaluation"


def precision_recall_f1(predicted, expected):
    predicted = set(predicted)
    expected = set(expected)
    if not predicted and not expected:
        return 1.0, 1.0, 1.0
    if not predicted or not expected:
        return 0.0, 0.0, 0.0
    tp = len(predicted & expected)
    precision = tp / len(predicted) if predicted else 0.0
    recall = tp / len(expected) if expected else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if precision + recall else 0.0
    return precision, recall, f1


def average_score(index, rows):
    return round(sum(row[index] for row in rows) / len(rows), 4) if rows else 0


def evaluate_csv(engine, resumes_path, skills_path, careers_path):
    resumes = pd.read_csv(resumes_path).fillna("")
    truth_skills = pd.read_csv(skills_path).fillna("")
    truth_careers = pd.read_csv(careers_path).fillna("")

    if resumes.empty:
        return False

    skill_scores = []
    career_scores = []
    career_top1_hits = []
    career_top3_hits = []

    for _, resume in resumes.iterrows():
        resume_id = resume["resume_id"]
        predicted_skills = [
            item["skill_name"].lower()
            for item in engine.extractor.extract_skills(str(resume["resume_text"]))
        ]
        expected_skills = [
            str(item).lower()
            for item in truth_skills[truth_skills["resume_id"] == resume_id]["skill_name"]
        ]
        skill_scores.append(precision_recall_f1(predicted_skills, expected_skills))

        skill_records = engine.extractor.extract_skills(str(resume["resume_text"]))
        matches = engine.gap_analyzer.match_all_careers({item["skill_id"] for item in skill_records})
        top_careers = [item["career"].lower() for item in sorted(matches, key=lambda row: row["match_percentage"], reverse=True)[:3]]
        expected_careers = [
            str(item).lower()
            for item in truth_careers[truth_careers["resume_id"] == resume_id]["career_name"]
        ]
        career_scores.append(precision_recall_f1(top_careers, expected_careers))
        expected_set = set(expected_careers)
        career_top1_hits.append(bool(top_careers[:1] and set(top_careers[:1]) & expected_set))
        career_top3_hits.append(bool(set(top_careers) & expected_set))

    print(f"Evaluation rows: {len(resumes)}")
    print("Skill extraction:")
    print(
        f"precision={average_score(0, skill_scores)} "
        f"recall={average_score(1, skill_scores)} "
        f"f1={average_score(2, skill_scores)}"
    )
    print("Career recommendation @3:")
    print(
        f"precision={average_score(0, career_scores)} "
        f"recall={average_score(1, career_scores)} "
        f"f1={average_score(2, career_scores)}"
    )
    print(
        f"Career Top-1 accuracy={sum(career_top1_hits) / len(career_top1_hits):.4f} "
        f"Top-3 accuracy={sum(career_top3_hits) / len(career_top3_hits):.4f}"
    )
    return True


def evaluate_json(engine, ground_truth_path):
    ground_truth = json.loads(ground_truth_path.read_text(encoding="utf-8"))
    resumes = ground_truth.get("resumes")
    if not isinstance(resumes, list) or not resumes:
        raise ValueError(f"No resume entries found in {ground_truth_path}.")

    skill_scores = []
    for resume in resumes:
        resume_name = resume.get("file_pdf") or resume.get("file_docx")
        if not resume_name:
            raise ValueError(f"Resume entry {resume.get('id', '<unknown>')} has no file_pdf or file_docx.")

        resume_path = EVAL_DIR / resume_name
        if not resume_path.is_file() and resume.get("file_docx"):
            resume_path = EVAL_DIR / resume["file_docx"]
        if not resume_path.is_file():
            raise FileNotFoundError(f"Evaluation resume not found: {resume_path}")

        resume_text = engine.parser.extract_text(str(resume_path))
        if not resume_text.strip():
            raise ValueError(f"No text could be extracted from evaluation resume: {resume_path}")

        predicted_skills = [
            item["skill_name"].lower()
            for item in engine.extractor.extract_skills(resume_text)
        ]
        expected_skills = [
            str(skill).lower()
            for skill in resume.get("expected_skills", [])
        ]
        skill_scores.append(precision_recall_f1(predicted_skills, expected_skills))

    print(f"Evaluation rows: {len(resumes)}")
    print("Skill extraction:")
    print(
        f"precision={average_score(0, skill_scores)} "
        f"recall={average_score(1, skill_scores)} "
        f"f1={average_score(2, skill_scores)}"
    )
    print("Career recommendation: not evaluated (ground_truth.json has no career labels).")


def main():
    resumes_path = EVAL_DIR / "resumes.csv"
    skills_path = EVAL_DIR / "ground_truth_skills.csv"
    careers_path = EVAL_DIR / "career_ground_truth.csv"
    ground_truth_path = EVAL_DIR / "ground_truth.json"

    csv_paths = (resumes_path, skills_path, careers_path)
    if all(path.is_file() for path in csv_paths):
        engine = GoalMateEngine()
        if evaluate_csv(engine, *csv_paths):
            return

    if ground_truth_path.is_file():
        evaluate_json(GoalMateEngine(), ground_truth_path)
        return

    missing_paths = [str(path) for path in csv_paths if not path.is_file()]
    if missing_paths:
        missing = ", ".join(missing_paths)
        raise FileNotFoundError(
            f"Evaluation CSV input(s) missing: {missing}. "
            f"Alternatively, provide {ground_truth_path} and its resume files."
        )
    print("No evaluation rows found in the CSV inputs or JSON ground truth.")


if __name__ == "__main__":
    main()
