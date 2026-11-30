import pandas as pd
import re


class SkillExtractor:
    LOW_SIGNAL_SHORT_TERMS = {"c", "cv", "go", "r", "sh"}

    def __init__(self, skills_file, aliases_file=None):
        self.skills = pd.read_csv(skills_file)
        self.aliases_file = aliases_file

        self.skill_id_column = self._find_column(
            ["skill_id", "id", "skillId", "Skill_ID"]
        )

        self.skill_name_column = self._find_column(
            ["skill_name", "name", "skill", "Skill_Name"]
        )

        if self.skill_name_column is None:
            raise ValueError(
                "Could not find skill name column in GoalMate_skills.csv"
            )

        self.skill_aliases = self._create_aliases()

        # Prepare skill names
        self.skill_records = []
        self.skill_names_by_id = {}

        for _, row in self.skills.iterrows():

            skill_name = str(
                row[self.skill_name_column]
            ).strip()

            if not skill_name or skill_name.lower() == "nan":
                continue

            if self.skill_id_column:
                skill_id = str(
                    row[self.skill_id_column]
                ).strip()
            else:
                skill_id = skill_name

            self.skill_records.append({
                "skill_id": skill_id,
                "skill_name": skill_name,
                "terms": set()
            })
            self.skill_names_by_id[skill_id.lower()] = skill_name

        self.skill_records_by_name = {
            record["skill_name"].strip().lower(): record
            for record in self.skill_records
        }
        self.skill_records_by_id = {
            record["skill_id"].strip().lower(): record
            for record in self.skill_records
        }

        for record in self.skill_records:
            self._add_search_term(record, record["skill_name"])
            pieces = [piece.strip() for piece in re.split(r"[/,|]", record["skill_name"]) if piece.strip()]
            for piece in pieces:
                self._add_search_term(record, piece)

        for alias, canonical in self.skill_aliases.items():
            record = self.skill_records_by_name.get(canonical.lower()) or self.skill_records_by_id.get(canonical.lower())
            if record:
                self._add_search_term(record, alias)

    def _find_column(self, possible_columns):

        for column in possible_columns:
            if column in self.skills.columns:
                return column

        # Case-insensitive search
        for column in self.skills.columns:
            for possible in possible_columns:
                if column.lower() == possible.lower():
                    return column

        return None

    def _create_aliases(self):

        aliases = {}

        if self.aliases_file:
            try:
                alias_rows = pd.read_csv(self.aliases_file)
                alias_col = next((c for c in ["alias", "Alias"] if c in alias_rows.columns), None)
                skill_id_col = next((c for c in ["skill_id", "Skill_ID", "skillId"] if c in alias_rows.columns), None)
                canonical_col = next((c for c in ["canonical_skill", "skill_name", "name"] if c in alias_rows.columns), None)
                if alias_col and (canonical_col or skill_id_col):
                    for _, row in alias_rows.iterrows():
                        alias = str(row[alias_col]).strip().lower()
                        canonical = ""
                        if canonical_col:
                            canonical = str(row[canonical_col]).strip().lower()
                        if (not canonical or canonical == "nan") and skill_id_col:
                            canonical = str(row[skill_id_col]).strip().lower()
                        if alias and canonical and alias != "nan" and canonical != "nan":
                            aliases[alias] = canonical
            except Exception:
                pass

        return aliases

    def _normalize_text(self, text):
        if not text:
            return ""
        text = text.replace("\xa0", " ").replace("\r", " ").replace("\n", " ")
        text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", text)
        text = text.lower()
        text = re.sub(r"(?<![a-z0-9])\.|\.(?![a-z0-9])", " ", text)
        text = re.sub(r"[/_,;:()\[\]{}'\"`!?*•|]", " ", text)
        text = re.sub(r"\s+", " ", text)
        return text.strip()

    def _add_search_term(self, record, term):
        if not term:
            return
        term_str = str(term).strip()
        normalized = self._normalize_text(term_str)
        if self._is_searchable_term(normalized):
            record["terms"].add(normalized)

    def _is_searchable_term(self, normalized):
        if not normalized or normalized == "nan":
            return False
        compact = re.sub(r"[^a-z0-9]", "", normalized)
        if compact in self.LOW_SIGNAL_SHORT_TERMS:
            return False
        return len(compact) >= 2

    def extract_skills(self, text):
        if not text:
            return []

        normalized_text = self._normalize_text(text)

        found_skills = []

        for skill in self.skill_records:

            matched = False
            for term in skill["terms"]:
                pattern = r"(?<![a-z0-9+#.])" + re.escape(term) + r"(?![a-z0-9+#.])"
                if re.search(pattern, normalized_text):
                    matched = True
                    break

            if matched:
                found_skills.append({
                    "skill_id": skill["skill_id"],
                    "skill_name": skill["skill_name"]
                })

        return found_skills
