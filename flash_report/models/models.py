# -*- coding: utf-8 -*-

# from odoo import models, fields, api


# class flash_report(models.Model):
#     _name = 'flash_report.flash_report'
#     _description = 'flash_report.flash_report'

#     name = fields.Char()
#     value = fields.Integer()
#     value2 = fields.Float(compute="_value_pc", store=True)
#     description = fields.Text()
#
#     @api.depends('value')
#     def _value_pc(self):
#         for record in self:
#             record.value2 = float(record.value) / 100

