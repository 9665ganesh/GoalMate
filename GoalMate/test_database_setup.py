"""Focused standard-library tests for GoalMate's PostgreSQL setup."""

import sys
import unittest
import warnings
from pathlib import Path

from sqlalchemy import create_mock_engine, select
from sqlalchemy.exc import OperationalError

GOALMATE_DIR = Path(__file__).resolve().parent
if str(GOALMATE_DIR) not in sys.path:
    sys.path.insert(0, str(GOALMATE_DIR))

import test_database_config  # noqa: E402,F401
import models  # noqa: E402,F401
from database import (  # noqa: E402
    Base,
    DatabaseConnectionError,
    check_database_connection,
    normalize_database_url,
)
from init_postgres import CUSTOM_INDEX_DDL  # noqa: E402


class DatabaseSetupTests(unittest.TestCase):
    def test_standard_postgresql_urls_use_psycopg(self):
        self.assertEqual(
            normalize_database_url("postgresql://user:pass@host/db"),
            "postgresql+psycopg://user:pass@host/db",
        )
        self.assertEqual(
            normalize_database_url("postgres://user:pass@host/db"),
            "postgresql+psycopg://user:pass@host/db",
        )
        self.assertEqual(
            normalize_database_url("postgresql+psycopg://user:pass@host/db"),
            "postgresql+psycopg://user:pass@host/db",
        )

    def test_connection_errors_are_clear_and_redact_url_passwords(self):
        class FailingBind:
            def connect(self):
                raise OperationalError(
                    "SELECT 1", {}, RuntimeError("could not connect to postgresql://alice:secret@db.example/app")
                )

        with self.assertRaises(DatabaseConnectionError) as caught:
            check_database_connection(FailingBind())
        self.assertIn("Database connection failed", str(caught.exception))
        self.assertNotIn("secret", str(caught.exception))
        self.assertIn("alice:***@db.example", str(caught.exception))

    def test_postgresql_ddl_compiles_for_all_models_and_custom_indexes(self):
        statements = []
        mock_engine = None

        def capture(statement, *args, **kwargs):
            statements.append(str(statement.compile(dialect=mock_engine.dialect)))

        mock_engine = create_mock_engine("postgresql+psycopg://", capture)
        Base.metadata.create_all(mock_engine)
        statements.extend(CUSTOM_INDEX_DDL)
        ddl = "\n".join(statements)

        self.assertEqual(len(Base.metadata.tables), 18)
        for table_name in Base.metadata.tables:
            self.assertIn(f"CREATE TABLE {table_name}", ddl)
        for index_sql in CUSTOM_INDEX_DDL:
            self.assertIn(index_sql, ddl)

        for model_table in Base.metadata.tables.values():
            self.assertTrue(
                str(select(model_table).limit(1).compile(dialect=mock_engine.dialect))
            )

        self.assertIn(
            "ALTER TABLE student_recommendations ADD CONSTRAINT "
            "fk_student_recommendations_roadmap_item_id",
            ddl,
        )

    def test_metadata_sort_has_no_foreign_key_cycle_warning(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            ordered_tables = Base.metadata.sorted_tables
        self.assertEqual(len(ordered_tables), len(Base.metadata.tables))
        self.assertFalse(caught, [str(warning.message) for warning in caught])


if __name__ == "__main__":
    unittest.main()
