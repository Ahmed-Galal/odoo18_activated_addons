# -*- coding: utf-8 -*-

from odoo import models, fields, api, _


class ShippingCompany(models.Model):
    _name = 'shipping.company'
    _description = 'Shipping Company'

    product_id = fields.Many2one('product.product', string='Product')
    name = fields.Char(string='Shipping Company Name')

    @api.model
    def create_shipping_companies(self):
        product_product = self.env['product.product']

        for shipping_product in product_product.search(
                [('default_code', 'in', ['Nawel_007', 'Delivery_007', 'spl_007','DAWAA_007'])]):
            if not self.search([('product_id', '=', shipping_product.id)], limit=1):
                name = shipping_product.default_code.split("_")[0].replace("Delivery", "SMSA").upper()
                self.create({
                    'name': name,
                    'product_id': shipping_product.id,
                })


class AccountMove(models.Model):
    _inherit = 'account.move'

    dropship_sale_ids = fields.Many2many(
        'sale.order',
        'sale_order_vendor_bill_rel',
        'bill_id', 'sale_id',
        string='Dropship Sale Orders',
        help="Sale orders fulfilled through dropshipping that this bill covers"
    )

    @api.model
    def create(self, vals):
        move = super().create(vals)

        # Check if this is a vendor bill and has a purchase order
        if move.move_type == 'in_invoice' and move.purchase_id:
            # Find related sale orders through the purchase order
            sale_orders = self.env['sale.order'].search([
                ('order_line.move_ids.purchase_line_id.order_id', '=', move.purchase_id.id)
            ])

            if sale_orders:
                move.write({'dropship_sale_ids': [(6, 0, sale_orders.ids)]})
                sale_orders.write({'vendor_bill_ids': [(4, move.id)]})

        return move


class sales_inherit(models.Model):
    _inherit = 'sale.order'

    order_status = fields.Char(string='Order Status', store=True)
    payment_status = fields.Char(string='Payment Status', store=True)
    order_id = fields.Char(string='zid_order_id', store=True)
    is_replacement = fields.Boolean(string='Is Replacement Order', default=False, store=True)
    order_seq_id = fields.Char(string='order_seq_id', store=True)
    refund_seq_id = fields.Char(string='refund_seq_id', store=True)
    payment_method = fields.Char(
        string='Payment Method',
        compute='_compute_payment_method',
        store=True
    )
    gateway_payment_id = fields.Char(string='Gateway payment id', store=True)
    payment_id = fields.Char(string='payment id', store=True)
    primary_product_id = fields.Many2one('product.product', string='Primary Product',
                                         compute='_compute_primary_product')
    customer_mobile = fields.Char(related='partner_id.mobile', string='Customer Mobile', store=True)
    refund_status = fields.Selection(
        selection=[
            ('not_refunded', 'Not Refunded'),
            ('partially_refunded', 'Partially Refunded'),
            ('fully_refunded', 'Fully Refunded'),
        ],
        string='Refund Status',
        compute='_compute_refund_status',
        store=True,
    )

    shipping_company_ids = fields.Many2many(
        'shipping.company',
        'sale_order_shipping_company_rel',
        'sale_order_id',
        'shipping_company_id',
        string='Shipping Company',
        tracking=True,
    )
    vendor_bill_ids = fields.Many2many(
        'account.move',
        'sale_order_vendor_bill_rel',
        'sale_id', 'bill_id',
        string='Vendor Bills',
        domain=[('move_type', '=', 'in_invoice')],
        help="Vendor bills linked to this dropshipping order"
    )
    vendor_bill_count = fields.Integer(
        string='Vendor Bill Count',
        compute='_compute_vendor_bill_count',
        store=True
    )

    @api.depends('vendor_bill_ids')
    def _compute_vendor_bill_count(self):
        for order in self:
            order.vendor_bill_count = len(order.vendor_bill_ids)
    def action_open_vendor_bills(self):
        self.ensure_one()
        return {
            'name': _('Vendor Bills'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'tree,form',
            'domain': [('id', 'in', self.vendor_bill_ids.ids)],
            'context': {'create': False},
        }

    @api.depends('invoice_ids', 'invoice_ids.move_type', 'invoice_ids.amount_total')
    def _compute_refund_status(self):
        for order in self:
            # Get all credit notes (refunds) linked to the sale order
            credit_notes = order.invoice_ids.filtered(
                lambda inv: inv.state in ['posted', 'paid'] and inv.move_type == 'out_refund')

            if not credit_notes:
                order.refund_status = 'not_refunded'
            else:
                # Calculate total refunded amount
                total_refunded = sum(credit_notes.mapped('amount_total'))

                # Calculate total order amount
                total_order = order.amount_total

                if total_refunded >= total_order:
                    order.refund_status = 'fully_refunded'
                elif total_refunded > 0:
                    order.refund_status = 'partially_refunded'
                else:
                    order.refund_status = 'not_refunded'

    @api.depends('order_line.product_id')
    def _compute_primary_product(self):
        for order in self:
            primary_line = order.order_line.filtered(lambda line: line.product_id.is_primary)
            order.primary_product_id = primary_line[0].product_id if primary_line else False

    @api.depends('order_line.product_id')
    def _compute_payment_method(self):
        for order in self:
            payment_methods = []
            for line in order.order_line:
                product_name = line.product_id.name
                if product_name in ['Tabby', 'Tamara', 'Moyassar']:
                    payment_methods.append(product_name)
            order.payment_method = ', '.join(payment_methods) if payment_methods else 'Other'

    # @api.depends('invoice_ids.invoice_line_ids.product_id')
    # def _compute_payment_method(self):
    #     for order in self:
    #         payment_methods = ''
    #         latest_invoice = order.invoice_ids.sorted(key=lambda inv: inv.invoice_date, reverse=True)[:1]
    #         for invoice in latest_invoice:
    #             for line in invoice.invoice_line_ids:
    #                 product_name = line.product_id.name
    #                 if product_name in ['Tabby', 'Tamara', 'Moyassar']:
    #                     payment_methods=product_name
    #         if payment_methods:
    #             order.payment_method = payment_methods
    #         else:
    #             order.payment_method = order.payment_method or 'Other'


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    discount_program_type_id = fields.Char('Discount Program Type')
