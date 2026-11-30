import pandas as pd


class SkillGapAnalyzer:

    def __init__(
        self,
        careers_file,
        skills_file,
        career_skills_file,
        learning_paths_file=None
    ):

        self.careers = pd.read_csv(careers_file)
        self.skills = pd.read_csv(skills_file)
        self.career_skills = pd.read_csv(career_skills_file)
        self.learning_paths = pd.read_csv(learning_paths_file) if learning_paths_file else pd.DataFrame()

        self._detect_columns()
        self._build_indexes()

    def _find_column(self, dataframe, possible):

        for column in possible:

            if column in dataframe.columns:
                return column

        for column in dataframe.columns:

            for p in possible:

                if column.lower() == p.lower():
                    return column

        return None

    def _detect_columns(self):

        self.career_id_col = self._find_column(
            self.careers,
            ["career_id", "occupation_id", "id", "careerId"]
        )

        self.career_name_col = self._find_column(
            self.careers,
            ["career_name", "occupation", "name", "title"]
        )

        self.relation_career_col = self._find_column(
            self.career_skills,
            ["career_id", "occupation_id", "careerId"]
        )

        self.relation_skill_col = self._find_column(
            self.career_skills,
            ["skill_id", "skillId"]
        )

        self.importance_col = self._find_column(
            self.career_skills,
            ["importance", "weight", "score", "level"]
        )

        self.skill_id_col = self._find_column(
            self.skills,
            ["skill_id", "id", "skillId"]
        )

        self.skill_name_col = self._find_column(
            self.skills,
            ["skill_name", "name", "skill"]
        )

        if self.relation_career_col is None:
            raise ValueError(
                "career_id column not found in career_skills CSV"
            )

        if self.relation_skill_col is None:
            raise ValueError(
                "skill_id column not found in career_skills CSV"
            )

    def _build_indexes(self):
        self.skill_names_by_id = {
            str(row[self.skill_id_col]): str(row[self.skill_name_col])
            for _, row in self.skills.iterrows()
        }
        self.skill_ids_by_name = {
            str(row[self.skill_name_col]).strip().lower(): str(row[self.skill_id_col])
            for _, row in self.skills.iterrows()
        }
        self.skill_metadata_by_id = {
            str(row[self.skill_id_col]): {
                key: (None if pd.isna(value) else value)
                for key, value in row.items()
                if key not in {self.skill_id_col, self.skill_name_col}
            }
            for _, row in self.skills.iterrows()
        }
        self.career_ids_by_name = {
            str(row[self.career_name_col]).strip().lower(): str(row[self.career_id_col])
            for _, row in self.careers.iterrows()
        }
        self.career_names_by_id = {
            str(row[self.career_id_col]): str(row[self.career_name_col])
            for _, row in self.careers.iterrows()
        }
        self.required_skills_by_career = {}
        path_stages = {}
        if not self.learning_paths.empty:
            career_col = self._find_column(self.learning_paths, ["career_id"])
            path_skill_col = self._find_column(self.learning_paths, ["skill_id"])
            stage_col = self._find_column(self.learning_paths, ["stage"])
            order_col = self._find_column(self.learning_paths, ["order_no", "order"])
            hours_col = self._find_column(self.learning_paths, ["estimated_hours", "duration_hours", "hours"])
            if career_col and path_skill_col:
                paths = self.learning_paths.copy()
                if order_col:
                    paths[order_col] = pd.to_numeric(paths[order_col], errors="coerce").fillna(999999)
                    paths = paths.sort_values(order_col)
                for _, path in paths.iterrows():
                    path_stages.setdefault((str(path[career_col]), str(path[path_skill_col])), {
                        "stage": str(path[stage_col]) if stage_col and pd.notna(path[stage_col]) else "",
                        "path_order": int(path[order_col]) if order_col else 999999,
                        "estimated_hours": float(path[hours_col]) if hours_col and pd.notna(path[hours_col]) else 4.0,
                    })
        for _, row in self.career_skills.iterrows():
            career_id = str(row[self.relation_career_col])
            skill_id = str(row[self.relation_skill_col])
            skill_name = self.skill_names_by_id.get(skill_id)
            if not skill_name:
                continue
            try:
                importance = float(row[self.importance_col]) if self.importance_col else 1.0
            except (TypeError, ValueError):
                importance = 1.0
            self.required_skills_by_career.setdefault(career_id, []).append({
                "skill_id": skill_id,
                "skill_name": skill_name,
                "importance": importance,
                **self.skill_metadata_by_id.get(skill_id, {}),
                **path_stages.get((career_id, skill_id), {}),
            })

        for career_id, career_name in self.career_names_by_id.items():
            existing = self.required_skills_by_career.get(career_id, [])
            if len(existing) >= 5:
                continue
            existing_ids = {skill["skill_id"] for skill in existing}
            for skill_name, importance in self._fallback_skills_for_career(career_name):
                skill_id = self.skill_ids_by_name.get(skill_name.lower())
                if not skill_id or skill_id in existing_ids:
                    continue
                existing.append({
                    "skill_id": skill_id,
                    "skill_name": self.skill_names_by_id.get(skill_id, skill_name),
                    "importance": importance
                })
                existing_ids.add(skill_id)
            self.required_skills_by_career[career_id] = existing

    def _fallback_skills_for_career(self, career_name):
        """Fill sparse synthetic career mappings with defensible engineering requirements."""
        name = str(career_name).lower()
        common = [("Python", 5), ("Git", 4), ("SQL", 3)]

        if "machine learning" in name or "ai engineer" in name or "mlops" in name:
            return common + [
                ("Machine Learning", 5),
                ("NumPy", 4),
                ("Pandas", 4),
                ("Scikit-learn", 4),
                ("Statistics", 4),
                ("Deep Learning", 3),
                ("PyTorch", 3),
                ("Docker", 3),
            ]
        if "data scientist" in name:
            return common + [
                ("Statistics", 5),
                ("Pandas", 5),
                ("NumPy", 4),
                ("Machine Learning", 4),
                ("Data Visualization", 4),
                ("Data Cleaning", 4),
                ("Scikit-learn", 3),
            ]
        if "data analyst" in name:
            return [
                ("SQL", 5),
                ("Excel", 4),
                ("Statistics", 4),
                ("Data Visualization", 4),
                ("Data Cleaning", 4),
                ("Python", 3),
                ("Pandas", 3),
            ]
        if "nlp" in name or "generative" in name:
            return common + [
                ("Natural Language Processing", 5),
                ("Transformers", 4),
                ("LLM", 4),
                ("Deep Learning", 4),
                ("PyTorch", 3),
                ("RAG", 3),
            ]
        if "computer vision" in name:
            return common + [
                ("Computer Vision", 5),
                ("OpenCV", 4),
                ("Deep Learning", 4),
                ("PyTorch", 4),
                ("NumPy", 3),
                ("Machine Learning", 3),
            ]
        if "backend" in name:
            return [
                ("Python", 4),
                ("Git", 4),
                ("SQL", 4),
                ("REST API", 5),
                ("FastAPI", 4),
                ("Docker", 3),
                ("Node.js", 3),
            ]
        if "full stack" in name or "software" in name:
            return [
                ("Git", 5),
                ("JavaScript", 5),
                ("React", 4),
                ("Node.js", 4),
                ("REST API", 4),
                ("SQL", 3),
                ("Docker", 3),
            ]
        if "data engineer" in name:
            return [
                ("Python", 4),
                ("SQL", 5),
                ("Git", 4),
                ("Docker", 3),
                ("Data Cleaning", 4),
                ("Pandas", 3),
            ]
        return common + [("Data Visualization", 3), ("Docker", 2)]

    def match_all_careers(self, user_skill_ids):
        matches = []
        possessed = {str(skill_id) for skill_id in user_skill_ids}
        for career_id, required_skills in self.required_skills_by_career.items():
            total_weight = sum(skill["importance"] for skill in required_skills)
            matched_weight = sum(
                skill["importance"]
                for skill in required_skills
                if skill["skill_id"] in possessed
            )
            matches.append({
                "career": self.career_names_by_id.get(career_id, career_id),
                "match_percentage": round((matched_weight / total_weight) * 100, 2) if total_weight else 0
            })
        return matches

    def _get_career_id(self, career_name):

        if self.career_name_col is None:
            return career_name

        requested = str(career_name or "").strip().lower()
        exact_id = self.career_ids_by_name.get(requested)
        if exact_id:
            return exact_id

        if requested:
            matches = self.careers[
                self.careers[self.career_name_col]
                .astype(str)
                .str.lower()
                .str.contains(
                    requested,
                    na=False,
                    regex=False
                )
            ]

            if len(matches) > 0:
                return matches.iloc[0][self.career_id_col]

        if len(self.careers) > 0:
            return self.careers.iloc[0][self.career_id_col]

        raise ValueError(f"Career not found: {career_name}")

    def analyze(self, user_skills, career_name):

        career_id = self._get_career_id(career_name)

        career_data = self.required_skills_by_career.get(str(career_id), [])

        if not career_data:
            raise ValueError(
                f"No skills found for career: {career_name}"
            )

        user_skill_levels = {}

        for skill in user_skills:
            skill_id = str(skill["skill_id"])
            # Profile records track proficiency; only fully acquired skills close
            # the career gap. Legacy callers without a proficiency field retain
            # the historical meaning that listed skills are already possessed.
            proficiency = skill.get("proficiency")
            acquired = proficiency is None or float(proficiency or 0) >= 100
            user_skill_levels[skill_id] = user_skill_levels.get(skill_id, False) or acquired

        required_skills = []

        for skill in career_data:
            required_skills.append({
                **skill,
                "possessed": user_skill_levels.get(str(skill["skill_id"]), False)
            })

        total_weight = sum(
            skill["importance"]
            for skill in required_skills
        )

        matched_weight = sum(
            skill["importance"]
            for skill in required_skills
            if skill["possessed"]
        )

        if total_weight > 0:
            match_percentage = (
                matched_weight / total_weight
            ) * 100
        else:
            match_percentage = 0

        missing_skills = [
            skill
            for skill in required_skills
            if not skill["possessed"]
        ]

        matched_skills = [
            skill
            for skill in required_skills
            if skill["possessed"]
        ]

        missing_skills.sort(
            key=lambda x: x["importance"],
            reverse=True
        )

        return {
            "career": career_name,
            "career_id": str(career_id),
            "match_percentage": round(
                match_percentage, 2
            ),
            "required_skills": required_skills,
            "matched_skills": matched_skills,
            "missing_skills": missing_skills
        }
