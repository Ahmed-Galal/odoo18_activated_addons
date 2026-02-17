from odoo import api, fields, models, tools
from odoo.exceptions import UserError


class SaleOrderDawaaReport(models.Model):
    _name = 'vendor.orders'
    _description = 'Dawaa Warehouse Sale Orders Report'
    _auto = False  # This is a SQL view, not a regular table
    _rec_name = 'order_id'

    order_id = fields.Many2one('sale.order', string="Order Reference")
    order_date = fields.Datetime(string="Order Date")
    customer_name = fields.Char(string="Customer Name")
    mobile = fields.Char(string="Mobile")
    product_id = fields.Many2one('product.product', string="Product")
    price_unit = fields.Float(string="Unit Price")

    # Make computed fields non-stored since we can't store in a view
    moyasser_fee = fields.Float(string="Moyasser Fee (3.3%)", compute='_compute_fees', store=False)
    payflowly_fee = fields.Float(string="Payflowly Fee (1%)", compute='_compute_fees', store=False)
    net_price = fields.Float(string="Net Price", compute='_compute_fees', store=False)
    shipping_status = fields.Char(string="Shipping Status")
    bill_state = fields.Char(string="Bill state")
    shipping_company = fields.Char(string="Shipping Company")

    @api.depends('price_unit')
    def _compute_fees(self):
        for rec in self:
            rec.moyasser_fee = rec.price_unit * 0.033
            rec.payflowly_fee = rec.price_unit * 0.01
            rec.net_price = rec.price_unit - rec.moyasser_fee - rec.payflowly_fee

    def init(self):
        tools.drop_view_if_exists(self.env.cr, 'vendor_orders')
        self.env.cr.execute("""
                            CREATE
                            OR REPLACE VIEW vendor_orders AS (
                WITH shipping_products AS (
                    SELECT
                        so.id AS sale_order_id,
                        STRING_AGG(
                            DISTINCT CASE
                                WHEN pt.name ->> 'en_US' = 'Standard delivery' THEN 'SMSA delivery'
                                WHEN pt.name ->> 'en_US' = 'Standard delivery (SPL)' THEN 'SPL delivery'
                                WHEN pt.name ->> 'en_US' = 'Nawel' THEN 'NAWEL delivery'
                                WHEN pt.name ->> 'en_US' = 'Dawaa AlGharbia' THEN 'Dawaa delivery'
                                ELSE NULL
                            END,
                            ', '
                        ) AS shipping_company
                    FROM sale_order_line sol
                    JOIN sale_order so ON sol.order_id = so.id
                    JOIN product_product pp ON sol.product_id = pp.id
                    JOIN product_template pt ON pt.id = pp.product_tmpl_id
                    WHERE pt.name ->> 'en_US' IN (
                        'Standard delivery', 'Standard delivery (SPL)', 'Nawel', 'Dawaa AlGharbia'
                    )
                    GROUP BY so.id
                )
                SELECT
                    sol.id AS id,
                    so.id AS order_id,
                    so.date_order AS order_date,
                    rp.name AS customer_name,
                    rp.mobile AS mobile,
                    sol.product_id,
                    sol.price_unit,
                    sp.shipping_status AS shipping_status,
                    sol.id AS line_id,
                    sp.id AS picking_id,
                    spx.shipping_company,

                    CASE 
                        WHEN spt.code = 'dropship' AND EXISTS (
                            SELECT 1 FROM sale_order_vendor_bill_rel rel
                            JOIN account_move am ON am.id = rel.bill_id
                            WHERE rel.sale_id = so.id AND am.move_type = 'in_invoice' AND am.payment_state = 'paid'
                        )
                        THEN 'done'
                        WHEN spt.code = 'outgoing' THEN sp.state
                        ELSE NULL
                    END AS bill_state

                FROM sale_order_line sol
                JOIN sale_order so ON sol.order_id = so.id
                JOIN res_partner rp ON so.partner_id = rp.id
                LEFT JOIN stock_picking sp ON sp.sale_id = so.id
                LEFT JOIN stock_picking_type spt ON sp.picking_type_id = spt.id
                LEFT JOIN shipping_products spx ON spx.sale_order_id = so.id

                WHERE 
                    (
                        sol.product_warehouse_id IN (
                            SELECT id FROM stock_warehouse WHERE is_vendor_stock = TRUE
                        )
                        OR EXISTS (
                            SELECT 1 FROM stock_route rel
                            WHERE sol.route_id = rel.id
                            AND rel.name->>'en_US' ILIKE ANY (ARRAY['%dawaa dropshipping%', '%dropship dawaa%'])
                        )
                    )
                    AND (
                        spt.code in ('dropship','outgoing')
                        AND COALESCE(sp.has_return, FALSE) = FALSE
                        AND sp.return_id IS NULL
                    )

                GROUP BY
                    sol.id, so.id, so.date_order, rp.name, rp.mobile, sol.product_id,
                    sol.price_unit, sp.shipping_status, sp.id, spt.code, spx.shipping_company
            )
                            """)

    @api.model
    def get_vendor_orders(self):
        """Public method to safely access the view data"""
        return self.search_read([], [])