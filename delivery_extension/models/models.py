# -*- coding: utf-8 -*-
from datetime import datetime, time

from odoo import models, fields, api, _
from odoo.exceptions import UserError


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    delivery_address = fields.Text(string='Delivery Address SMSA')
    awb_number = fields.Char(string='AWB Number')
    delivery_date_smsa = fields.Datetime(string='Delivery date SMSA')
    receive_date = fields.Datetime(string='Receive date')
    order_seq_id = fields.Char(string='order_seq_id', store=True)
    is_scrapped = fields.Boolean(string="Is Scrapped", default=False)
    city = fields.Char(string="City", default=False)
    shipping_id = fields.Char(string="Shipping id", default=False)
    shipping_seq_id = fields.Char(string="Shipping Seq id", default=False)
    shipping_status = fields.Char(string="Shipping status", default='PENDING')
    partner_mobile = fields.Char(
        string='Customer Mobile',
        related='partner_id.mobile',
        store=True,
    )

    has_return = fields.Boolean(string="Has Return", compute="_compute_has_return", store=True)

    def _compute_has_return(self):
        for record in self:
            # Check if the picking ID exists in any record's return_id field
            record.has_return = bool(self.env['stock.picking'].search_count([
                ('return_id', '=', record.id),
                ('state', '=', 'done'),
                ('picking_type_id', '=', 1),
            ]) > 0)

    def button_validate(self):
        # Call the original validation logic
        result = super(StockPicking, self).button_validate()

        # Check if this is a return picking and if it’s now validated (done state)
        for record in self:
            if record.return_id:  # Ensures this picking is a return
                original_record = self.browse(record.return_id.id)

                # Set has_return to True on the original picking record
                original_record.has_return = True

        return result


class DeliveryReport(models.Model):
    _name = "delivery.report"
    _description = "Delivery Report"
    _auto = False  # Since it's a report table

    delivery_date = fields.Datetime(string="Delivery Date")
    shipping_id = fields.Char(string="Shipping ID")
    customer_mobile = fields.Char(string="Customer Mobile")
    tracking_number = fields.Char(string="Tracking Number")
    product_name = fields.Char(string="Product Name")
    sku = fields.Char(string="SKU")
    ordered_qty = fields.Float(string="Ordered Quantity")

    # Add date filters
    date_from = fields.Datetime(
        string="From Date",
        default=lambda self: datetime.combine(datetime.today(), time.min)
    )
    date_to = fields.Datetime(
        string="To Date",
        default=lambda self: datetime.now()
    )
    # Add warehouse filter
    warehouse_id = fields.Many2one(
        'stock.warehouse',
        string="Warehouse",
        help="Select a warehouse to filter the report"
    )
    def unlink(self):
        raise UserError(_("You cannot delete records from the Delivery Report."))

    def create(self, vals):
        raise UserError(_("You cannot manually create records in the Delivery Report."))

    def copy(self, default=None):
        raise UserError(_("You cannot duplicate records in the Delivery Report."))

    def init(self):
        """Creates the SQL View with dynamic date filtering"""
        # Start of today (00:00:00)
        date_from = datetime.combine(datetime.today(), time.min)

        # Current time
        date_to = datetime.now()
        # Convert to string format (if needed for SQL queries)
        date_from = date_from.strftime('%Y-%m-%d %H:%M:%S')
        date_to = date_to.strftime('%Y-%m-%d %H:%M:%S')
        """Creates the SQL View"""
        self.env.cr.execute("""
            CREATE OR REPLACE VIEW delivery_report AS (
                SELECT
                    sp.id AS id,
                    sp.date_done  AS delivery_date,
                    sp.shipping_id AS shipping_id,
                    sp.partner_mobile AS customer_mobile,
                    sp.awb_number AS tracking_number,
                    COALESCE(bom_product_template.name ->> 'en_US', pt.name ->> 'en_US') AS product_name,
                    COALESCE(bom_product.default_code, pt.default_code) AS sku,
                    COALESCE(bom_line.product_qty, sm.product_uom_qty) AS ordered_qty,
                    NULL::timestamp AS date_from,  -- Placeholder to prevent errors
                    NULL::timestamp AS date_to,    -- Placeholder to prevent errors
                    sm.warehouse_id
                FROM stock_picking sp
                JOIN stock_move sm ON sp.id = sm.picking_id
                JOIN product_product pp ON sm.product_id = pp.id
                JOIN product_template pt ON pp.product_tmpl_id = pt.id
                LEFT JOIN mrp_bom bom ON pt.id = bom.product_tmpl_id
                LEFT JOIN mrp_bom_line bom_line ON bom.id = bom_line.bom_id
                LEFT JOIN product_product bom_product ON bom_line.product_id = bom_product.id
                LEFT JOIN product_template bom_product_template ON bom_product.product_tmpl_id = bom_product_template.id
                WHERE sp.state = 'done'
                AND sp.date_done BETWEEN %s AND %s
                AND sm.warehouse_id = %s
                AND sp.picking_type_id =(select id from stock_picking_type where barcode='RI-DELIVERY' limit 1)
            )
        """, (date_from, date_to,2))
