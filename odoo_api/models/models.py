import hashlib
import logging
import os
from datetime import datetime, timedelta

from odoo import api, fields, models

# Configure logger
logger = logging.getLogger(__name__)

# Constants
token_expiry_date_in = "odoo_api.access_token_token_expiry_date_in"


def random_token(length=40, prefix="access_token"):
    # we can agree here how we can manage the token?
    rbytes = os.urandom(length)
    return "{}_{}".format(prefix, str(hashlib.sha1(rbytes).hexdigest()))


class APIAccessToken(models.Model):
    _name = "api.access_token"
    _description = "API Access Token"

    token = fields.Char("Access Token", required=True)
    user_id = fields.Many2one("res.users", string="User", required=True)
    token_expiry_date = fields.Datetime(string="Token Expiry Date", required=True)
    scope = fields.Char(string="Scope")


class Users(models.Model):
    _inherit = "res.users"

    def sum_numbers(self, x, y):
        return x + y

    token_ids = fields.One2many("api.access_token", "user_id", string="Access Tokens")


class LoyaltyCardInherit(models.Model):
    _inherit = 'loyalty.card'

    # Existing fields
    # ...

    is_locked = fields.Boolean(string='Is Locked', default=False)
    last_activity = fields.Char(string="Last Activity", readonly=True, help="Tracks the last activity performed on this card.")


