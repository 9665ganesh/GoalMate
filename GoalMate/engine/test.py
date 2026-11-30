from pathlib import Path
from .pipeline import GoalMateEngine


def print_line():
    print("=" * 70)


def main():

    print_line()
    print("             GOALMATE AI ENGINE TEST")
    print_line()

    # ------------------------------------------------
    # IMPORTANT:
    # Put your CV inside the GoalMate folder
    # Example:
    #
    # GoalMate/
    #     resume.pdf
    #
    # Or change this path below.
    # ------------------------------------------------

    BASE_DIR = Path(__file__).resolve().parent.parent

    cv_file = BASE_DIR / "resume.pdf"

    # Change this to a career available
    # in GoalMate_careers.csv
    target_career = "AI Engineer"

    print(f"CV: {cv_file}")
    print(f"Target Career: {target_career}")

    # Initialize engine
    engine = GoalMateEngine()

    # Run analysis
    result = engine.analyze_cv(
        str(cv_file),
        target_career
    )

    # ------------------------------------------------
    # EXTRACTED SKILLS
    # ------------------------------------------------

    print_line()
    print("EXTRACTED SKILLS")
    print_line()

    skills = result["extracted_skills"]

    if len(skills) == 0:

        print("No skills found.")

    else:

        for skill in skills:

            print(
                f"- {skill['skill_name']} "
                f"(ID: {skill['skill_id']})"
            )

    # ------------------------------------------------
    # SKILL GAP
    # ------------------------------------------------

    gap = result["skill_gap"]

    print_line()
    print("SKILL GAP ANALYSIS")
    print_line()

    print(
        f"Career: {gap['career']}"
    )

    print(
        f"Career ID: {gap['career_id']}"
    )

    print(
        f"Skill Match: "
        f"{gap['match_percentage']}%"
    )

    # ------------------------------------------------
    # MATCHED SKILLS
    # ------------------------------------------------

    print_line()
    print("MATCHED SKILLS")
    print_line()

    for skill in gap["matched_skills"]:

        print(
                f"[x] {skill['skill_name']} "
            f"(Importance: {skill['importance']})"
        )

    # ------------------------------------------------
    # MISSING SKILLS
    # ------------------------------------------------

    print_line()
    print("MISSING SKILLS")
    print_line()

    if len(gap["missing_skills"]) == 0:

        print("No missing skills!")

    else:

        for skill in gap["missing_skills"]:

            print(
                f"[ ] {skill['skill_name']} "
                f"(Importance: {skill['importance']})"
            )

    # ------------------------------------------------
    # RESOURCES
    # ------------------------------------------------

    print_line()
    print("RECOMMENDED RESOURCES")
    print_line()

    resources = result[
        "recommended_resources"
    ]

    if len(resources) == 0:

        print("No matching resources found.")

    else:

        for i, resource in enumerate(
            resources,
            start=1
        ):

            print(
                f"{i}. {resource}"
            )

    # ------------------------------------------------
    # PROJECTS
    # ------------------------------------------------

    print_line()
    print("RECOMMENDED PROJECTS")
    print_line()

    projects = result[
        "recommended_projects"
    ]

    if len(projects) == 0:

        print("No matching projects found.")

    else:

        for i, project in enumerate(
            projects,
            start=1
        ):

            print(
                f"{i}. {project}"
            )

    print_line()
    print("GOALMATE ANALYSIS COMPLETED")
    print_line()


if __name__ == "__main__":
    main()
