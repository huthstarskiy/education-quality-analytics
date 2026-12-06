"""Сценарии работы пользователей и ограничения доступа."""

import io

from tests.common import ApplicationTest


class WebTest(ApplicationTest):
    def test_pages_render(self):
        client = self.login("admin", "AdminDemo2026!")
        routes = ["/", "/branches", "/branch/1943", "/indicators", "/compare", "/directory",
                  "/forecast", "/forecast/history", "/models", "/models/model1", "/lab", "/datasets", "/evaluation",
                  "/reports", "/profile", "/workspace", "/feedback", "/admin", "/help"]
        for path in routes:
            with self.subTest(path=path):
                response = client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertIn(b"EduQuality", response.data)

    def test_unknown_filter_returns_validation_error(self):
        client = self.login()
        self.assertEqual(client.get("/compare?metric=invalid").status_code, 400)
        self.assertEqual(client.get("/forecast?year=1900").status_code, 400)

    def test_anonymous_redirect(self):
        response = self.app.test_client().get("/forecast")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.location)

    def test_viewer_restricted(self):
        client = self.login("viewer", "ViewerDemo2026!")
        self.assertEqual(client.get("/lab").status_code, 403)
        self.assertEqual(client.get("/admin").status_code, 403)
        self.assertEqual(client.post("/forecast/save", data={"csrf_token": self.token(client)}).status_code, 403)
        self.assertEqual(client.get("/export/forecast/csv").status_code, 200)

    def test_csrf_required_for_post(self):
        client = self.login()
        self.assertEqual(client.post("/forecast/save", data={"year": 2025}).status_code, 400)

    def test_forecast_runs_persist(self):
        client = self.login()
        response = client.post("/forecast/save", data={"csrf_token": self.token(client), "year": 2025,
                                                        "model": "model1", "scope": "university"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(client.get(response.location).status_code, 200)
        runs = self.services["forecast"].history()
        self.assertEqual(runs[0]["count"], 6)
        self.assertEqual(runs[0]["risk_count"], 3)
        viewer = self.login("viewer", "ViewerDemo2026!")
        self.assertEqual(viewer.get(response.location).status_code, 400)

    def test_import_actual_dataset(self):
        client = self.login()
        row = self.services["datasets"].get("experiment")
        content = self.services["datasets"].path(row).read_bytes()
        response = client.post("/datasets/import", data={"csrf_token": self.token(client), "name": "Контрольный импорт",
                                                        "method": "file", "datafile": (io.BytesIO(content), "model_data.csv.gz")})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(client.get(response.location).status_code, 200)
        self.assertEqual(self.services["datasets"].list()[1]["row_count"], 10764)

    def test_model_file_round_trip(self):
        client = self.login()
        file_response = client.get("/models/model1/download")
        self.assertEqual(file_response.status_code, 200)
        response = client.post("/models/check", data={"csrf_token": self.token(client),
                                                     "model_file": (io.BytesIO(file_response.data), "model1.joblib")})
        self.assertEqual(response.status_code, 302)
        self.assertIn("model1", response.location)

    def test_feedback_and_admin_reply(self):
        client = self.login("viewer", "ViewerDemo2026!")
        response = client.post("/feedback", data={"csrf_token": self.token(client), "subject": "Показатели приема",
                                                  "message": "Проверить отображение показателя среднего балла."})
        self.assertEqual(response.status_code, 302)
        message = self.db.one("SELECT * FROM feedback ORDER BY id DESC LIMIT 1")
        admin = self.login("admin", "AdminDemo2026!")
        result = admin.post(f"/admin/feedback/{message['id']}/reply", data={"csrf_token": self.token(admin), "reply": "Показатель проверен."})
        self.assertEqual(result.status_code, 302)
        self.assertIn("Показатель проверен.".encode(), client.get("/feedback").data)

    def test_admin_create_and_disable(self):
        client = self.login("admin", "AdminDemo2026!")
        response = client.post("/admin/users", data={"csrf_token": self.token(client), "username": "reviewer_test",
                                                     "display_name": "Проверяющий", "password": "Reviewer123!", "role": "viewer"})
        self.assertEqual(response.status_code, 302)
        row = self.db.one("SELECT * FROM users WHERE username='reviewer_test'")
        self.assertNotEqual(row["password_hash"], "Reviewer123!")
        self.assertEqual(client.post(f"/admin/users/{row['id']}/toggle", data={"csrf_token": self.token(client)}).status_code, 302)
        self.assertEqual(self.db.scalar("SELECT active FROM users WHERE id=?", (row["id"],)), 0)

    def test_evaluation_saved_and_exported(self):
        client = self.login()
        response = client.post("/evaluation/save", data={"csrf_token": self.token(client), "model": "model1", "dataset": "experiment", "first_year": 2024, "last_year": 2025})
        self.assertEqual(response.status_code, 302)
        run = self.services["evaluation"].history()[0]
        self.assertEqual(run["metrics"]["matrix"], [[801, 158], [238, 855]])
        self.assertEqual(client.get(response.location).status_code, 200)
        self.assertEqual(client.get(f"/export/evaluation/xlsx?run={run['id']}").status_code, 200)
