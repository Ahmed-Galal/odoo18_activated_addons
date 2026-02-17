# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from random import randint
import uuid
from odoo import _, api, fields, models
from odoo.osv import expression
from odoo.addons.stock.models.product import ProductTemplate
from odoo.exceptions import UserError, ValidationError
import logging

_logger = logging.getLogger(__name__)

import json
from odoo.http import Response
from odoo.http import JsonRPCDispatcher
import logging
from odoo.tools import (
    date_utils,
    email_re,
    email_split,
    float_compare,
    float_is_zero,
    float_repr,
    format_amount,
    format_date,
    formatLang,
    frozendict,
    get_lang,
    groupby,
    index_exists,
    is_html_empty,
)

_logger = logging.getLogger(__name__)


class JsonRequestPatch(JsonRPCDispatcher):

    def _response(self, result=None, error=None):

        response = {
            'jsonrpc': '2.0',
            'id': self.jsonrequest.get('id')
        }
        default_code = 200
        if error is not None:
            response['error'] = error
        if result is not None:
            response['result'] = result
            # you don't want to remove some key of another result by mistake
            if isinstance(response, dict):
                pass
                if 'result' in response:

                    if response['result'] and response['id'] == None:

                        if 'status_code' in response['result']:
                            default_code = response['result']['status_code']

        mime = 'application/json'
        body = json.dumps(response, default=date_utils.json_default)

        return Response(
            body, status=error and error.pop('http_status', default_code) or default_code,
            headers=[('Content-Type', mime), ('Content-Length', len(body))]
        )


JsonRPCDispatcher._response = JsonRequestPatch._response
