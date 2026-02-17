# -*- coding: utf-8 -*-

from odoo import models, fields, api
import datetime


class StockMove(models.Model):
    _inherit = 'stock.move.line'

    manufacturing_date = fields.Date(string="Manufacturing Date", related='lot_id.manufacturing_date', readonly=False)
    time_to_expire = fields.Char(string="Time to Expire", compute='_compute_time_to_expire')
    current_date = fields.Date(string="Current Date", default=fields.Datetime.now)

    @api.onchange('lot_name')
    def _onchange_lot_name(self):
        if self.lot_name:
            lot_id = self.env['stock.lot'].search([('name', '=', self.lot_name)])
            if lot_id:
                self.write({'lot_id': lot_id.id})
            else:
                # Create a new LOT/Serial Number
                new_lot_id = self.env['stock.lot'].create(
                    {'product_id': self.product_id.id, 'name': self.lot_name})
                self.write({'lot_id': new_lot_id.id})
    @api.depends('expiration_date', 'current_date')
    def _compute_time_to_expire(self):
        for move_line in self:
            if move_line.expiration_date:
                expiration_date = fields.Date.from_string(move_line.expiration_date)
                today = fields.Date.from_string(move_line.current_date)
                delta = expiration_date - today
                move_line.time_to_expire = f"{delta.days} days"
                move_line.lot_id.write(({"time_to_expire":move_line.time_to_expire}))
            else:
                move_line.time_to_expire = 'No Expiration Date'

    @api.depends('product_id', 'manufacturing_date')
    def _compute_expiration_date(self):
        for move_line in self:
            if move_line.product_id.use_expiration_date and move_line.manufacturing_date:
                move_line.expiration_date = move_line.manufacturing_date + datetime.timedelta(
                    days=move_line.product_id.expiration_time)
                move_line.lot_id.write({"expiration_date":move_line.expiration_date})
            else:
                move_line.expiration_date = False
