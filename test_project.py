import unittest
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from backend import database, main
from backend.calculator import calculate


class CalculatorTest(unittest.TestCase):
    def test_priority_and_budget(self):
        lots = [SimpleNamespace(id=1, price=10, items={"a": 1}),
                SimpleNamespace(id=2, price=9, items={"b": 100})]
        goals = {"a": {"target": 1, "priority": 1}, "b": {"target": 100, "priority": 2}}
        self.assertEqual(calculate(lots, 10, goals)["lots"], [1])
        self.assertEqual(calculate(lots, 19, goals)["lots"], [1, 2])
        self.assertEqual(calculate(lots, 8, goals)["lots"], [])
        goals["a"]["priority"] = 2
        self.assertEqual(calculate(lots, 10, goals)["lots"], [2])

    def test_ties_and_surplus(self):
        lots = [SimpleNamespace(id=1, price=5, items={"a": 20}),
                SimpleNamespace(id=2, price=4, items={"a": 1})]
        goals = {"a": {"target": 1, "priority": 1}, "b": {"target": 2, "priority": 1}}
        result = calculate(lots, 5, goals)
        self.assertEqual(result["steps"], [{"priority": 1, "deficit": 2, "plans": 2}])
        self.assertEqual(result["cost"], 4)


class ApiTest(unittest.TestCase):
    def test_workflow(self):
        with TemporaryDirectory() as tmp:
            engine = create_engine(f"sqlite:///{tmp}/test.db")
            with (patch.object(database, "engine", engine), patch.object(main, "engine", engine),
                  TestClient(main.app) as client):
                self.workflow(client)
            engine.dispose()

    def workflow(self, client):
        self.assertEqual(client.get("/").status_code, 200)
        self.assertEqual(client.get("/api/data").status_code, 401)
        for login in ("admin", "user"):
            response = client.post("/api/login", json={"login": login, "password": login+"123"})
            self.assertEqual(response.status_code, 200)
            data = client.get("/api/data").json()
            order = data["orders"][0]
            if login == "admin":
                private = order["id"]
                self.assertEqual(client.post("/api/criteria", json={"name": "Сканеры"}).status_code, 200)
                key = client.get("/api/data").json()["criteria"][-1]["id"]
                client.put(f"/api/criteria/{key}", json={"name": "Сканеры", "active": False}).raise_for_status()
                lot = data["lots"][0]
                client.post("/api/lots", json=lot).raise_for_status()
                added = client.get("/api/data").json()["lots"][-1]["id"]
                client.put(f"/api/lots/{added}", json=lot).raise_for_status()
                client.delete(f"/api/lots/{added}").raise_for_status()
            else:
                self.assertEqual(client.delete("/api/lots/1").status_code, 403)
                self.assertEqual(client.post(f"/api/orders/{private}/calculate").status_code, 404)
                self.assertEqual(client.put(f"/api/orders/{private}", json=order).status_code, 404)
                new = client.post("/api/orders", json=order).json()
                path = f"/api/orders/{new}"
                plan = client.post(path+"/calculate").json()
                self.assertEqual([s["plans"] for s in plan["steps"]], [4, 2, 1])
                self.assertEqual([s["deficit"] for s in plan["steps"]], [0, 0, 2])
                self.assertEqual(plan["cost"], 603000)
                self.assertLessEqual(plan["cost"], order["budget"])
                order["budget"] = 1
                client.put(path, json=order).raise_for_status()
                self.assertEqual(client.post(path+"/calculate").json()["lots"], [])
                client.delete(path).raise_for_status()
                self.assertEqual(client.post(path+"/calculate").status_code, 404)
            client.post("/api/logout")
            self.assertEqual(client.get("/api/data").status_code, 401)
