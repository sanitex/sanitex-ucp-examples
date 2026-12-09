# -*- coding: utf-8 -*-
class UcpError(Exception):
    """Any UCP/OAuth transport or protocol failure.

    Carries an optional list of UCP `messages[]` extracted from an error
    envelope, and the HTTP status where relevant, so callers can surface a
    useful reason to the user.
    """

    def __init__(self, message, status=None, messages=None, payload=None):
        super().__init__(message)
        self.status = status
        self.messages = messages or []
        self.payload = payload

    @property
    def code(self):
        """ePromo's error code (e.g. `epromo.context_unavailable`), from the first message that has one."""
        return next((m.get("code") for m in self.messages if isinstance(m, dict) and m.get("code")), None)


def page_instead_of_epromo(resp, what):
    """A UcpError for an error reply that is a web page, not ePromo's JSON: something between this Odoo and
    ePromo (a firewall, a proxy) answered. None when the reply is ePromo's own."""
    headers = getattr(resp, "headers", None) or {}
    if resp.status_code < 400 or "html" not in (headers.get("Content-Type") or "").lower():
        return None
    ray = headers.get("CF-RAY")
    return UcpError(
        "%s: ePromo's address answered HTTP %s with a web page instead of ePromo's reply, so a firewall in front "
        "of ePromo refused this Odoo's request. Nothing was changed. Try again later; if it lasts, tell ePromo%s."
        % (what, resp.status_code, " (Cloudflare Ray ID %s)" % ray if ray else ""), status=resp.status_code)
