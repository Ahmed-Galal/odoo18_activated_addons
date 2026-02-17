from odoo import models, fields, api


class WashingService(models.Model):
    _name = 'washing.service'
    _description = 'Washing and Carpet Cleaning Service'

    name = fields.Many2one('res.partner', string="Customer", required=True)
    phone = fields.Char(related='name.phone', string="Phone Number", readonly=True)
    washing_type = fields.Many2one(
        'product.product',
        string="Washing Type",
        domain=[('product_tmpl_id.type', '=', 'service'), ('product_tmpl_id.categ_id.name', '=', 'Washing')],
        required=True
    )
    service_date = fields.Date(string="Service Date", default=fields.Date.today)
    price = fields.Float(string="Price", readonly=True, compute='_compute_price')
    note = fields.Text(string="Notes")
    sale_order_id = fields.Many2one('sale.order', string="Sale Order", readonly=True)
    invoice_id = fields.Many2one('account.move', string="Invoice", readonly=True)

    @api.depends('washing_type')
    def _compute_price(self):
        """Compute the price based on the selected washing type."""
        for record in self:
            if record.washing_type:
                record.price = record.washing_type.product_tmpl_id.list_price
            else:
                record.price = 0.0

    def create_sale_order(self):
        """Create a Sale Order from the Washing Service"""
        # Ensure that the customer (name) and washing type (washing_type) are selected before proceeding
        if not self.name:
            raise ValueError("Customer must be selected.")
        if not self.washing_type:
            raise ValueError("Washing Type must be selected.")

        # Create the sale order
        sale_order = self.env['sale.order'].create({
            'partner_id': self.name.id,  # Ensure that name (customer) is selected
            'order_line': [(0, 0, {
                'product_id': self.washing_type.id,  # Ensure washing_type (product) is selected
                'name': self.washing_type.name,
                'product_uom_qty': 1,
                'price_unit': self.price or self.washing_type.list_price,  # Use price from washing_type if available
            })],
        })
        self.sale_order_id = sale_order.id

        # Return an action to open the sale order
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'sale.order',
            'res_id': sale_order.id,
            'view_mode': 'form',
            'target': 'current',  # Opens the sale order form in the same window
        }
