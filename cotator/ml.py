"""Cliente da API oficial do Mercado Livre: OAuth 2.0 com PKCE e anúncios."""

import base64
import hashlib
import json
import os
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request


class MLError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


class Client:
    def __init__(self, config):
        self.config = config
        self.token_file = config.data_dir / "tokens.json"
        self._pending = {}  # state -> (code_verifier, criado_em)
        self._lock = threading.Lock()

    # --- autorização -----------------------------------------------------

    @property
    def connected(self):
        return self.token_file.exists()

    def authorization_url(self):
        verifier = secrets.token_urlsafe(64)
        digest = hashlib.sha256(verifier.encode()).digest()
        state = secrets.token_urlsafe(32)
        now = time.time()
        self._pending = {s: p for s, p in self._pending.items() if now - p[1] < 600}
        self._pending[state] = (verifier, now)
        return self.config.auth_url + "?" + urllib.parse.urlencode({
            "response_type": "code",
            "client_id": self.config.client_id,
            "redirect_uri": self.config.redirect_uri,
            "state": state,
            "code_challenge": base64.urlsafe_b64encode(digest).rstrip(b"=").decode(),
            "code_challenge_method": "S256",
        })

    def finish_authorization(self, code, state):
        verifier, created = self._pending.pop(state, (None, 0))
        if not verifier or time.time() - created > 600:
            raise MLError("Autorização inválida ou expirada. Conecte novamente.")
        self._save_token(self._token_request({
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": self.config.redirect_uri,
            "code_verifier": verifier,
        }))

    def disconnect(self):
        self.token_file.unlink(missing_ok=True)

    def _token_request(self, fields):
        fields |= {
            "client_id": self.config.client_id,
            "client_secret": self.config.client_secret,
        }
        return self._send("POST", "/oauth/token",
                          urllib.parse.urlencode(fields).encode(),
                          {"Content-Type": "application/x-www-form-urlencoded"})

    def _save_token(self, token):
        token["expires_at"] = time.time() + token.get("expires_in", 21600)
        self.token_file.parent.mkdir(parents=True, exist_ok=True)
        temp = self.token_file.with_suffix(".tmp")
        temp.write_text(json.dumps(token), encoding="utf-8")
        os.replace(temp, self.token_file)

    def _access_token(self, force=False):
        # O refresh token só vale uma vez, então a renovação é serializada.
        with self._lock:
            if not self.connected:
                raise MLError("Conta não conectada.", 401)
            token = json.loads(self.token_file.read_text(encoding="utf-8"))
            if force or token["expires_at"] < time.time() + 60:
                token = self._token_request({
                    "grant_type": "refresh_token",
                    "refresh_token": token["refresh_token"],
                })
                self._save_token(token)
            return token["access_token"]

    # --- HTTP ------------------------------------------------------------

    def _send(self, method, path, data=None, headers=None):
        request = urllib.request.Request(
            self.config.api_url + path, data=data, method=method,
            headers={"Accept": "application/json", "User-Agent": "Cotator/1.0",
                     **(headers or {})})
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return json.loads(response.read() or b"{}")
        except urllib.error.HTTPError as error:
            try:
                body = json.loads(error.read())
                detail = body.get("message") or body.get("error") or ""
            except (ValueError, AttributeError):
                detail = ""
            raise MLError(f"Mercado Livre respondeu {error.code}. {detail}".strip(),
                          error.code) from error
        except (urllib.error.URLError, TimeoutError) as error:
            raise MLError("Não foi possível falar com o Mercado Livre.") from error

    def call(self, method, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        for attempt in range(2):
            token = self._access_token(force=attempt > 0)
            headers = {"Authorization": f"Bearer {token}",
                       "Content-Type": "application/json"}
            try:
                return self._send(method, path, data, headers)
            except MLError as error:
                if error.status != 401 or attempt:
                    raise

    # --- anúncios --------------------------------------------------------

    def me(self):
        return self.call("GET", "/users/me")

    def item_ids(self, user_id):
        ids, scroll = [], None
        while True:
            query = {"search_type": "scan", "limit": 100}
            if scroll:
                query["scroll_id"] = scroll
            page = self.call("GET", f"/users/{user_id}/items/search?"
                             + urllib.parse.urlencode(query))
            if not page.get("results"):
                return ids
            ids += page["results"]
            scroll = page.get("scroll_id")
            if not scroll:
                return ids

    def items(self, ids):
        fields = ("id,title,price,currency_id,available_quantity,status,"
                  "permalink,variations,catalog_listing")
        for start in range(0, len(ids), 20):
            query = urllib.parse.urlencode(
                {"ids": ",".join(ids[start:start + 20]), "attributes": fields})
            for entry in self.call("GET", f"/items?{query}"):
                if entry.get("code") == 200:
                    yield self._normalize(entry["body"])

    def item(self, item_id):
        return self._normalize(self.call("GET", f"/items/{item_id}"))

    def _normalize(self, raw):
        item = {
            "id": raw["id"],
            "title": raw.get("title", ""),
            "price": self.standard_price(raw["id"], raw.get("price")),
            "stock": raw.get("available_quantity", 0),
            "status": raw.get("status", ""),
            "permalink": raw.get("permalink", ""),
            "has_variations": bool(raw.get("variations")),
            "competition": None,
        }
        if raw.get("catalog_listing"):
            item["competition"] = self.competition(raw["id"])
        return item

    def standard_price(self, item_id, fallback):
        """Preço sem promoção. O campo price de /items será descontinuado."""
        try:
            prices = self.call("GET", f"/items/{item_id}/prices").get("prices", [])
        except MLError as error:
            if error.status in (403, 404) and fallback is not None:
                return fallback
            raise
        return next((p["amount"] for p in prices if p.get("type") == "standard"),
                    fallback)

    def competition(self, item_id):
        """Situação do próprio anúncio na disputa pela página de catálogo."""
        try:
            data = self.call("GET", f"/items/{item_id}/price_to_win?version=v2")
        except MLError as error:
            if error.status in (400, 403, 404):
                return None
            raise
        return {"status": data.get("status"), "price_to_win": data.get("price_to_win")}

    def update_item(self, item_id, changes):
        return self.call("PUT", f"/items/{item_id}", changes)
