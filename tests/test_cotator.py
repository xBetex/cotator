"""Testa o Cotator contra um Mercado Livre falso, por HTTP de verdade."""

import base64
import hashlib
import http.client
import json
import tempfile
import threading
import time
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from cotator.config import Config
from cotator.server import App, make_server


class FakeML(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def body(self):
        return self.rfile.read(int(self.headers.get("Content-Length") or 0))

    def do_POST(self):
        fake = self.server
        form = dict(urllib.parse.parse_qsl(self.body().decode()))
        fake.token_requests.append(form)
        if form["grant_type"] == "refresh_token" and form["refresh_token"] != fake.refresh:
            return self.reply(400, {"error": "invalid_grant"})
        fake.serial += 1
        fake.access, fake.refresh = f"access-{fake.serial}", f"refresh-{fake.serial}"
        self.reply(200, {"access_token": fake.access, "refresh_token": fake.refresh,
                         "expires_in": 21600})

    def authorized(self):
        if self.headers.get("Authorization") == f"Bearer {self.server.access}":
            return True
        self.reply(401, {"message": "invalid token"})

    def do_GET(self):
        if not self.authorized():
            return
        fake, url = self.server, urllib.parse.urlsplit(self.path)
        query = dict(urllib.parse.parse_qsl(url.query))
        parts = url.path.strip("/").split("/")
        if url.path == "/users/me":
            self.reply(200, {"id": 7})
        elif url.path == "/users/7/items/search":
            ids = list(fake.items)
            start = int(query.get("scroll_id", 0))
            self.reply(200, {"results": ids[start:start + 2], "scroll_id": str(start + 2)})
        elif url.path == "/items":
            self.reply(200, [{"code": 200, "body": fake.items[i]}
                             for i in query["ids"].split(",")])
        elif parts[-1] == "prices":
            price = fake.items[parts[1]]["price"]
            self.reply(200, {"prices": [{"type": "promotion", "amount": 1},
                                        {"type": "standard", "amount": price}]})
        elif parts[-1] == "price_to_win":
            self.reply(200, {"status": "competing", "price_to_win": 90})
        else:
            self.reply(200, fake.items[parts[1]])

    def do_PUT(self):
        body = json.loads(self.body())
        if not self.authorized():
            return
        fake = self.server
        fake.puts.append(body)
        changes = dict(body)
        if fake.ignore_price:
            changes.pop("price", None)
        fake.items[self.path.split("/")[-1]].update(changes)
        self.reply(200, {})


def listing(item_id, **extra):
    return {"id": item_id, "title": f"Item {item_id}", "price": 100,
            "available_quantity": 5, "status": "active",
            "permalink": "https://example.com", "variations": [],
            "catalog_listing": False, **extra}


class CotatorTest(unittest.TestCase):
    def setUp(self):
        self.fake = ThreadingHTTPServer(("127.0.0.1", 0), FakeML)
        self.fake.items = {i["id"]: i for i in (
            listing("MLB1", catalog_listing=True), listing("MLB2"),
            listing("MLB3", variations=[{"id": 1}]))}
        self.fake.serial, self.fake.access, self.fake.refresh = 0, "", ""
        self.fake.token_requests, self.fake.puts = [], []
        self.fake.ignore_price = False
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.app = App(Config(
            client_id="id", client_secret="secret", data_dir=Path(folder.name), port=0,
            api_url=f"http://127.0.0.1:{self.fake.server_address[1]}"))
        self.server = make_server(self.app)
        for server in (self.fake, self.server):
            threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
        self.port = self.server.server_address[1]

    def http(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        if headers is None:
            headers = {"X-Cotator": "1"}
        connection.request(method, path, None if body is None else json.dumps(body), headers)
        response = connection.getresponse()
        data = response.read()
        connection.close()
        return response, data

    def post(self, path, body=None, expect=200):
        response, data = self.http("POST", path, body or {})
        self.assertEqual(response.status, expect, data)
        return json.loads(data)

    def connect(self):
        response, _ = self.http("GET", "/login")
        query = dict(urllib.parse.parse_qsl(
            urllib.parse.urlsplit(response.getheader("Location")).query))
        response, data = self.http("GET", f"/callback?code=abc&state={query['state']}")
        self.assertEqual(response.status, 302, data)
        return query

    def item(self, state, item_id="MLB1"):
        return next(i for i in state["items"] if i["id"] == item_id)

    def test_login_uses_pkce_and_single_use_state(self):
        query = self.connect()
        verifier = self.fake.token_requests[0]["code_verifier"]
        expected = base64.urlsafe_b64encode(
            hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        self.assertEqual(query["code_challenge"], expected)
        self.assertEqual(query["code_challenge_method"], "S256")
        response, _ = self.http("GET", f"/callback?code=abc&state={query['state']}")
        self.assertEqual(response.status, 502)
        response, _ = self.http("GET", "/callback?code=abc&state=outro")
        self.assertEqual(response.status, 502)
        self.assertEqual(len(self.fake.token_requests), 1)

    def test_sync_reads_all_pages_and_competition(self):
        self.connect()
        state = self.post("/api/sync")
        self.assertEqual(len(state["items"]), 3)
        item = self.item(state)
        self.assertEqual(item["price"], 100)
        self.assertEqual(item["competition"], {"status": "competing", "price_to_win": 90})
        self.assertEqual(len(item["history"]), 1)

    def test_update_price_stock_and_status(self):
        self.connect()
        self.post("/api/sync")
        state = self.post("/api/items/MLB1", {"price": 95.5, "stock": 3})
        self.assertEqual(self.fake.puts, [{"price": 95.5, "available_quantity": 3}])
        self.assertEqual(self.item(state)["price"], 95.5)
        self.assertEqual(self.item(state)["history"][-1][1], 95.5)
        self.assertNotIn("warning", state)
        state = self.post("/api/items/MLB1", {"status": "paused"})
        self.assertEqual(self.item(state)["status"], "paused")

    def test_warns_when_price_is_ignored(self):
        self.connect()
        self.post("/api/sync")
        self.fake.ignore_price = True
        state = self.post("/api/items/MLB1", {"price": 80})
        self.assertIn("warning", state)
        self.assertEqual(self.item(state)["price"], 100)

    def test_rejects_unsafe_changes(self):
        self.connect()
        self.post("/api/sync")
        self.post("/api/items/MLB1/minimum", {"min_price": 90})
        for item_id, body in (
                ("MLB1", {"price": 89}), ("MLB1", {"price": -1}), ("MLB1", {"price": "10"}),
                ("MLB1", {"stock": 1.5}), ("MLB1", {"status": "closed"}), ("MLB1", {}),
                ("MLB3", {"price": 120}), ("MLB999", {"price": 120})):
            self.post(f"/api/items/{item_id}", body, expect=400)
        self.assertEqual(self.fake.puts, [])
        state = self.post("/api/items/MLB1/minimum", {"min_price": None})
        self.assertIsNone(self.item(state)["min_price"])

    def test_refreshes_expired_and_rejected_tokens(self):
        self.connect()
        token = json.loads(self.app.client.token_file.read_text())
        token["expires_at"] = time.time() - 1
        self.app.client.token_file.write_text(json.dumps(token))
        self.post("/api/sync")
        self.assertEqual(self.fake.serial, 2)
        self.fake.access = "revogado"
        self.post("/api/sync")
        self.assertEqual(self.fake.serial, 3)

    def test_failed_sync_keeps_data(self):
        self.connect()
        self.post("/api/sync")
        self.fake.access = self.fake.refresh = "revogado"
        self.post("/api/sync", expect=502)
        self.assertEqual(len(self.app.store.all()), 3)

    def test_blocks_foreign_requests(self):
        response, _ = self.http("POST", "/api/sync", {}, headers={})
        self.assertEqual(response.status, 403)
        response, _ = self.http("GET", "/api/state", headers={"Host": "evil.example"})
        self.assertEqual(response.status, 403)
        for path in ("/data/tokens.json", "/../.env", "/callback.html"):
            self.assertEqual(self.http("GET", path)[0].status, 404)

    def test_disconnect_erases_local_data(self):
        self.connect()
        self.post("/api/sync")
        state = self.post("/api/disconnect")
        self.assertEqual((state["connected"], state["items"]), (False, []))
        self.assertFalse(self.app.client.token_file.exists())

    def test_page_is_served_in_local_mode(self):
        page = self.http("GET", "/")[1]
        self.assertIn(b'data-mode="local"', page)
        self.assertNotIn(b'data-mode="demo"', page)


if __name__ == "__main__":
    unittest.main()
