# -*- coding: utf-8 -*-
"""Pure token helpers (no Odoo). Persistence + commit lives in the
`ucp.epromo.token.holder` model mixin, which is the only place allowed to
rotate refresh tokens (controllers and the cron own committable transactions).
"""
import time

from . import constants


def needs_refresh(expires_at_epoch, now=None):
    """True if an access token is missing or within the skew window of expiry."""
    if not expires_at_epoch:
        return True
    now = now if now is not None else int(time.time())
    return now >= (int(expires_at_epoch) - constants.TOKEN_EXPIRY_SKEW)
