"""Servidor local. Atende somente este computador (127.0.0.1)."""

import json
import math
import re
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .config import ROOT
from .ml import Client, MLError
from .store import Store

STATIC = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
}


class BadRequest(Exception):
    pass


def number(value, label, minimum):
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not math.isfinite(value) or value < minimum:
        raise BadRequest(f"{label} inválido.")
    return value


class App:
    def __init__(self, config):
        self.config = config
        self.client = Client(config)
        self.store = Store(config.data_dir / "cotator.db")

    def state(self):
        return {"configured": self.config.configured,
                "connected": self.client.connected,
                "items": self.store.all()}

    def sync(self):
        user = self.client.me()
        # Busca tudo antes de gravar: uma falha no meio não apaga o que já havia.
        self.store.replace_all(list(self.client.items(self.client.item_ids(user["id"]))))
        return self.state()

    def set_minimum(self, item_id, body):
        self._own(item_id)
        price = body.get("min_price")
        self.store.set_minimum(
            item_id, None if price is None else number(price, "Preço mínimo", 0.01))
        return self.state()

    def _own(self, item_id):
        item = self.store.get(item_id)
        if not item:
            raise BadRequest("Anúncio não encontrado. Sincronize primeiro.")
        return item

    def update(self, item_id, body):
        item = self._own(item_id)
        changes = {}
        if "price" in body:
            changes["price"] = number(body["price"], "Preço", 0.01)
        if "stock" in body:
            stock = number(body["stock"], "Estoque", 0)
            if stock != int(stock):
                raise BadRequest("Estoque inválido.")
            changes["available_quantity"] = int(stock)
        if "status" in body:
            if body["status"] not in ("active", "paused"):
                raise BadRequest("Situação inválida.")
            changes["status"] = body["status"]
        if not changes:
            raise BadRequest("Nada para alterar.")
        if item["has_variations"] and changes.keys() - {"status"}:
            raise BadRequest("Anúncios com variações devem ser editados no Mercado Livre.")
        if item["min_price"] and changes.get("price", item["min_price"]) < item["min_price"]:
            raise BadRequest("O preço está abaixo do mínimo que você definiu.")

        self.client.update_item(item_id, changes)
        # A API pode responder 200 e ignorar o preço (automatização ativa),
        # então o valor é lido de volta em vez de presumido.
        fresh = self.client.item(item_id)
        self.store.save(fresh)
        result = self.state()
        if "price" in changes and fresh["price"] != changes["price"]:
            result["warning"] = ("O Mercado Livre ainda não mostra o novo preço. Verifique "
                                 "se o anúncio usa automatização de preços.")
        return result

    def disconnect(self):
        self.client.disconnect()
        self.store.clear()
        return self.state()


def make_server(app):
    class Handler(BaseHTTPRequestHandler):
        def _reply(self, status, body, kind="application/json", headers=()):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            for name, value in headers:
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(data)

        def _redirect(self, url):
            self._reply(302, b"", "text/plain", [("Location", url)])

        def _local(self):
            # Barra DNS rebinding: só aceita o endereço local como Host.
            port = self.server.server_address[1]
            return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

        def _guard(self, action):
            if not self._local():
                return self._reply(403, {"error": "Origem não permitida."})
            try:
                action()
            except BadRequest as error:
                self._reply(400, {"error": str(error)})
            except MLError as error:
                self._reply(502, {"error": str(error)})

        def do_GET(self):
            self._guard(self._get)

        def do_POST(self):
            self._guard(self._post)

        def _get(self):
            url = urllib.parse.urlsplit(self.path)
            if url.path in STATIC:
                name, kind = STATIC[url.path]
                data = (ROOT / "docs" / name).read_bytes()
                if name == "index.html":
                    data = data.replace(b'data-mode="demo"', b'data-mode="local"')
                self._reply(200, data, kind)
            elif url.path == "/api/state":
                self._reply(200, app.state())
            elif url.path == "/login":
                if not app.config.configured:
                    raise BadRequest("Preencha ML_CLIENT_ID e ML_CLIENT_SECRET no .env.")
                self._redirect(app.client.authorization_url())
            elif url.path == "/callback":
                query = dict(urllib.parse.parse_qsl(url.query))
                if "code" not in query:
                    raise BadRequest("A autorização foi cancelada ou não retornou o código.")
                app.client.finish_authorization(query["code"], query.get("state", ""))
                self._redirect("/")
            else:
                self._reply(404, {"error": "Não encontrado."})

        def _post(self):
            # Um site externo não consegue enviar este cabeçalho sem CORS.
            if self.headers.get("X-Cotator") != "1":
                return self._reply(403, {"error": "Origem não permitida."})
            try:
                size = int(self.headers.get("Content-Length") or 0)
                if not 0 <= size <= 10_000:
                    raise ValueError
                body = json.loads(self.rfile.read(size) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError
            except ValueError:
                raise BadRequest("Dados inválidos.") from None
            match = re.fullmatch(r"/api/items/([A-Z]{3}\d+)(/minimum)?", self.path)
            if self.path == "/api/sync":
                result = app.sync()
            elif self.path == "/api/disconnect":
                result = app.disconnect()
            elif match:
                action = app.set_minimum if match[2] else app.update
                result = action(match[1], body)
            else:
                return self._reply(404, {"error": "Não encontrado."})
            self._reply(200, result)

        def log_message(self, *args):
            pass  # a URL de retorno contém o código de autorização

    return ThreadingHTTPServer(("127.0.0.1", app.config.port), Handler)
