# -*- coding: utf-8 -*-
"""UcpClient: thin, schema-faithful wrapper over the ePromo UCP REST API.

Pure `requests` code, no Odoo imports — unit-testable in isolation. Callers
(controllers, cron, model methods) supply an access token and the client builds
the required UCP headers, parses the response envelope, and turns error
envelopes / non-2xx responses into UcpError with the `messages[]` attached.
"""
import json
import logging
import uuid

import requests

from . import constants
from .errors import UcpError, page_instead_of_epromo

_logger = logging.getLogger(__name__)

TIMEOUT = 60


class UcpClient:
    def __init__(self, endpoint, profile_url, epromo_root=None, access_token=None, session=None):
        # `endpoint` = discovered dev.ucp.shopping REST base (e.g. https://ucp.epromo.lt)
        self.endpoint = (endpoint or "").rstrip("/")
        # `epromo_root` = host root for ePromo identity/account extensions.
        self.epromo_root = (epromo_root or endpoint or "").rstrip("/")
        self.profile_url = profile_url
        self.access_token = access_token
        self._session = session or requests.Session()

    # ----- header construction ------------------------------------------- #
    def _headers(self, idempotency_key=None, auth=True):
        headers = {
            constants.HDR_UCP_AGENT: 'profile="%s"' % self.profile_url,
            constants.HDR_REQUEST_ID: str(uuid.uuid4()),
            "Accept": "application/json",
        }
        if idempotency_key is not None:
            headers[constants.HDR_IDEMPOTENCY] = idempotency_key
        if auth and self.access_token:
            headers[constants.HDR_AUTHORIZATION] = "Bearer %s" % self.access_token
        return headers

    # ----- core request -------------------------------------------------- #
    def _request(self, method, url, body=None, idempotency_key=None, auth=True, allow_redirects=True):
        headers = self._headers(idempotency_key=idempotency_key, auth=auth)
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body)
        try:
            resp = self._session.request(method, url, data=data, headers=headers,
                                         timeout=TIMEOUT, allow_redirects=allow_redirects)
        except requests.RequestException as exc:
            raise UcpError("%s %s failed: %s" % (method, url, exc))

        payload = self._safe_json(resp)
        refused = page_instead_of_epromo(resp, "%s %s" % (method, url.split("?")[0]))
        if refused:
            raise refused

        if resp.status_code == 409:
            raise UcpError("Idempotency conflict (409) for %s" % url, status=409, payload=payload)
        if resp.status_code == 401:
            raise UcpError("Unauthorized (401) — token missing/expired", status=401, payload=payload)
        if resp.status_code == 403:
            # ePromo answers 403 for more than scope (a channel the login no longer has is
            # `epromo.context_unavailable`), so name the reason it gave.
            err = UcpError("", status=403, messages=self._messages(payload), payload=payload)
            err.args = ("Forbidden (403) — %s" % (err.code or "insufficient scope"),)
            raise err
        if resp.status_code >= 400:
            raise UcpError(
                "UCP call failed (HTTP %s): %s" % (resp.status_code, resp.text[:400]),
                status=resp.status_code, messages=self._messages(payload), payload=payload,
            )

        # 2xx: an application-level error can still ride in the envelope.
        if isinstance(payload, dict):
            status = ((payload.get("ucp") or {}).get("status"))
            if status == "error":
                raise UcpError("UCP returned status=error",
                               status=resp.status_code, messages=self._messages(payload), payload=payload)
        return payload, resp

    def _shop(self, path):
        return self.endpoint + path

    def _epromo(self, path):
        return self.epromo_root + path

    # ----- catalog ------------------------------------------------------- #
    def catalog_search(self, query=None, filters=None, pagination=None, context=None):
        body = {}
        if query is not None:
            body["query"] = query
        if filters:
            body["filters"] = filters
        if pagination:
            body["pagination"] = pagination
        if context:
            body["context"] = context
        payload, _ = self._request("POST", self._shop(constants.PATH_CATALOG_SEARCH), body=body)
        return payload

    def catalog_lookup(self, ids, context=None):
        """One answer for any number of ids: sent CATALOG_LOOKUP_MAX_IDS at a time,
        products and messages of every batch merged into the first batch's payload."""
        ids = list(dict.fromkeys(ids))
        step = constants.CATALOG_LOOKUP_MAX_IDS
        merged = None
        for start in range(0, max(len(ids), 1), step):
            body = {"ids": ids[start:start + step]}
            if context:
                body["context"] = context
            payload, _ = self._request("POST", self._shop(constants.PATH_CATALOG_LOOKUP), body=body)
            if merged is None:
                merged = payload
                continue
            for key in ("products", "messages"):
                if (payload or {}).get(key):
                    merged.setdefault(key, []).extend(payload[key])
        return merged

    def get_product(self, product_id, selected=None, preferences=None, context=None):
        body = {"id": product_id}
        if selected:
            body["selected"] = selected
        if preferences:
            body["preferences"] = preferences
        if context:
            body["context"] = context
        payload, _ = self._request("POST", self._shop(constants.PATH_CATALOG_PRODUCT), body=body)
        return payload

    # ----- cart ---------------------------------------------------------- #
    def create_cart(self, line_items, context=None, idempotency_key=None):
        body = {"line_items": line_items}
        if context:
            body["context"] = context
        payload, _ = self._request("POST", self._shop(constants.PATH_CARTS), body=body,
                                   idempotency_key=idempotency_key or str(uuid.uuid4()))
        return payload

    def get_cart(self, cart_id):
        payload, _ = self._request("GET", self._shop(constants.PATH_CART % cart_id))
        return payload

    def update_cart(self, cart_id, line_items=None, context=None, idempotency_key=None, **extra):
        body = {"id": cart_id}
        if line_items is not None:
            body["line_items"] = line_items
        if context:
            body["context"] = context
        body.update(extra)
        payload, _ = self._request("PUT", self._shop(constants.PATH_CART % cart_id), body=body,
                                   idempotency_key=idempotency_key or str(uuid.uuid4()))
        return payload

    def cancel_cart(self, cart_id, idempotency_key=None):
        payload, _ = self._request("POST", self._shop(constants.PATH_CART_CANCEL % cart_id),
                                   body={}, idempotency_key=idempotency_key or str(uuid.uuid4()))
        return payload

    # ----- checkout ------------------------------------------------------ #
    def create_checkout(self, line_items=None, cart_id=None, buyer=None, context=None, idempotency_key=None):
        body = {}
        if cart_id:
            body["cart_id"] = cart_id
        if line_items is not None:
            body["line_items"] = line_items
        if buyer:
            body["buyer"] = buyer
        if context:
            body["context"] = context
        payload, _ = self._request("POST", self._shop(constants.PATH_CHECKOUTS), body=body,
                                   idempotency_key=idempotency_key or str(uuid.uuid4()))
        return payload

    def get_checkout(self, checkout_id):
        payload, _ = self._request("GET", self._shop(constants.PATH_CHECKOUT % checkout_id))
        return payload

    def update_checkout(self, checkout_id, patch, idempotency_key=None):
        body = dict(patch)
        payload, _ = self._request("PUT", self._shop(constants.PATH_CHECKOUT % checkout_id), body=body,
                                   idempotency_key=idempotency_key or str(uuid.uuid4()))
        return payload

    def complete_checkout(self, checkout_id, payment, idempotency_key=None):
        body = {"payment": payment}
        payload, _ = self._request("POST", self._shop(constants.PATH_CHECKOUT_COMPLETE % checkout_id),
                                   body=body, idempotency_key=idempotency_key or str(uuid.uuid4()))
        return payload

    def cancel_checkout(self, checkout_id, idempotency_key=None):
        payload, _ = self._request("POST", self._shop(constants.PATH_CHECKOUT_CANCEL % checkout_id),
                                   body={}, idempotency_key=idempotency_key or str(uuid.uuid4()))
        return payload

    # ----- order --------------------------------------------------------- #
    def get_order(self, order_id):
        payload, _ = self._request("GET", self._shop(constants.PATH_ORDER % order_id))
        return payload

    # ----- ePromo extensions (host-root paths) --------------------------- #
    def list_contexts(self):
        payload, _ = self._request("GET", self._epromo(constants.PATH_CONTEXTS))
        return payload

    def switch_context(self, context_id, idempotency_key=None):
        """Returns (payload, http_status). 200 => new token set; 303 => {redirect_to} consent."""
        payload, resp = self._request("POST", self._epromo(constants.PATH_SWITCH_CONTEXT),
                                      body={"context_id": context_id},
                                      idempotency_key=idempotency_key or str(uuid.uuid4()),
                                      allow_redirects=False)
        return payload, resp.status_code

    def get_credit(self):
        payload, _ = self._request("GET", self._epromo(constants.PATH_ACCOUNT_CREDIT))
        return payload

    # ----- helpers ------------------------------------------------------- #
    @staticmethod
    def _messages(payload):
        if isinstance(payload, dict):
            msgs = payload.get("messages")
            if isinstance(msgs, list):
                return msgs
        return []

    @staticmethod
    def _safe_json(resp):
        try:
            return resp.json()
        except ValueError:
            return None
