from pathlib import Path

from .cv_parser import CVParser
from .skill_extractor import SkillExtractor
from .skill_gap import SkillGapAnalyzer
from .recommender import Recommender


class GoalMateEngine:

    def __init__(self):

        # GoalMate project root
        BASE_DIR = Path(__file__).resolve().parent.parent

        # Your actual folder is Data
        DATA_DIR = BASE_DIR / "Data"

        # Actual filenames from your project
        skills_file = DATA_DIR / "GoalMate_skills.csv"
        careers_file = DATA_DIR / "GoalMate_careers.csv"
        career_skills_file = (
            DATA_DIR / "GoalMate_career_skills.csv"
        )
        learning_paths_file = DATA_DIR / "GoalMate_learning_paths.csv"
        resources_file = (
            DATA_DIR / "GoalMate_resources.csv"
        )
        skill_learning_resources_file = (
            DATA_DIR / "GoalMate_skill_learning_resources.csv"
        )
        projects_file = DATA_DIR / "projects_master.csv"
        project_skills_file = DATA_DIR / "project_skills.csv"
        aliases_file = (
            DATA_DIR / "GoalMate_skill_aliases.csv"
        )
        skills_master_file = DATA_DIR / "GoalMate_skills_master_filled.csv"

        # Check files
        required_files = [
            skills_file,
            careers_file,
            career_skills_file,
            resources_file,
            projects_file,
            aliases_file
        ]

        for file in required_files:

            if not file.exists():

                raise FileNotFoundError(
                    f"Required file not found:\n{file}"
                )

        # Initialize modules
        self.parser = CVParser()

        self.extractor = SkillExtractor(
            str(skills_file),
            str(aliases_file)
        )

        self.gap_analyzer = SkillGapAnalyzer(
            str(careers_file),
            str(skills_file),
            str(career_skills_file),
            str(learning_paths_file) if learning_paths_file.exists() else None
        )

        self.recommender = Recommender(
            str(resources_file),
            str(projects_file),
            str(project_skills_file) if project_skills_file.exists() else None,
            str(skill_learning_resources_file) if skill_learning_resources_file.exists() else None,
            str(skills_master_file) if skills_master_file.exists() else None,
            str(aliases_file),
        )

    def analyze_cv(
        self,
        cv_file,
        target_career
    ):

        print("\nReading CV...")

        # 1. Extract CV text
        cv_text = self.parser.extract_text(
            cv_file
        )

        if not cv_text.strip():

            raise ValueError(
                "No text could be extracted from CV."
            )

        print("CV text extracted.")

        # 2. Extract skills
        print("\nExtracting skills...")

        user_skills = self.extractor.extract_skills(
            cv_text
        )

        print(
            f"Found {len(user_skills)} skills."
        )

        # 3. Skill gap
        print("\nAnalyzing skill gap...")

        gap_result = self.gap_analyzer.analyze(
            user_skills,
            target_career
        )

        # 4. Recommendations
        print("\nGenerating recommendations...")

        resources = (
            self.recommender.recommend_resources(
                gap_result["missing_skills"]
            )
        )

        projects = (
            self.recommender.recommend_projects(
                gap_result["missing_skills"],
                target_career=target_career,
                current_skills=user_skills,
            )
        )

        # Final result
        result = {

            "target_career": target_career,

            "cv_text_length": len(cv_text),

            "extracted_skills": user_skills,

            "skill_gap": gap_result,

            "recommended_resources": resources,

            "recommended_projects": projects
        }

        return result
