# -*- coding: utf-8 -*-

from datetime import date
from odoo import fields, models
import logging

_logger = logging.getLogger(__name__)


class SalePerProductReportWizard(models.TransientModel):
    _name = "sale.per.product.report.wizard"
    _description = "Sale Per Product Report Wizard"

    start_date = fields.Datetime(string="Start Date",
                                 help="Specify the start date of the report period.")
    end_date = fields.Datetime(string="End Date", default=date.today(),
                               help="Default value is set to today's date for the report.")
    product_ids = fields.Many2many("product.product", string="Products")

    # company_ids = fields.Many2many("res.company", string="Companies")

    def open_report(self):
        data = {
            'records': self._get_data(),
            'dynamic_columns': self._get_fields_names(),
            'credit_note': self._get_credit_note_summary(),
        }
        return self.env.ref('sale_per_product_report.sale_per_product_report_id').report_action(self, data=data)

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
                product_names.append(f"{product_name} orders")
        return product_names

    def _get_data(self):
        # Filter by product(s)
        if self.product_ids:
            products_list = self.product_ids.mapped('id')
            if len(products_list) > 1:
                products_filter = f"AND pp.id in {tuple(products_list)}"
            else:
                products_filter = f"AND pp.id = '{self.product_ids.id}'"
        else:
            products_filter = ""

        revenue_dynamic_add = [
            f""",SUM(CASE WHEN dynamic_product = 'id{product.id}' THEN revenue ELSE 0 END) AS id{product.id}"""
            for product in self._get_dynamic_fields()]
        orders_dynamic_add = [
            f""",SUM(CASE WHEN dynamic_product = 'id{product.id}' THEN qty_invoiced ELSE 0 END) AS id{product.id}_orders """
            for product in self._get_dynamic_fields()]
        sum_add = [
            f",SUM(coalesce(solv.id{product.id},0)) AS id{product.id},SUM(coalesce(solv.id{product.id}_orders,0)) AS id{product.id}_orders"
            for product in self._get_dynamic_fields()]
        sum_zero_add = [f",0 AS id{product.id},0 AS id{product.id}_orders " for product in self._get_dynamic_fields()]
        plus_add = [f"+ coalesce(id{product.id},0)" for product in self._get_dynamic_fields()]

        var1 = ''.join(revenue_dynamic_add)
        var5 = ''.join(orders_dynamic_add)
        var2 = ''.join(sum_add)
        var3 = ''.join(plus_add)
        var4 = ''.join(sum_zero_add)  #used for secondary product
        _logger.info("start date", self.start_date)

        query = f"""
        WITH SaleOrderLinePrimary AS (
            SELECT 
                so.id,
                MIN(pt.name ->> 'en_US') AS product,
                MIN(pt.categ_id) AS categ_id,
                MIN(pc.name) AS categ_name,
                MIN(sol.product_id) AS product_id,
                MIN(sol.product_uom_qty) AS product_uom_qty,
                MIN(sol.price_unit) AS price_unit,
                MIN(sol.product_uom_qty * sol.price_unit) AS revenue,
                MIN(sol.price_tax) AS price_tax,
                MIN((sol.price_unit * sol.product_uom_qty) - sol.price_subtotal) AS discount
            FROM 
                sale_order_line sol
            JOIN 
                sale_order so ON so.id = sol.order_id 
            JOIN 
                product_product pp ON pp.id = sol.product_id
            JOIN 
                product_template pt ON pt.id = pp.product_tmpl_id
            JOIN
                product_category pc ON pc.id=pt.categ_id    
            LEFT JOIN 
                    account_move am ON so.name = am.invoice_origin AND am.move_type = 'out_refund' AND am.reversed_entry_id IS NOT NULL 
                    and am.state='posted' and amount_to_invoice!=0
            WHERE 
                so.date_order BETWEEN '{self.start_date}' AND '{self.end_date}'
                AND so.state IN ('sent', 'sale')
                AND pt.is_primary IS TRUE  {products_filter}
                AND so.is_replacement = False
                AND am.id IS NULL  -- Exclude orders with credit notes
            GROUP BY
                so.id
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
                sols.id  {var1}{var5}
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
            solp.product,
            solp.categ_name,
            SUM(solp.product_uom_qty) AS qty,
            Min(solp.price_unit) AS price_unit {var2}
           ,SUM(coalesce(solp.price_tax,0) + coalesce(solv.price_tax,0)) AS vat, 
            SUM(coalesce(solp.discount,0) + coalesce(solv.discount,0)) AS product_discount,
            SUM(coalesce(solp.revenue,0) + coalesce(solp.price_tax,0) + coalesce(solv.price_tax,0) - (coalesce(solp.discount,0) + coalesce(solv.discount,0)) {var3}) AS total
        FROM 
            SaleOrderLinePrimary solp
        LEFT JOIN 
            SaleOrderLinePivot solv ON solv.id = solp.id
        GROUP BY 
            solp.product,solp.categ_name
        union
            SELECT
                pt.name ->> 'en_US' AS product_name,
                pc.name::text AS category_name,
                SUM(sol.product_uom_qty) AS quantity,
                MIN(sol.price_unit) AS price_unit {var4},
                SUM(sol.price_tax) AS vat,
                SUM((sol.price_unit * sol.product_uom_qty) - sol.price_subtotal) AS product_discount,
                SUM(sol.product_uom_qty * sol.price_unit + sol.price_tax) AS total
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
            GROUP BY
                pt.name, pc.name;  -- Group by product name and category name
        """
        print("..........", query)
        self.env.cr.execute(query)
        data = self.env.cr.dictfetchall()

        return data

    def _get_credit_note_summary(self):
        query = f"""
            SELECT
                COUNT(am.id) AS credit_note_count,
                SUM(am.amount_total) AS total_credit_value
            FROM
                account_move am
            WHERE
                am.move_type = 'out_refund'
                AND am.reversed_entry_id IS NULL
                AND am.invoice_date BETWEEN '{self.start_date}' AND '{self.end_date}'
                AND am.state = 'posted'
        """
        self.env.cr.execute(query)
        credit_note_summary = self.env.cr.dictfetchall()

        return credit_note_summary[0] if credit_note_summary else {}
