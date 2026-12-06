import tempfile
import unittest
from pathlib import Path

from eduquality import create_app


class ApplicationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.app = create_app({"INSTANCE_DIR": Path(cls.temp.name), "TESTING": True, "DEMO_MODE": True})
        cls.services = cls.app.extensions["eduquality_services"]
        cls.db = cls.app.extensions["eduquality_db"]

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def login(self, username="analyst", password="AnalystDemo2026!"):
        client = self.app.test_client()
        client.get("/login")
        token = self.token(client)
        response = client.post("/login", data={"username": username, "password": password, "csrf_token": token})
        self.assertEqual(response.status_code, 302)
        return client

    @staticmethod
    def token(client):
        with client.session_transaction() as session:
            return session["csrf_token"]
