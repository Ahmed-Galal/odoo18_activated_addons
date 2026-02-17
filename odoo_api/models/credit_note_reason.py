from odoo import models, fields
from odoo import api


class CreditNoteReason(models.Model):
    _name = 'credit.note.reason'
    _description = 'Credit Note Reason'

    name = fields.Char(string='Reason', required=True)
    action = fields.Selection([
        ('return_to_stock_no_damage_us', 'Return to Stock (No Damage, Issue from Us)'),
        ('return_to_stock_damage_us', 'Return to Stock and Scrap (Damage, Issue from Us)'),
        ('return_to_stock_no_damage_shipping', 'Return to Stock (No Damage, Issue from Shipping)'),
        ('return_to_stock_damage_shipping', 'Return to Stock and Scrap (Damage, Issue from Shipping)'),
        ('replace_return_to_stock_no_damage_us', 'Return to Stock (No Damage, Issue from Us) and Replace order'),
        ('replace_return_to_stock_damage_us', 'Return to Stock (Damage, Issue from Us) and Replace order'),
        ('replace_return_to_stock_no_damage_shipping',
         'Return to Stock (No Damage, Issue from Shipping) and Replace order'),
        ('replace_return_to_stock_damage_shipping', 'Return to Stock (Damage, Issue from Shipping) and Replace order'),
        ('return_to_stock_damage_preparation', 'Return to Stock and Scrap (Damage, Issue from Preparation)'),
        ('replace_return_to_stock_damage_preparation', 'Return to Stock (Damage, Issue from Preparation) and Replace order'),
        ('change_dosage', 'Change dosage'),
    ], string='Action', required=True, default='return_to_stock_no_damage_us')
    events = fields.Json(string='Events', compute='_compute_events', store=True)

    @api.depends('action')
    def _compute_events(self):
        for record in self:
            record.events = {
                'refund': True,  # Always true
                'replace_order': 'replace' in record.action,
                'change_dosage': 'change_dosage' in record.action,  # Ensure False is stored
            }


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    credit_note_reason_id = fields.Many2one('credit.note.reason', string='Credit Note Reason')
