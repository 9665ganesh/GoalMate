"""Security-focused API tests that always use a private temporary SQLite DB."""

import hashlib
import importlib.util
import json
import re
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

GOALMATE_DIR = Path(__file__).resolve().parents[1]
if str(GOALMATE_DIR) not in sys.path:
    sys.path.insert(0, str(GOALMATE_DIR))

import test_database_config as _test_database_config  # noqa: E402
import database  # noqa: E402
import models  # noqa: E402
import app as goalmate_app  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from fastapi.routing import APIRoute  # noqa: E402
from engine.cv_parser import CVParser  # noqa: E402

_test_directory = _test_database_config.TEST_DATABASE_DIRECTORY


class GoalMateSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        models.Base.metadata.create_all(database.engine)

    @classmethod
    def tearDownClass(cls):
        database.engine.dispose()
        for path in _test_directory.glob("*"):
            path.unlink(missing_ok=True)
        _test_directory.rmdir()

    def setUp(self):
        goalmate_app._login_failures.clear()
        models.Base.metadata.drop_all(database.engine)
        models.Base.metadata.create_all(database.engine)
        self.client = TestClient(goalmate_app.app)
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None, None, None)

    def signup(self, email="test@example.com", password="long-enough-password"):
        return self.client.post("/api/signup", json={
            "name": "Test User", "email": email, "password": password,
            "year": "2", "branch": "Computer Science", "target": "Backend Developer",
        })

    def test_signup_sets_http_only_cookie_and_never_returns_credentials(self):
        response = self.signup()
        self.assertEqual(response.status_code, 200)
        self.assertIn("httponly", response.headers["set-cookie"].lower())
        self.assertIn("samesite=lax", response.headers["set-cookie"].lower())
        self.assertNotIn("token", response.json())
        self.assertNotIn("password", str(response.json()).lower())
        db = database.SessionLocal()
        try:
            user = db.query(models.User).filter_by(email="test@example.com").one()
            self.assertTrue(user.password_hash.startswith("pbkdf2_sha256$600000$"))
            self.assertNotIn("long-enough-password", user.password_hash)
            stored = db.query(models.SessionToken).filter_by(user_id=user.id).one()
            self.assertTrue(stored.token.startswith("sha256$"))
        finally:
            db.close()

    def test_duplicate_signup_is_rejected_case_insensitively(self):
        self.assertEqual(self.signup().status_code, 200)
        duplicate = self.signup(email=" TEST@example.com ")
        self.assertEqual(duplicate.status_code, 409)

    def test_login_and_invalid_login(self):
        self.signup()
        response = self.client.post("/api/login", json={"email": "TEST@example.com", "password": "long-enough-password"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("goalmate_session=", response.headers["set-cookie"])
        self.assertNotIn("token", response.json())
        bad = self.client.post("/api/login", json={"email": "test@example.com", "password": "wrong-password"})
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(bad.json()["detail"], "Invalid email or password")

    def test_legacy_password_hash_verifies_and_upgrades_after_login(self):
        self.signup()
        password = "long-enough-password"
        salt = "legacy-test-salt"
        old_key = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000)
        db = database.SessionLocal()
        try:
            user = db.query(models.User).filter_by(email="test@example.com").one()
            user.password_hash = f"{salt}${old_key.hex()}"
            db.commit()
        finally:
            db.close()
        self.client.cookies.clear()
        response = self.client.post("/api/login", json={"email": "test@example.com", "password": password})
        self.assertEqual(response.status_code, 200)
        db = database.SessionLocal()
        try:
            upgraded_hash = db.query(models.User).filter_by(email="test@example.com").one().password_hash
            self.assertTrue(upgraded_hash.startswith("pbkdf2_sha256$600000$"))
        finally:
            db.close()

    def test_password_validation(self):
        response = self.signup(password="short")
        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.signup(email="not-an-email").status_code, 422)

    def test_login_rate_limit(self):
        for _ in range(goalmate_app.LOGIN_RATE_MAX_FAILURES):
            response = self.client.post("/api/login", json={"email": "missing@example.com", "password": "wrong-password"})
            self.assertEqual(response.status_code, 400)
        limited = self.client.post("/api/login", json={"email": "missing@example.com", "password": "wrong-password"})
        self.assertEqual(limited.status_code, 429)

    def test_logout_revokes_session(self):
        self.assertEqual(self.signup().status_code, 200)
        self.assertEqual(self.client.get("/api/me").status_code, 200)
        response = self.client.post("/api/logout")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get("/api/me").status_code, 401)

    def test_expired_session_is_rejected(self):
        self.assertEqual(self.signup().status_code, 200)
        db = database.SessionLocal()
        try:
            row = db.query(models.SessionToken).one()
            row.expires_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(seconds=1)
            db.commit()
        finally:
            db.close()
        self.assertEqual(self.client.get("/api/me").status_code, 401)

    def test_legacy_raw_session_is_upgraded_without_invalidating_it(self):
        registration = self.signup()
        user_id = registration.json()["user"]["id"]
        db = database.SessionLocal()
        try:
            session = db.query(models.SessionToken).filter_by(user_id=user_id).one()
            raw_token = "legacy-high-entropy-token"
            session.token = raw_token
            db.commit()
        finally:
            db.close()
        self.client.cookies.clear()
        response = self.client.get("/api/me", headers={"Authorization": f"Bearer {raw_token}"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("goalmate_session=", response.headers.get("set-cookie", ""))
        db = database.SessionLocal()
        try:
            stored = db.query(models.SessionToken).filter_by(user_id=user_id).one()
            self.assertEqual(stored.token, goalmate_app._token_digest(raw_token))
        finally:
            db.close()
        self.assertEqual(self.client.get("/api/me").status_code, 200)

    def test_private_legacy_routes_require_auth_and_prevent_cross_user_access(self):
        private_routes = [
            ("GET", "/api/dashboard/1"),
            ("GET", "/api/profile/1"),
            ("PUT", "/api/profile/1/skills"),
            ("GET", "/api/projects/1"),
        ]
        for method, path in private_routes:
            response = self.client.request(method, path, json={"skills": []} if method == "PUT" else None)
            self.assertEqual(response.status_code, 401, path)

        self.signup(email="owner@example.com")
        owner_id = self.client.get("/api/me").json()["id"]
        other_client = TestClient(goalmate_app.app)
        try:
            other = other_client.post("/api/signup", json={
                "name": "Other User", "email": "other@example.com", "password": "long-enough-password",
                "year": "2", "branch": "Computer Science", "target": "Backend Developer",
            })
        finally:
            other_client.close()
        other_id = other.json()["user"]["id"]
        self.assertNotEqual(owner_id, other_id)
        self.assertEqual(self.client.get(f"/api/dashboard/{other_id}").status_code, 404)
        self.assertEqual(self.client.get(f"/api/profile/{other_id}").status_code, 404)
        self.assertEqual(self.client.put(f"/api/profile/{other_id}/skills", json={"skills": []}).status_code, 404)
        self.assertEqual(self.client.get(f"/api/projects/{other_id}").status_code, 404)

        db = database.SessionLocal()
        try:
            other_project = models.UserProject(
                user_id=other_id, title="Private project", start_date="2026-01-01",
            )
            db.add(models.UserSkill(user_id=other_id, skill_name="Private skill", proficiency=75))
            db.add(other_project)
            db.commit()
            other_project_id = other_project.id
        finally:
            db.close()

        # The /api/me APIs ignore client-supplied IDs and bind all writes to A's session.
        self.assertEqual(self.client.put("/api/me/profile", json={
            "name": "Owner renamed", "user_id": other_id,
        }).status_code, 200)
        self.assertEqual(self.client.put("/api/me/skills", json={
            "user_id": other_id, "skills": [{"name": "Owner skill", "proficiency": 30}],
        }).status_code, 200)
        self.assertEqual(self.client.get("/api/me/user-projects").json().get("projects"), [])
        self.assertEqual(self.client.get(f"/api/me/user-projects/{other_project_id}").status_code, 404)
        self.assertEqual(self.client.patch(f"/api/me/user-projects/{other_project_id}", json={"title": "Changed"}).status_code, 404)
        self.assertEqual(self.client.delete(f"/api/me/user-projects/{other_project_id}").status_code, 404)

        db = database.SessionLocal()
        try:
            other_user = db.query(models.User).filter_by(id=other_id).one()
            self.assertEqual(other_user.name, "Other User")
            other_skills = db.query(models.UserSkill).filter_by(user_id=other_id).all()
            self.assertEqual([(skill.skill_name, skill.proficiency) for skill in other_skills], [("Private skill", 75)])
            self.assertEqual(db.query(models.UserProject).filter_by(id=other_project_id).one().title, "Private project")
        finally:
            db.close()

    def test_authenticated_user_can_access_own_user_id_routes(self):
        self.signup()
        user_id = self.client.get("/api/me").json()["id"]
        self.assertEqual(self.client.get(f"/api/dashboard/{user_id}").status_code, 200)
        self.assertEqual(self.client.get(f"/api/profile/{user_id}").status_code, 200)
        self.assertEqual(self.client.put(
            f"/api/profile/{user_id}/skills",
            json={"skills": [{"name": "Python", "proficiency": 60}]},
        ).status_code, 200)
        self.assertEqual(self.client.get(f"/api/projects/{user_id}").status_code, 200)

    def test_all_me_routes_require_authenticated_user_dependency(self):
        protected = [route for route in goalmate_app.app.routes
                     if isinstance(route, APIRoute) and route.path.startswith("/api/me")]
        self.assertGreater(len(protected), 20)
        for route in protected:
            calls = {dependency.call for dependency in route.dependant.dependencies}
            self.assertIn(goalmate_app.current_user, calls, route.path)

    def test_upload_size_limit_returns_413_and_cleans_temporary_file(self):
        created_paths = []
        original_mkstemp = goalmate_app.tempfile.mkstemp

        def tracked_mkstemp(*args, **kwargs):
            fd, path = original_mkstemp(*args, **kwargs)
            created_paths.append(path)
            return fd, path

        with patch.object(goalmate_app.tempfile, "mkstemp", side_effect=tracked_mkstemp):
            response = self.client.post(
                "/api/analyze_cv",
                data={"target_career": "Backend Developer"},
                files={"file": ("large.txt", b"x" * (goalmate_app.MAX_UPLOAD_BYTES + 1), "text/plain")},
            )
        self.assertEqual(response.status_code, 413)
        self.assertTrue(response.json()["detail"].startswith("File is too large"))
        self.assertTrue(created_paths)
        self.assertTrue(all(not Path(path).exists() for path in created_paths))

    def test_upload_below_limit_is_analyzed_and_temp_file_is_cleaned(self):
        created_paths = []
        original_mkstemp = goalmate_app.tempfile.mkstemp

        def tracked_mkstemp(*args, **kwargs):
            fd, path = original_mkstemp(*args, **kwargs)
            created_paths.append(path)
            return fd, path

        def analyze(path, target):
            self.assertEqual(Path(path).stat().st_size, goalmate_app.MAX_UPLOAD_BYTES - 1)
            self.assertEqual(target, "Backend Developer")
            return {"extracted_skills": []}

        with patch.object(goalmate_app.tempfile, "mkstemp", side_effect=tracked_mkstemp), \
                patch.object(goalmate_app.goalmate_engine, "analyze_cv", side_effect=analyze):
            response = self.client.post(
                "/api/analyze_cv",
                data={"target_career": "Backend Developer"},
                files={"file": ("resume.txt", b"x" * (goalmate_app.MAX_UPLOAD_BYTES - 1), "text/plain")},
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"extracted_skills": []})
        self.assertTrue(created_paths)
        self.assertTrue(all(not Path(path).exists() for path in created_paths))

    def test_valid_cv_text_upload_runs_real_analysis(self):
        response = self.client.post(
            "/api/analyze_cv",
            data={"target_career": "Backend Developer"},
            files={
                "file": (
                    "resume.txt",
                    b"Backend developer with Python, FastAPI, SQLAlchemy, PostgreSQL, REST API and Git experience.",
                    "text/plain",
                )
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIsInstance(response.json(), dict)

    def test_upload_errors_do_not_expose_internal_details(self):
        created_paths = []
        original_mkstemp = goalmate_app.tempfile.mkstemp

        def tracked_mkstemp(*args, **kwargs):
            fd, path = original_mkstemp(*args, **kwargs)
            created_paths.append(path)
            return fd, path

        with patch.object(goalmate_app.tempfile, "mkstemp", side_effect=tracked_mkstemp), \
                patch.object(goalmate_app.goalmate_engine, "analyze_cv", side_effect=RuntimeError("internal test marker")):
            response = self.client.post(
                "/api/analyze_cv",
                data={"target_career": "Backend Developer"},
                files={"file": ("resume.txt", b"Resume text", "text/plain")},
            )
        self.assertEqual(response.status_code, 500)
        self.assertNotIn("internal test marker", response.text)
        self.assertEqual(response.json()["detail"], "Could not analyze this file. Please check the file and try again.")
        self.assertTrue(created_paths)
        self.assertTrue(all(not Path(path).exists() for path in created_paths))

    def test_pdf_parser_uses_pypdf_fallback(self):
        pdf_path = _test_directory / "fallback.pdf"
        from engine import cv_parser
        document = cv_parser.fitz.open()
        page = document.new_page()
        page.insert_text((72, 72), "fallback text")
        document.save(str(pdf_path))
        document.close()
        with patch.object(cv_parser.fitz, "open", side_effect=RuntimeError("primary parser unavailable")):
            self.assertIn("fallback text", CVParser().extract_text(pdf_path))
        pdf_path.unlink(missing_ok=True)

    def test_frontend_uses_cookie_and_does_not_persist_passwords_or_tokens(self):
        source = (Path(__file__).resolve().parents[2] / "site" / "script.js").read_text(encoding="utf-8")
        save_function = re.search(r"function saveUserState\(\) \{(?P<body>.*?)\n\}", source, re.S).group("body")
        restore_function = re.search(r"async function checkSavedUser\(\) \{(?P<body>.*?)\n\}", source, re.S).group("body")
        self.assertIn("const { password, token, ...safeState }", save_function)
        self.assertIn("JSON.stringify(safeState)", save_function)
        self.assertNotIn("JSON.stringify(state)", source)
        self.assertIn('credentials: "same-origin"', source)
        self.assertIn('fetch(API_BASE_URL + "/api/me"', restore_function)
        self.assertLess(restore_function.index("if (!response.ok)"), restore_function.index("openDashboard()"))
        self.assertIn('localStorage.removeItem(STORAGE_KEY)', restore_function)
        self.assertIn('fetch(API_BASE_URL + "/api/logout"', source)
        api_me_function = re.search(r"async function apiMe\(path, options = \{\}\) \{(?P<body>.*?)\n\}", source, re.S).group("body")
        self.assertIn("response.status === 401", api_me_function)
        self.assertIn("clearLocalSession()", api_me_function)
        self.assertIn("allow_origins=sorted(_configured_origins)", Path(__file__).resolve().parents[1].joinpath("app.py").read_text(encoding="utf-8"))

    def test_cookie_session_survives_refresh_request_and_https_sets_secure(self):
        self.signup()
        self.assertEqual(self.client.get("/api/me").status_code, 200)
        refreshed = self.client.get("/")
        self.assertEqual(refreshed.status_code, 200)
        self.assertEqual(self.client.get("/api/me").status_code, 200)

        secure_client = TestClient(goalmate_app.app, base_url="https://testserver")
        try:
            response = secure_client.post("/api/signup", json={
                "name": "Secure User", "email": "secure@example.com", "password": "long-enough-password",
                "year": "2", "branch": "Computer Science", "target": "Backend Developer",
            })
            cookie = response.headers["set-cookie"].lower()
            self.assertIn("secure", cookie)
            self.assertIn("httponly", cookie)
            self.assertIn("samesite=lax", cookie)
        finally:
            secure_client.close()

    def test_health_api_uses_isolated_database(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_root_vercel_wrapper_serves_backend_and_static_frontend(self):
        project_root = Path(__file__).resolve().parents[2]
        wrapper_path = project_root / "app.py"
        spec = importlib.util.spec_from_file_location("goalmate_vercel_entry_test", wrapper_path)
        self.assertIsNotNone(spec)
        wrapper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(wrapper)
        with TestClient(wrapper.app) as wrapper_client:
            self.assertEqual(wrapper_client.get("/api/health").status_code, 200)
            root_response = wrapper_client.get("/")
            self.assertEqual(root_response.status_code, 200)
            expected_index = (project_root / "site" / "index.html").read_text(encoding="utf-8")
            self.assertEqual(root_response.text.replace("\r\n", "\n"), expected_index)

    def test_frontend_resolution_prefers_vercel_project_root(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_root = Path(temp_dir)
            project_site = project_root / "site"
            project_site.mkdir()
            local_site = project_root / "GoalMate" / "site"
            local_site.mkdir(parents=True)

            resolved = goalmate_app.resolve_frontend_dir(
                cwd=project_root,
                module_file=project_root / "GoalMate" / "app.py",
                vercel=True,
            )

            self.assertEqual(resolved, project_site)

    def test_frontend_resolution_uses_module_relative_local_fallback(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_root = Path(temp_dir)
            local_site = project_root / "site"
            local_site.mkdir()
            module_file = project_root / "GoalMate" / "app.py"

            resolved = goalmate_app.resolve_frontend_dir(
                cwd=project_root / "GoalMate",
                module_file=module_file,
                vercel=False,
            )

            self.assertEqual(resolved, local_site)

    def test_missing_frontend_raises_clear_vercel_startup_error(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_root = Path(temp_dir)
            module_file = project_root / "GoalMate" / "app.py"

            message = "Required frontend directory is missing from the Vercel deployment"
            with self.assertRaisesRegex(RuntimeError, message) as error:
                goalmate_app.resolve_frontend_dir(
                    cwd=project_root,
                    module_file=module_file,
                    vercel=True,
                )

            self.assertIn(str(project_root / "site"), str(error.exception))

    def test_vercel_function_config_matches_entrypoint_and_frontend(self):
        project_root = Path(__file__).resolve().parents[2]
        config = json.loads((project_root / "vercel.json").read_text(encoding="utf-8"))

        self.assertIn("app.py", config["functions"])
        self.assertEqual(config["functions"]["app.py"]["includeFiles"], "site/**")
        self.assertTrue((project_root / "app.py").is_file())
        self.assertTrue((project_root / "site").is_dir())

    def test_cookie_authenticated_write_rejects_untrusted_origin(self):
        self.signup()
        response = self.client.post("/api/logout", headers={"Origin": "https://attacker.example"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.get("/api/me").status_code, 200)

    def test_database_dependency_closes_sessions(self):
        class FakeSession:
            closed = False

            def close(self):
                self.closed = True

        fake = FakeSession()
        with patch.object(database, "SessionLocal", return_value=fake):
            dependency = database.get_db()
            self.assertIs(next(dependency), fake)
            with self.assertRaises(StopIteration):
                next(dependency)
        self.assertTrue(fake.closed)


if __name__ == "__main__":
    unittest.main()
