# -*- coding: utf-8 -*-

# from odoo import models, fields, api


# class referral_report(models.Model):
#     _name = 'referral_report.referral_report'
#     _description = 'referral_report.referral_report'

#     name = fields.Char()
#     value = fields.Integer()
#     value2 = fields.Float(compute="_value_pc", store=True)
#     description = fields.Text()
#
#     @api.depends('value')
#     def _value_pc(self):
#         for record in self:
#             record.value2 = float(record.value) / 100

