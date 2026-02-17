# -*- coding: utf-8 -*-

from datetime import date
from odoo import fields, models
import logging

_logger = logging.getLogger(__name__)


class FlashReportWizard(models.TransientModel):
    _name = "flash.report.wizard"
    _description = "Flash Report Wizard"

    start_date = fields.Datetime(string="Start Date",
                                 help="Specify the start date of the report period.")
    end_date = fields.Datetime(string="End Date", default=date.today(),
                               help="Default value is set to today's date for the report.")
    # company_ids = fields.Many2many("res.company", string="Companies")

    def open_report(self):
        data = {
            'records': self._get_data(),
            'dynamic_columns': self._get_fields_names(),
        }
        return self.env.ref('flash_report.flash_report_id').report_action(self, data=data)

    def _get_dynamic_fields(self):
        template_ids = self.env['product.template'].search([('is_primary', '=', False)]).ids
        product_ids = self.env['product.product'].search([('product_tmpl_id', 'in', template_ids)])
        return product_ids

    def _get_fields_names(self):
        product_names = []
        for product in self._get_dynamic_fields():
            if product:
                product_template_id = self.env['product.product'].search([('id', '=', product.id)]).product_tmpl_id.id
                product_name = self.env['product.template'].search([('id', '=', product_template_id)]).name
                product_names.append(product_name)
        return product_names

    def _get_data(self):
        revenue_dynamic_add = [
            f""",SUM(CASE WHEN dynamic_product = 'id{product.id}' THEN revenue ELSE 0 END) AS id{product.id}"""
            for product in self._get_dynamic_fields()]
        sum_add = [
            f",SUM(coalesce(solv.id{product.id},0)) AS id{product.id}"
            for product in self._get_dynamic_fields()]
        sum_zero_add = [f",0 AS id{product.id} " for product in self._get_dynamic_fields()]
        plus_add = [f"+ coalesce(id{product.id},0)" for product in self._get_dynamic_fields()]

        var1 = ''.join(revenue_dynamic_add)
        var2 = ''.join(sum_add)
        var3 = ''.join(plus_add)
        var4 = ''.join(sum_zero_add)  # used for secondary product

        query = f"""
        WITH SaleOrderLinePrimary AS (
        SELECT
                            so.id,
            MIN(
                CASE
                    WHEN EXISTS (
                        SELECT 1 FROM sale_order_line sol2
                        JOIN product_product pp2 ON sol2.product_id = pp2.id
                        JOIN product_template pt2 ON pt2.id = pp2.product_tmpl_id
                        WHERE sol2.order_id = sol.order_id AND pt2.name ->> 'en_US'= 'Premium'
                    )
                    THEN pc.name || ' with premium'
                    ELSE pc.name || ' without premium'
                END
            ) AS categ_name,
            SUM(sol.product_uom_qty) AS qty,
            MIN(sol.price_unit) AS price_unit,
            SUM(sol.product_uom_qty * sol.price_unit) AS revenue,
            SUM(sol.product_uom_qty * COALESCE(prop.value_float, 0)) AS cogs,  -- Adjusted COGS calculation
            SUM(sol.price_tax) AS vat,
            SUM((sol.price_unit * sol.product_uom_qty) - sol.price_subtotal) AS discount,
            SUM(CASE WHEN so.payment_method = 'Tamara' THEN so.amount_total ELSE 0 END) AS tamara_payment,
            SUM(CASE WHEN so.payment_method = 'Tabby' THEN so.amount_total ELSE 0 END) AS tabby_payment,
            SUM(CASE WHEN so.payment_method = 'Moyassar' THEN so.amount_total ELSE 0 END) AS moyassar_payment,
            CASE
                WHEN so.partner_id IN (
                    SELECT id FROM res_partner WHERE mobile = '966535513336'
                ) AND NOT EXISTS (
                    SELECT 1 FROM account_move am WHERE am.invoice_origin = so.name AND am.move_type = 'out_invoice' AND am.state = 'posted'
                )
                THEN so.amount_total ELSE 0
            END AS saud_order
        FROM
            sale_order_line sol
        JOIN
            sale_order so ON so.id = sol.order_id
        JOIN
            product_product pp ON pp.id = sol.product_id
        JOIN
            product_template pt ON pt.id = pp.product_tmpl_id
        JOIN
            product_category pc ON pc.id = pt.categ_id
        LEFT JOIN
            account_move am ON so.name = am.invoice_origin AND am.move_type = 'out_refund' AND am.reversed_entry_id IS NOT NULL
        and am.state = 'posted' and amount_to_invoice != 0
        LEFT JOIN
        ir_property prop ON prop.res_id = CONCAT('product.product,', pp.id) AND prop.name = 'standard_price'
        WHERE 
            so.date_order BETWEEN '{self.start_date}' AND '{self.end_date}'
            AND so.state IN ('sent', 'sale')
            AND so.is_replacement = False
            AND pt.is_primary = TRUE
            AND am.id IS NULL  -- Exclude orders with credit notes
        GROUP BY
            so.id, pc.name
    ),
        SaleOrderLineSecondary AS (
            SELECT
                so.id,
                sol.product_id,
                sol.qty_invoiced,
                sol.qty_invoiced * sol.price_unit AS revenue,
                sol.price_tax ,
                (sol.price_unit * sol.product_uom_qty) - sol.price_subtotal AS discount,
                'id' || pp.id::TEXT AS dynamic_product
            FROM
                sale_order_line sol
            JOIN
                sale_order so ON so.id = sol.order_id
            JOIN
                product_product pp ON pp.id = sol.product_id
            JOIN
                product_template pt ON pt.id = pp.product_tmpl_id
            LEFT JOIN
                account_move am ON so.name = am.invoice_origin AND am.move_type = 'out_refund' AND am.reversed_entry_id IS NOT NULL
                and am.state='posted' and amount_to_invoice!=0
            WHERE
                so.date_order BETWEEN '{self.start_date}' AND '{self.end_date}'
                AND so.state IN ('sent', 'sale')
                AND pt.is_primary IS NOT TRUE
                AND so.is_replacement = False
                AND am.id IS NULL  -- Exclude orders with credit notes
        ),
        SaleOrderLinePivot AS (
            SELECT
                sols.id {var1}
               ,SUM(sols.price_tax) AS price_tax,
                SUM(sols.discount) AS discount
                FROM
                SaleOrderLineSecondary sols
            GROUP BY
                sols.id
        ),
        NonPrimaryOnlyOrders AS (
    -- Subquery to identify orders with non-primary products only
    SELECT
        so.id AS order_id
    FROM
        sale_order so
    JOIN
        sale_order_line sol ON so.id = sol.order_id
    JOIN
        product_product pp ON sol.product_id = pp.id
    JOIN
        product_template pt ON pp.product_tmpl_id = pt.id
                JOIN
                product_category pc ON pc.id=pt.categ_id
    LEFT JOIN
            account_move am ON so.name = am.invoice_origin AND am.move_type = 'out_refund' AND am.reversed_entry_id IS NOT NULL
            and am.state='posted' and amount_to_invoice!=0
    WHERE
        so.date_order BETWEEN '{self.start_date}' AND '{self.end_date}'
        AND so.state IN ('sent', 'sale')
        AND am.id IS NULL  -- Exclude orders with credit notes
    GROUP BY
        so.id
    HAVING
        COUNT(CASE WHEN pt.is_primary IS TRUE THEN 1 ELSE NULL END) = 0  -- Only orders with no primary products
        AND COUNT(CASE WHEN pt.is_primary IS NOT TRUE THEN 1 ELSE NULL END) > 0  -- Only orders with non-primary products
)
        SELECT
            solp.categ_name,
            SUM(solp.qty) AS qty,
            MIN(solp.price_unit) AS price_unit {var2},
            SUM(solp.revenue) AS revenue,
            SUM(solp.cogs) AS cogs,  -- Include COGS
            SUM(coalesce(solp.vat,0) + coalesce(solv.price_tax,0)) AS vat,
            SUM(coalesce(solp.discount,0) + coalesce(solv.discount,0)) AS product_discount,
            SUM(coalesce(solp.revenue,0) + coalesce(solp.vat,0) + coalesce(solv.price_tax,0) - (coalesce(solp.discount,0) + coalesce(solv.discount,0))  {var3}) AS total,
            SUM(solp.tamara_payment) AS tamara_payment,
            SUM(solp.tabby_payment) AS tabby_payment,
            SUM(solp.moyassar_payment) AS moyassar_payment,
            MAX(solp.saud_order) AS saud_order
        FROM
            SaleOrderLinePrimary solp
        LEFT JOIN
            SaleOrderLinePivot solv ON solv.id = solp.id
        GROUP BY
            solp.categ_name

        union
            SELECT
                'Premium plan' AS categ_name,
                SUM(sol.product_uom_qty) AS qty,
                MIN(sol.price_unit) AS price_unit {var4} ,
                SUM(sol.product_uom_qty)* MIN(sol.price_unit) AS revenue,
                0 AS cogs,  -- Calculating COGS for Premium plan
                SUM(sol.price_tax) AS vat,
                SUM((sol.price_unit * sol.product_uom_qty) - sol.price_subtotal) AS product_discount,
                SUM(sol.product_uom_qty * sol.price_unit + sol.price_tax) AS total,
                SUM(CASE WHEN so.payment_method = 'Tamara' THEN so.amount_total ELSE 0 END) AS tamara_payment,
                SUM(CASE WHEN so.payment_method = 'Tabby' THEN so.amount_total ELSE 0 END) AS tabby_payment,
                SUM(CASE WHEN so.payment_method = 'Moyassar' THEN so.amount_total ELSE 0 END) AS moyassar_payment,
                0 AS saud_order
                FROM
                sale_order so
            JOIN
                sale_order_line sol ON so.id = sol.order_id
            JOIN
                product_product pp ON sol.product_id = pp.id
            JOIN
                product_template pt ON pp.product_tmpl_id = pt.id
            JOIN
                product_category pc ON pt.categ_id = pc.id
            JOIN
                NonPrimaryOnlyOrders npo ON so.id = npo.order_id
            WHERE
                so.date_order BETWEEN '{self.start_date}' AND '{self.end_date}'
                AND so.state IN ('sent', 'sale')
                AND pt.is_primary IS NOT TRUE
                AND so.is_replacement = False
                AND pt.name ->> 'en_US'= 'Premium'
            GROUP BY
                pt.name, pc.name;  -- Group by product name and category name     
        """
        print(query)
        self.env.cr.execute(query)
        data = self.env.cr.dictfetchall()

        return data
