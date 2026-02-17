from odoo import models, fields, api, _


class StockWarehouse(models.Model):
    _inherit = 'stock.warehouse'

    is_vendor_stock = fields.Boolean(string="Is Vendor Stock",
                                     help="Enable this if the stock in this warehouse is vendor-owned and not physically in your inventory.")
