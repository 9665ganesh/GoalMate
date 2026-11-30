import pandas as pd


class Recommender:

    def __init__(
        self,
        resources_file,
        projects_file,
        project_skills_file=None,
        skill_learning_resources_file=None,
        skills_master_file=None,
        aliases_file=None,
    ):

        self.resources = pd.read_csv(
            resources_file
        )

        self.projects = pd.read_csv(
            projects_file
        )

        # Normalize the project master schema for the existing recommendation UI,
        # while retaining the source columns for project details and traceability.
        if "title" not in self.projects and "project_title" in self.projects:
            self.projects["title"] = self.projects["project_title"]
        if "difficulty" not in self.projects and "difficulty_level" in self.projects:
            self.projects["difficulty"] = self.projects["difficulty_level"]
        if "domain" not in self.projects:
            self.projects["domain"] = self.projects.get("project_type", self.projects.get("target_career", "Engineering"))
        if "estimated_hours" not in self.projects and "estimated_days" in self.projects:
            # Treat four focused learning hours as one project day.
            self.projects["estimated_hours"] = pd.to_numeric(self.projects["estimated_days"], errors="coerce").fillna(5) * 4

        self.project_skills = (
            pd.read_csv(project_skills_file)
            if project_skills_file
            else pd.DataFrame()
        )
        learning_rows = (
            pd.read_csv(skill_learning_resources_file).fillna("")
            if skill_learning_resources_file
            else pd.DataFrame()
        )
        self.skill_learning_resources = {
            str(row["skill_id"]): row.to_dict()
            for _, row in learning_rows.iterrows()
        } if not learning_rows.empty and "skill_id" in learning_rows else {}
        self.skills_master = pd.read_csv(skills_master_file).fillna("") if skills_master_file else pd.DataFrame()
        self.skill_aliases = pd.read_csv(aliases_file).fillna("") if aliases_file else pd.DataFrame()

    @staticmethod
    def _norm(value):
        return "".join(ch for ch in str(value or "").lower() if ch.isalnum())

    def dataset_skill(self, skill):
        """Match a career skill to the supplied master by name, ID, or alias."""
        if self.skills_master.empty:
            return None
        name = str(skill.get("skill_name") or "")
        skill_id = str(skill.get("skill_id") or "")
        rows = self.skills_master
        exact_id = rows[rows.skill_id.astype(str).str.casefold() == skill_id.casefold()]
        if len(exact_id) and str(exact_id.iloc[0].skill_name).casefold() == name.casefold():
            return exact_id.iloc[0].to_dict()
        wanted = self._norm(name)
        exact = rows[rows.skill_name.map(self._norm) == wanted]
        if len(exact):
            return exact.iloc[0].to_dict()
        aliases = self.skill_aliases
        if not aliases.empty and {"alias", "canonical_skill"}.issubset(aliases.columns):
            alias_values = aliases[aliases.canonical_skill.map(self._norm) == wanted].alias.tolist()
            for alias in alias_values:
                found = rows[rows.skill_name.map(self._norm) == self._norm(alias)]
                if len(found): return found.iloc[0].to_dict()
        # Conservative partial match supports names like NLP / Natural Language Processing.
        matches = rows[rows.skill_name.map(lambda value: len(self._norm(value)) >= 3 and (wanted in self._norm(value) or self._norm(value) in wanted))]
        return matches.iloc[0].to_dict() if len(matches) and len(wanted) >= 3 else None

    def learning_links_for_skill(self, skill_id):
        if not self.skills_master.empty:
            rows = self.skills_master[self.skills_master.skill_id.astype(str) == str(skill_id or "")]
            if len(rows):
                return rows.iloc[0].to_dict()
        legacy = self.skill_learning_resources.get(str(skill_id or ""), {})
        return legacy

    def learning_links_for_name(self, skill_name, skill_id=""):
        row = self.dataset_skill({"skill_name": skill_name, "skill_id": skill_id})
        if not row:
            return self.learning_links_for_skill(skill_id)
        return {**row, "dataset_skill_id": str(row.get("skill_id") or ""),
                "documentation_url": row.get("documentation_url", ""),
                "video_url": row.get("video_url", ""), "video_title": row.get("video_title", ""),
                "video_creator": row.get("video_creator", ""), "video_match_scope": row.get("video_match_scope", "")}

    def _find_column(self, dataframe, possible):

        for column in possible:

            if column in dataframe.columns:
                return column

        for column in dataframe.columns:

            for p in possible:

                if column.lower() == p.lower():
                    return column

        return None

    def recommend_resources(
        self,
        missing_skills,
        limit=500,
        context="gap"
    ):

        if not self.skills_master.empty:
            recommendations = []
            seen = set()
            for skill in missing_skills:
                row = self.dataset_skill(skill)
                if not row:
                    continue
                for kind, url, title in (
                    ("documentation", row.get("documentation_url", ""), f"{row.get('skill_name', '')} documentation"),
                    ("video", row.get("video_url", ""), row.get("video_title", "")),
                ):
                    url = str(url or "").strip()
                    identity = url.casefold().rstrip("/")
                    if not url or identity in seen:
                        continue
                    seen.add(identity)
                    recommendations.append({
                        "resource_id": f"{row.get('skill_id')}:{kind}", "skill_id": str(row.get("skill_id")),
                        "skill_name": row.get("skill_name", ""), "category": row.get("category", ""),
                        "title": title or "Learning video", "url": url, "content_type": kind,
                        "documentation_url": url if kind == "documentation" else "",
                        "video_url": url if kind == "video" else "",
                        "video_title": row.get("video_title", ""), "video_creator": row.get("video_creator", ""),
                        "video_match_scope": row.get("video_match_scope", ""), "matched_skills": row.get("skill_name", ""),
                        "recommendation_reason": f"Recommended for the missing {row.get('skill_name', '')} career skill.",
                    })
            return recommendations[:limit]
        if len(self.resources) == 0: return []

        skill_column = self._find_column(
            self.resources,
            [
                "skill_id",
                "skill",
                "skills",
                "skill_name"
            ]
        )

        if skill_column is None:
            return []

        missing_ids = {
            str(skill["skill_id"]).lower()
            for skill in missing_skills
        }

        missing_id_names = {
            str(skill["skill_id"]).lower(): str(skill["skill_name"])
            for skill in missing_skills
        }

        missing_names = {
            str(skill["skill_name"]).lower(): str(skill["skill_name"])
            for skill in missing_skills
        }

        recommendations = []

        for _, row in self.resources.iterrows():

            value = str(row[skill_column]).lower()
            searchable = " ".join(str(row.get(column, "")) for column in row.index).lower()

            matched = False

            for skill_id in missing_ids:

                if skill_id == value or skill_id in searchable:
                    matched = True

            for skill_name in missing_names:

                if skill_name in value or skill_name in searchable:
                    matched = True

            if matched:

                item = row.to_dict()
                item["title"] = str(item.get("title", "Learning resource"))
                item["matched_skills"] = self._matched_skill_names(
                    row,
                    skill_column,
                    missing_ids,
                    missing_names
                )
                learning_links = self.learning_links_for_skill(row.get("skill_id"))
                item["documentation_url"] = item.get("documentation_url") or learning_links.get("documentation_url", "")
                item["video_url"] = item.get("video_url") or learning_links.get("video_url", "")
                item["video_title"] = item.get("video_title") or learning_links.get("video_title", "")
                item["video_creator"] = item.get("video_creator") or learning_links.get("video_creator", "")

                item["recommendation_reason"] = (
                    "Recommended because it matches "
                    + ("a missing career skill." if context == "gap" else "a confirmed skill.")
                )

                recommendations.append(item)

        return recommendations[:limit]

    def recommend_projects(
        self,
        missing_skills,
        limit=10,
        context="gap",
        exclude_project_ids=None,
        target_career=None,
        current_skills=None,
    ):

        if len(self.projects) == 0:
            return []

        missing_ids = {
            str(skill["skill_id"]).lower()
            for skill in missing_skills
        }

        missing_id_names = {
            str(skill["skill_id"]).lower(): str(skill["skill_name"])
            for skill in missing_skills
        }

        missing_names = {
            str(skill["skill_name"]).lower(): str(skill["skill_name"])
            for skill in missing_skills
        }

        project_skill_column = self._find_column(
            self.projects,
            [
                "skill_id",
                "skills",
                "skill",
                "skill_name",
                "required_skills"
            ]
        )

        project_skill_map = {}
        project_skill_name_map = {}
        if project_skill_column is None and len(self.project_skills) > 0:
            project_id_col = self._find_column(self.project_skills, ["project_id", "projectId"])
            skill_id_col = self._find_column(self.project_skills, ["skill_id", "skillId"])
            skill_name_col = self._find_column(self.project_skills, ["skill_name", "skillName"])
            if project_id_col and skill_id_col:
                for _, row in self.project_skills.iterrows():
                    project_id = str(row[project_id_col])
                    project_skill_map.setdefault(project_id, []).append(str(row[skill_id_col]))
                    if skill_name_col and str(row.get(skill_name_col, "")).strip():
                        project_skill_name_map.setdefault(project_id, []).append(str(row[skill_name_col]))

        if project_skill_column is None and not project_skill_map:
            return []

        project_id_column = self._find_column(self.projects, ["project_id", "id", "projectId"])
        career_column = self._find_column(self.projects, ["target_career", "career_name"])
        skill_type_column = self._find_column(self.project_skills, ["skill_type", "type"]) if len(self.project_skills) else None
        project_column = self._find_column(self.project_skills, ["project_id", "projectId"]) if len(self.project_skills) else None

        def normalized(value):
            return self._norm(value)

        aliases = self.skill_aliases
        aliases_by_canonical = {}
        alias_canonical = {}
        if not aliases.empty and {"alias", "canonical_skill"}.issubset(aliases.columns):
            for _, alias_row in aliases.iterrows():
                alias_name = normalized(alias_row.get("alias", ""))
                canonical_name = normalized(alias_row.get("canonical_skill", ""))
                if alias_name and canonical_name:
                    aliases_by_canonical.setdefault(canonical_name, set()).add(alias_name)
                    alias_canonical[alias_name] = canonical_name

        def name_variants(value):
            key = normalized(value)
            if not key:
                return set()
            canonical = alias_canonical.get(key, key)
            return {key, canonical, *aliases_by_canonical.get(canonical, set())}

        def names_match(left, right):
            left_variants = name_variants(left)
            right_variants = name_variants(right)
            if left_variants & right_variants:
                return True
            return any(min(len(a), len(b)) >= 4 and (a in b or b in a) for a in left_variants for b in right_variants)

        available_skills = {
            variant: float(skill.get("proficiency") or 0)
            for skill in (current_skills or []) if skill.get("skill_name")
            for variant in name_variants(skill.get("skill_name"))
        }
        known_skill_count = sum(float(skill.get("proficiency") or 0) >= 60 for skill in (current_skills or []))
        preferred_difficulty = 0 if known_skill_count < 3 else 1 if known_skill_count < 8 else 2

        exclude_project_ids = {str(project_id).lower() for project_id in (exclude_project_ids or [])}
        recommendations = []

        for _, row in self.projects.iterrows():

            project_id = str(row.get(project_id_column, "")) if project_id_column else ""
            if project_id.lower() in exclude_project_ids:
                continue
            if target_career and career_column:
                if normalized(row.get(career_column, "")) != normalized(target_career):
                    continue
            mapped_skill_ids = [skill.lower() for skill in project_skill_map.get(project_id, [])]
            project_skills = (
                str(row[project_skill_column]).lower()
                if project_skill_column
                else " ".join(mapped_skill_ids)
            )
            searchable = (
                " ".join(str(row.get(column, "")) for column in row.index).lower()
                + " "
                + project_skills
                + " "
                + " ".join(project_skill_name_map.get(project_id, [])).lower()
            )

            matched_skills = []
            project_skill_names = project_skill_name_map.get(project_id, [])
            linked_ids = set(mapped_skill_ids)
            linked_names = {normalized(name): name for name in project_skill_names}
            for skill_id, display_name in missing_id_names.items():
                if skill_id in linked_ids or any(names_match(display_name, project_name) for project_name in project_skill_names):
                    matched_skills.append(display_name)

            # Only use text matching as a fallback for legacy project rows without
            # normalized skill links. New project records always use project_skills.csv.
            if not linked_ids and not linked_names:
                for skill, display_name in missing_names.items():
                    if skill in searchable:
                        matched_skills.append(display_name)

            if not matched_skills:
                continue

            project_links = self.project_skills
            linked_rows = project_links[project_links[project_column].astype(str) == project_id] if project_column else project_links.iloc[0:0]
            all_linked_names = [str(value) for value in linked_rows.get("skill_name", []) if str(value).strip()] if len(linked_rows) else project_skill_names
            required_names = []
            if len(linked_rows):
                if skill_type_column:
                    required_names = linked_rows[linked_rows[skill_type_column].astype(str).str.lower().eq("required")]["skill_name"].astype(str).tolist()
                if not required_names:
                    required_names = all_linked_names
            skills_to_learn = [name for name in all_linked_names if not any(available_skills.get(variant, 0) >= 100 for variant in name_variants(name))]
            prerequisites = [part.strip() for part in str(row.get("prerequisites", "")).split(";") if part.strip()]
            missing_prerequisites = [name for name in prerequisites if not any(available_skills.get(variant, 0) >= 60 for variant in name_variants(name))]

            item = row.to_dict()
            if project_id_column:
                item["project_id"] = str(row.get(project_id_column, ""))
            item["title"] = str(item.get("title") or item.get("project_title") or "Recommended project")
            item["matched_skill_count"] = len(set(matched_skills))
            item["matched_skills"] = ", ".join(sorted(set(matched_skills)))
            item["project_skill_ids"] = ", ".join(sorted(set(mapped_skill_ids)))
            item["skills_required"] = required_names
            item["skills_learned"] = all_linked_names
            item["skills_to_learn"] = skills_to_learn
            item["missing_prerequisites"] = missing_prerequisites
            item["prerequisites_met"] = not missing_prerequisites
            item["recommendation_reason"] = (
                ("Builds skills missing for your target role: " if context == "gap" else "Builds on skills in your profile: ")
                + item["matched_skills"]
            )
            if missing_prerequisites:
                item["recommendation_reason"] += "; review prerequisites first: " + ", ".join(missing_prerequisites[:3])
            recommendations.append(item)

        recommendations.sort(
            key=lambda x: (
                bool(x.get("prerequisites_met")),
                x["matched_skill_count"],
                -len(x.get("missing_prerequisites", [])),
                -abs({"beginner": 0, "intermediate": 1, "advanced": 2}.get(str(x.get("difficulty") or x.get("difficulty_level") or "intermediate").lower(), 1) - preferred_difficulty),
            ),
            reverse=True,
        )

        return recommendations[:limit]

    def _matched_skill_names(
        self,
        row,
        skill_column,
        missing_ids,
        missing_names
    ):

        value = str(row[skill_column]).lower()
        matched = []

        for skill_id in missing_ids:

            if skill_id == value:
                matched.append(str(row[skill_column]))

        for skill_name, display_name in missing_names.items():

            if skill_name in value:
                matched.append(display_name)

        return ", ".join(sorted(set(matched)))
