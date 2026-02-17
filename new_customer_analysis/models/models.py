from odoo import models, fields, api
import logging

_logger = logging.getLogger(__name__)


class NewCustomerAnalysis(models.Model):
    _name = 'new.customer.analysis'
    _description = 'New Customer Analysis'


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    is_first_order = fields.Integer(string="Is First Order", compute="_compute_is_first_order", store=True)
    total_discount_incl_tax = fields.Float(
        string="Total Discount (Incl. Tax)",
        compute="_compute_total_discount_incl_tax",
        store=True,
        default=0.0
    )

    total_discount_excl_tax = fields.Float(
        string="Total Discount (Excl. Tax)",
        compute="_compute_total_discount_excl_tax",
        store=True,
        default=0.0
    )
    total_sales_incl_discount = fields.Monetary(
        string='Total Sales with Discounts (Incl. Tax)',
        compute='_compute_total_sales_incl_discount',
        store=True
    )

    total_sales_excl_discount = fields.Monetary(
        string='Total Sales with Discounts (Excl. Tax)',
        compute='_compute_total_sales_excl_discount',
        store=True
    )

    @api.depends('order_line')
    def _compute_total_discount_incl_tax(self):
        for order in self:
            total_discount_incl_tax = 0.0
            for line in order.order_line:
                if line.product_id and line.product_id.default_code in ('discount_007', 'discount_referral007'):
                    total_discount_incl_tax += line.price_total
            order.total_discount_incl_tax = total_discount_incl_tax

    @api.depends('order_line')
    def _compute_total_discount_excl_tax(self):
        for order in self:
            total_discount_excl_tax = 0.0
            for line in order.order_line:
                if line.product_id and line.product_id.default_code in ('discount_007', 'discount_referral007'):
                    total_discount_excl_tax += line.price_subtotal
            order.total_discount_excl_tax = total_discount_excl_tax

    @api.depends('amount_total', 'total_discount_incl_tax')
    def _compute_total_sales_incl_discount(self):
        for order in self:
            order.total_sales_incl_discount = order.amount_total - order.total_discount_incl_tax

    @api.depends('amount_untaxed', 'total_discount_excl_tax')
    def _compute_total_sales_excl_discount(self):
        for order in self:
            order.total_sales_excl_discount = order.amount_untaxed - order.total_discount_excl_tax

    @api.depends('partner_id', 'date_order')
    def _compute_is_first_order(self):
        for order in self:
            # Fetch the earliest order for the partner, excluding the current order
            first_order = self.env['sale.order'].search([
                ('partner_id', '=', order.partner_id.id),
                ('state', 'in', ['sale', 'done', 'draft', 'sent']),
                ('id', '!=', order.id),
                ('invoice_status', '!=', 'to invoice'),
                '|',  # Start the OR condition
                ('payment_status', '=', False),  # payment_status IS NULL
                ('payment_status', '!=', 'غير مدفوع')  # OR payment_status is not 'غير مدفوع'
            ], order='date_order asc', limit=1)
            order.is_first_order = not first_order or order.date_order < first_order.date_order


class AccountMove(models.Model):
    _inherit = 'account.move'

    def action_post(self):
        res = super(AccountMove, self).action_post()
        # Check if the move is a refund and process accordingly
        if self.move_type == 'out_refund':
            related_orders = self.invoice_line_ids.mapped('sale_line_ids.order_id')
            for order in related_orders:
                order.is_first_order = False
        return res
