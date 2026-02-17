# -*- coding: utf-8 -*-
###############################################################################
#
# Cybrosys Technologies Pvt. Ltd.
#
# Copyright (C) 2024-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
# Author: Ayana KP (odoo@cybrosys.com)
#
# You can modify it under the terms of the GNU AFFERO
# GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
# You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
# (AGPL v3) along with this program.
# If not, see <http://www.gnu.org/licenses/>.
#
###############################################################################
import io
import json
from datetime import date, datetime

import pytz
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models

try:
    from odoo.tools.misc import xlsxwriter
except ImportError:
    import xlsxwriter


class SalesReport(models.Model):
    """Model for generating sales reports.
    Methods:
        sale_report : Generate a sales report based on the provided option.
        get_filter :This method relies on the 'get_filter_data' method to
        retrieve filter data based on the provided option. It then formats the
        filter data and returns a dictionary of filters to apply to the sales
        report.
        get_filter_data:This method relies on the 'get_filter_data' method to
        retrieve filter data based on the provided option. It then formats the
        filter data and returns a dictionary of filters to apply to the sales
        report.
        create : Create a new record for the current model.
        write : Override the write method to perform additional actions when
        updating a record.
        _get_report_sub_lines: Generates sub-lines for a sales report based
        on the given report type and date rangeand append to report_sub_lines.
        _get_report_total_value : Retrieves the main lines of a report based on
        the report type in data.
        get_sale_xlsx_report:Generate a sales report in XLSX format based on
        the specified filters. """
    _name = "sales.report"
    _description = "Generate Sales Report"

    def _default_date_from(self):
        """Default to the first day of the current month."""
        today = date.today()
        return datetime.combine(today.replace(day=1), datetime.min.time())

    def _default_date_to(self):
        """Default to the last day of the current month."""
        today = date.today()
        first_day_next_month = today.replace(day=1) + relativedelta(months=1)
        last_day_of_month = first_day_next_month - relativedelta(days=1)
        return datetime.combine(last_day_of_month, datetime.max.time())

    sale_report = fields.Char(
        string="Sale Report",
        help="The generated sales report"
    )
    date_from = fields.Datetime(
        string="Start Date",
        help="The starting date for the report",
        default=_default_date_from
    )
    date_to = fields.Datetime(
        string="End Date",
        help="The ending date for the report",
        default=_default_date_to
    )
    report_type = fields.Selection([
        ('report_by_order', 'Report By Order'),
        ('report_by_order_detail', 'Report By Order Detail'),
        ('report_by_product', 'Report By Product'),
        ('report_by_categories', 'Report By Categories'),
        ('report_by_salesperson', 'Report By Sales Person'),
        ('report_by_state', 'Report By State')], string='Report Type',
        default='report_by_order', help="Select the type of report to generate")

    @api.model
    def sale_report(self, option):
        """Generate a sales report based on the provided option."""
        report_values = self.env['sales.report'].browse(option[0])
        data = {
            'report_type': report_values.report_type,
            'model': self,
        }
        if report_values.date_from:
            data.update({
                'date_from': report_values.date_from,
            })
        if report_values.date_to:
            data.update({
                'date_to': report_values.date_to,
            })
        return {
            'name': "Sale Orders",
            'type': 'ir.actions.client',
            'tag': 'sales_report',
            'orders': data,
            'filters': self.get_filter(option, report_values.date_from, report_values.date_to),
            'report_lines': self._get_report_values(data).get('SALE'),
            'report_main_line': self._get_report_values(data).get('sale_main'),
        }

    def get_filter(self, option, date_from, date_to):
        """ This method relies on the 'get_filter_data' method to retrieve
        filter data based on the provided option. It then formats the filter
        data and returns a dictionary of filters to apply to the sales
        report."""
        data = self.get_filter_data(option)
        filters = {}
        if data.get('report_type') == 'report_by_order':
            filters['report_type'] = 'Report By Order'
        elif data.get('report_type') == 'report_by_order_detail':
            filters['report_type'] = 'Report By Order Detail'
        elif data.get('report_type') == 'report_by_product':
            filters['report_type'] = 'Report By Product'
        elif data.get('report_type') == 'report_by_categories':
            filters['report_type'] = 'Report By Categories'
        elif data.get('report_type') == 'report_by_salesperson':
            filters['report_type'] = 'Report By Sales Person'
        elif data.get('report_type') == 'report_by_state':
            filters['report_type'] = 'Report By State'
        else:
            filters['report_type'] = 'report_by_order'
        if date_from:
            filters['date_from'] = date_from
        if date_to:
            filters['date_to'] = date_to
        return filters

    def get_filter_data(self, option):
        """ This method relies on the 'sales.report' model to retrieve the
        sales report values."""
        default_filters = {}
        report = self.env['sales.report'].browse(option[0])
        filter_dict = {
            'report_type': report.report_type,
        }
        filter_dict.update(default_filters)
        return filter_dict

    def _get_report_sub_lines(self, data, report, date_from, date_to):
        """ Generates sublines for a sales report based on the given report
        type and date range and append to report_sub_lines"""
        # Convert user-provided dates to UTC
        start_date_utc = None
        end_date_utc = None
        user_tz = self.env.context.get('tz')
        if date_from:
            start_date_utc = pytz.timezone(user_tz).localize(date_from).astimezone(pytz.utc)
        if date_to:
            end_date_utc = pytz.timezone(user_tz).localize(date_to).astimezone(pytz.utc)
        report_sub_lines = []
        if data.get('report_type') == 'report_by_order':
            query = ''' WITH primary_products AS (SELECT so.id                    AS sale_order_id,
                                                         MIN(pt.name ->> 'en_US') AS primary_product
                                                  FROM sale_order AS so
                                                           INNER JOIN
                                                       sale_order_line AS sol ON so.id = sol.order_id
                                                           INNER JOIN
                                                       product_product AS pp ON sol.product_id = pp.id
                                                           INNER JOIN
                                                       product_template AS pt ON pp.product_tmpl_id = pt.id
                                                  WHERE pt.is_primary = True
                                                  GROUP BY so.id),
                             non_primary_products AS (SELECT so.id                                      AS sale_order_id,
                                                             MAX(CASE
                                                                     WHEN pt.name ->> 'en_US' = 'Premium' AND
                                                                 pt.is_primary = False THEN 'Premium'

                        ELSE NULL
                    END) AS package,
                                                             SUM(CASE
                                                                     WHEN pt.name ->> 'en_US' = 'Premium' THEN 1
                                                                     ELSE 0
                                                                 END)                                   AS premium_count,
                                                             SUM(CASE
                                                                     WHEN pt.name ->> 'en_US' != 'Premium' THEN 1
                                                                     ELSE 0
                                                                 END)                                   AS non_premium_count
                                                      FROM sale_order AS so
                                                               INNER JOIN
                                                           sale_order_line AS sol ON so.id = sol.order_id
                                                               INNER JOIN
                                                           product_product AS pp ON sol.product_id = pp.id
                                                               INNER JOIN
                                                           product_template AS pt ON pp.product_tmpl_id = pt.id
                                                      WHERE pt.is_primary = False
                                                      GROUP BY so.id)

                        SELECT so.id,
                               so.name                                                                      AS number,
                               ((so.date_order AT TIME ZONE 'UTC') AT TIME ZONE 'Asia/Riyadh')              AS date_order,
                               so.partner_id,
                               so.amount_total,
                               so.user_id,
                               res_partner.name                                                             AS customer,
                               res_partner.mobile                                                           AS customer_mobile,
                               SUM(sale_order_line.product_uom_qty),
                               pp.primary_product                                                           AS products,
                               ((MIN(sp.delivery_date_smsa) AT TIME ZONE 'UTC') AT TIME ZONE 'Asia/Riyadh') AS date_done,
                               MIN(sp.awb_number)                                                           AS awb_number,
                               CASE
                                   WHEN MIN(sp.delivery_date_smsa) IS NOT NULL THEN 'done'
                                   ELSE 'not delivered' END                                                 AS state,
                               npp.package,
                               CASE
                                   WHEN npp.premium_count > 0 AND npp.non_premium_count = 0 THEN 'premium_alone'
                                   ELSE 'mixed'
                                   END                                                                      AS product_type
                        FROM sale_order AS so
                                 INNER JOIN
                             res_partner ON so.partner_id = res_partner.id
                                 INNER JOIN
                             sale_order_line ON so.id = sale_order_line.order_id
                                 LEFT JOIN
                             stock_picking sp ON so.id = sp.sale_id
                                 LEFT JOIN
                             primary_products pp ON so.id = pp.sale_order_id
                                 LEFT JOIN
                non_primary_products npp ON so.id = npp.sale_order_id
                    '''
            term = 'Where '
            if data.get('date_from'):
                query += "Where so.date_order >= '%s' " % start_date_utc
                term = 'AND '
            if data.get('date_to'):
                query += term + "so.date_order <= '%s' " % end_date_utc
            if start_date_utc and end_date_utc:
                query += "AND so.company_id = '%s' AND so.invoice_status='invoiced' AND so.is_replacement = False" % self.env.company.id
            else:
                query += "Where so.company_id = '%s' AND so.invoice_status='invoiced' AND so.is_replacement = False " % self.env.company.id
            query += """ GROUP BY
                        so.user_id, res_partner.name, res_partner.mobile,
                        so.partner_id, so.date_order, pp.primary_product, so.name, so.amount_total, so.id, npp.package, npp.premium_count, npp.non_premium_count
                    HAVING
                        pp.primary_product IS NOT NULL OR npp.premium_count > 0 order by so.date_order """
            self._cr.execute(query)
            print(query)
            report_by_order = self._cr.dictfetchall()
            report_sub_lines.append(report_by_order)
        elif data.get('report_type') == 'report_by_order_detail':
            query = f'''WITH refund_lines AS (
                        SELECT
                            am.invoice_origin,
                            aml.product_id,
                            aml.price_unit AS refund_price,
                            pt.name ->> 'en_US' AS product_name
                        FROM
                            account_move_line aml
                        JOIN
                            account_move am ON aml.move_id = am.id
                        JOIN
                            product_product pp ON aml.product_id = pp.id
                        JOIN
                            product_template pt ON pp.product_tmpl_id = pt.id
                        WHERE
                            am.move_type = 'out_refund'
                            AND aml.parent_state = 'posted'
                        ),                   
                        primary_products AS (
                            SELECT
                                so.id AS sale_order_id,
                                MIN(pt.name ->> 'en_US') AS primary_product,
                                MIN(sol.price_unit) AS price_unit
                            FROM
                                sale_order AS so
                            INNER JOIN
                                sale_order_line AS sol ON so.id = sol.order_id
                            INNER JOIN
                                product_product AS pp ON sol.product_id = pp.id
                            INNER JOIN
                                product_template AS pt ON pp.product_tmpl_id = pt.id
                            WHERE
                                pt.is_primary = True
                            GROUP BY
                                so.id
                        ),
                        
                        non_primary_products AS (
                            SELECT
                                so.id AS sale_order_id,
                                -- Premium product
                                CASE
                                    WHEN MAX(CASE WHEN rl.product_name = 'Premium' THEN 1 ELSE 0 END) = 1 OR MAX(CASE WHEN rl.invoice_origin IS NOT NULL THEN 1 ELSE 0 END) = 1  -- RIN exists for order
                                    THEN MAX(CASE WHEN rl.product_name = 'Premium' THEN rl.refund_price ELSE NULL END)
                                    ELSE MAX(CASE WHEN pt.name ->> 'en_US' = 'Premium' THEN sol.price_unit ELSE NULL END)
                                END AS Premium,
                        
                                -- Basic Package (placeholder - no specific product mapped)
                                NULL AS Basic_Package,
                        
                                -- Tamara
                                CASE
                                    WHEN MAX(CASE WHEN rl.product_name = 'Tamara' THEN 1 ELSE 0 END) = 1 OR MAX(CASE WHEN rl.invoice_origin IS NOT NULL THEN 1 ELSE 0 END) = 1  -- RIN exists for order
                                    THEN MAX(CASE WHEN rl.product_name = 'Tamara' THEN rl.refund_price ELSE NULL END)
                                    ELSE MAX(CASE WHEN pt.name ->> 'en_US' = 'Tamara' THEN sol.price_unit ELSE NULL END)
                                END AS Tamara,
                        
                                -- Tabby
                                CASE
                                    WHEN MAX(CASE WHEN rl.product_name = 'Tabby' THEN 1 ELSE 0 END) = 1 OR MAX(CASE WHEN rl.invoice_origin IS NOT NULL THEN 1 ELSE 0 END) = 1  -- RIN exists for order
                                    THEN MAX(CASE WHEN rl.product_name = 'Tabby' THEN rl.refund_price ELSE NULL END)
                                    ELSE MAX(CASE WHEN pt.name ->> 'en_US' = 'Tabby' THEN sol.price_unit ELSE NULL END)
                                END AS Tabby,
                        
                                -- Moyassar
                                CASE
                                    WHEN MAX(CASE WHEN rl.product_name = 'Moyassar' THEN 1 ELSE 0 END) = 1 OR MAX(CASE WHEN rl.invoice_origin IS NOT NULL THEN 1 ELSE 0 END) = 1  -- RIN exists for order
                                    THEN MAX(CASE WHEN rl.product_name = 'Moyassar' THEN rl.refund_price ELSE NULL END)
                                    ELSE MAX(CASE WHEN pt.name ->> 'en_US' = 'Moyassar' THEN sol.price_unit ELSE NULL END)
                                END AS Moyassar,
                        
                                -- Discount (using SUM for multiple discount lines)
                                CASE
                                    WHEN MAX(CASE WHEN rl.product_name = 'Discount' THEN 1 ELSE 0 END) = 1 OR MAX(CASE WHEN rl.invoice_origin IS NOT NULL THEN 1 ELSE 0 END) = 1  -- RIN exists for order
                                    THEN SUM(CASE WHEN rl.product_name = 'Discount' THEN rl.refund_price ELSE 0 END)
                                    ELSE SUM(CASE WHEN pt.name ->> 'en_US' = 'Discount' THEN sol.price_unit ELSE 0 END)
                                END AS Discount,
                        
                                -- discount_referral (using SUM for multiple discount lines)
                                CASE
                                    WHEN MAX(CASE WHEN rl.product_name = 'discount_referral' THEN 1 ELSE 0 END) = 1 OR MAX(CASE WHEN rl.invoice_origin IS NOT NULL THEN 1 ELSE 0 END) = 1  -- RIN exists for order
                                    THEN SUM(CASE WHEN rl.product_name = 'discount_referral' THEN rl.refund_price ELSE 0 END)
                                    ELSE SUM(CASE WHEN pt.name ->> 'en_US' = 'discount_referral' THEN sol.price_unit ELSE 0 END)
                                END AS discount_referral,
                        
                                -- Needles
                                CASE
                                    WHEN MAX(CASE WHEN rl.product_name = 'Needles Head (45pcs)' THEN 1 ELSE 0 END) = 1 OR MAX(CASE WHEN rl.invoice_origin IS NOT NULL THEN 1 ELSE 0 END) = 1  -- RIN exists for order
                                    THEN MAX(CASE WHEN rl.product_name = 'Needles Head (45pcs)' THEN rl.refund_price ELSE NULL END)
                                    ELSE MAX(CASE WHEN pt.name ->> 'en_US' = 'Needles Head (45pcs)' THEN sol.price_unit ELSE NULL END)
                                END AS needles,
                                -- needles
                                CASE
                                    WHEN MAX(CASE WHEN rl.product_name = 'Alborg(Basic package)' THEN 1 ELSE 0 END) = 1 OR MAX(CASE WHEN rl.invoice_origin IS NOT NULL THEN 1 ELSE 0 END) = 1  -- RIN exists for order
                                    THEN MAX(CASE WHEN rl.product_name = 'Alborg(Basic package)' THEN rl.refund_price ELSE NULL END)
                                    ELSE MAX(CASE WHEN pt.name ->> 'en_US' = 'Alborg(Basic package)' THEN sol.price_unit ELSE NULL END)
                                END AS alborg_basic_package,
                                -- Alborg(Full package)
                                CASE
                                    WHEN MAX(CASE WHEN rl.product_name = 'Alborg(Full package)' THEN 1 ELSE 0 END) = 1 OR MAX(CASE WHEN rl.invoice_origin IS NOT NULL THEN 1 ELSE 0 END) = 1  -- RIN exists for order
                                    THEN MAX(CASE WHEN rl.product_name = 'Alborg(Full package)' THEN rl.refund_price ELSE NULL END)
                                    ELSE MAX(CASE WHEN pt.name ->> 'en_US' = 'Alborg(Full package)' THEN sol.price_unit ELSE NULL END)
                                END AS alborg_full_package,
                                -- Delivery price
                                CASE
                                    WHEN MAX(CASE WHEN rl.product_name IN ('Standard delivery', 'Standard delivery (SPL)', 'Nawel') THEN 1 ELSE 0 END) = 1  OR MAX(CASE WHEN rl.invoice_origin IS NOT NULL THEN 1 ELSE 0 END) = 1  -- RIN exists for order
                                    THEN MAX(CASE WHEN rl.product_name IN ('Standard delivery', 'Standard delivery (SPL)', 'Nawel') THEN rl.refund_price ELSE NULL END)
                                    ELSE MAX(CASE WHEN pt.name ->> 'en_US' IN ('Standard delivery', 'Standard delivery (SPL)', 'Nawel') THEN sol.price_unit ELSE 0 END)
                                END AS delivery_price,
                        
                                -- Modified shipping company field to handle multiple shipping products
                                STRING_AGG(
                                    DISTINCT CASE
                                        WHEN pt.name ->> 'en_US' = 'Standard delivery' THEN 'SMSA delivery'
                                        WHEN pt.name ->> 'en_US' = 'Standard delivery (SPL)' THEN 'SPL delivery'
                                        WHEN pt.name ->> 'en_US' = 'Nawel' THEN 'NAWEL delivery'
                                        ELSE NULL
                                    END,
                                    ', '
                                ) FILTER (WHERE CASE
                                    WHEN pt.name ->> 'en_US' = 'Standard delivery' THEN 'SMSA delivery'
                                    WHEN pt.name ->> 'en_US' = 'Standard delivery (SPL)' THEN 'SPL delivery'
                                    WHEN pt.name ->> 'en_US' = 'Nawel' THEN 'NAWEL delivery'
                                    ELSE NULL
                                END IS NOT NULL) AS shipping_company,
                        
                                -- Counts
                                SUM(CASE WHEN pt.name ->> 'en_US' = 'Premium' THEN 1 ELSE 0 END) AS premium_count,
                                SUM(CASE WHEN pt.name ->> 'en_US' != 'Premium' THEN 1 ELSE 0 END) AS non_premium_count
                            FROM
                                sale_order_line AS sol
                            INNER JOIN
                                sale_order AS so ON so.id = sol.order_id
                            INNER JOIN
                                product_product AS pp ON sol.product_id = pp.id
                            INNER JOIN
                                product_template AS pt ON pp.product_tmpl_id = pt.id
                            LEFT JOIN refund_lines rl ON
                                rl.product_id = pp.id AND
                                rl.invoice_origin = so.name
                            WHERE
                                pt.is_primary = False
                            GROUP BY
                                so.id
                        ),
                        invoice_data AS (
                            SELECT
                                am.invoice_origin,
                                am.name AS invoice_number,
                                am.amount_total AS invoice_amount_total,
                                rp.name AS partner_name,  -- Add partner name for invoices
                                am.invoice_date ,  -- Add invoice_date for invoices
                                am.move_type ,  -- Add move_type for invoices
                                am.amount_tax ,  -- Add amount_tax for invoices
                                CASE
                                    WHEN am.move_type = 'out_refund' THEN am.ref
                                    ELSE NULL
                                END AS refund_reason,
                                CASE
                                    WHEN am.move_type = 'out_refund' AND am.amount_total != so.amount_total THEN True
                                    ELSE False
                                END AS premium_refund,
                                -- Add flag for shipping partners
                                CASE 
                                    WHEN rp.name IN ('SMSA', 'SPL', 'Nawel') THEN TRUE 
                                    ELSE FALSE END AS is_shipping_partner
                            FROM
                                account_move am 
                            INNER JOIN
                                res_partner rp ON am.partner_id = rp.id  -- Join to get partner name    
                            LEFT JOIN
                                sale_order so ON so.name = am.invoice_origin
                            WHERE
                                am.state != 'cancel'
                            GROUP BY
                                am.invoice_origin, am.name, am.amount_total, rp.name, am.invoice_date, am.move_type, am.ref,so.amount_total,am.amount_tax
                        ),
                        delivery_data AS (
                            SELECT
                                sp.sale_id,
                                MIN(sp.delivery_address) as delivery_address ,
                                ((MIN(sp.delivery_date_smsa) AT TIME ZONE 'UTC') AT TIME ZONE 'Asia/Riyadh')AS date_done,
                                STRING_AGG(sp.state, ', ') AS state
                            FROM
                                stock_picking sp
                            GROUP BY
                                sp.sale_id
                        ),
                        cost_data AS (
                                SELECT
                                    sp.sale_id AS sale_order_id,
                                    SUM(CASE
                                        WHEN aa.code='400001'
                                        THEN aml.balance
                                        ELSE 0
                                    END) AS cost_of_order
                                FROM
                                    account_move_line aml
                                JOIN
                                    account_move am ON aml.move_id = am.id
                                JOIN
                                    stock_picking sp ON am.stock_picking_id = sp.id
                                JOIN
                                account_account aa ON aml.account_id = aa.id    
                                GROUP BY
                                    sp.sale_id
                            ),
                                                            shipping_companies AS (
                                SELECT
                                    so.id AS sale_order_id,
                                    STRING_AGG(sc.name, ', ') AS shipping_company
                                FROM
                                    sale_order_shipping_company_rel rel
                                JOIN
                                    sale_order so ON rel.sale_order_id = so.id
                                JOIN
                                    shipping_company sc ON rel.shipping_company_id = sc.id
                                GROUP BY
                                    so.id
                            )
                        SELECT
                            so.id,
                            so.name AS number,
                            res_partner.name AS partner_name,  -- Add partner name
                            res_partner.mobile AS customer_mobile,
                            so.is_replacement AS is_replacement,
                            ((so.date_order AT TIME ZONE 'UTC') AT TIME ZONE 'Asia/Riyadh') AS date_order,
                            CASE
                                WHEN MAX(CASE WHEN idata.move_type = 'out_refund' THEN 1 ELSE 0 END) = 1
                                THEN MAX(idata.invoice_amount_total)
                                ELSE so.amount_total
                            END AS amount_total,
                            so.payment_method,
                            so.payment_id,
                            SUM(sale_order_line.product_uom_qty) AS total_quantity,
                            pp.primary_product AS products,
                            pp.price_unit AS primary_price_unit,
                            (SELECT SUM(sol2.price_unit)
                            FROM sale_order_line sol2
                            JOIN product_product pp2 ON sol2.product_id = pp2.id
                            JOIN product_template pt2 ON pp2.product_tmpl_id = pt2.id
                            JOIN product_category pc ON pt2.categ_id = pc.id
                            WHERE sol2.order_id = so.id AND pc.name ilike '%side effects%') AS side_effect_product_price,
                            dd.date_done,
                            dd.state,
                            dd.delivery_address,
                            npp.Premium,
                            npp.Basic_Package,
                            npp.Tamara,
                            npp.Tabby,
                            npp.Moyassar,
                            npp.Discount AS discount,
                            npp.discount_referral AS discount_referral,
                            npp.delivery_price AS delivery_fee,
                            sc.shipping_company AS delivery_company,  -- Changed to use shipping_companies CTE
                            npp.needles AS needles,
                            npp.alborg_basic_package AS alborg_basic_package,
                            npp.alborg_full_package AS alborg_full_package,

                            CASE
                                WHEN MAX(CASE WHEN idata.move_type = 'out_refund' THEN 1 ELSE 0 END) = 1
                                THEN MAX(idata.amount_tax)
                                ELSE so.amount_tax
                            END AS amount_tax,
                            idata.invoice_number,
                            idata.invoice_date,
                            idata.partner_name as invoice_partner,
                            idata.invoice_amount_total,
                            idata.refund_reason,
                            idata.premium_refund,
                            0 AS reorder,
                            CASE
                            WHEN MAX(CASE WHEN idata.is_shipping_partner THEN 1 ELSE 0 END) = 1
                            THEN 0  -- Force cost to 0 if any related invoice is from shipping partner
                            ELSE cd.cost_of_order
                            END AS cost_of_order  -- Modified cost field
                        FROM
                            sale_order AS so
                        INNER JOIN
                            res_partner ON so.partner_id = res_partner.id
                        INNER JOIN
                            sale_order_line ON so.id = sale_order_line.order_id
                        LEFT JOIN
                            primary_products pp ON so.id = pp.sale_order_id
                        LEFT JOIN
                            non_primary_products npp ON so.id = npp.sale_order_id
                        LEFT JOIN
                            invoice_data idata ON so.name = idata.invoice_origin AND idata.invoice_date >= '{start_date_utc}' AND idata.invoice_date <= '{end_date_utc}'
                        LEFT JOIN
                            delivery_data dd ON so.id = dd.sale_id 

                        LEFT JOIN
                            cost_data cd ON so.id = cd.sale_order_id  -- Join with cost_data CTE to get cost of each sale order    
                        LEFT JOIN
                            shipping_companies sc ON so.id = sc.sale_order_id  -- Join with shipping_companies CTE    
                                '''
            term = 'WHERE '

            # Apply date filters
            # Apply date filters
            if data.get('date_from') and data.get('date_to'):
                query += f"""
                    {term} (
                        -- Case 1: Orders in date range
                        so.date_order BETWEEN '{start_date_utc}' AND '{end_date_utc}'

                        -- Case 2: Refunds in date range
                        OR (
                            idata.move_type = 'out_refund' 
                            AND idata.invoice_date BETWEEN '{start_date_utc}' AND '{end_date_utc}'
                        )

                        -- Case 3: Compensation invoices to shipping companies
                        OR (
                            idata.move_type = 'out_invoice'
                            AND idata.invoice_date BETWEEN '{start_date_utc}' AND '{end_date_utc}'
                            AND idata.partner_name IN ('SMSA', 'SPL', 'Nawel')
                        )
                    )
                """
                term = 'AND'
            elif data.get('date_from'):
                query += f"""
                    {term} (
                        so.date_order >= '{start_date_utc}'
                        OR (
                            idata.move_type = 'out_refund'
                            AND idata.invoice_date >= '{start_date_utc}'
                        )
                        OR (
                            idata.move_type = 'out_invoice'
                            AND idata.invoice_date >= '{start_date_utc}'
                            AND idata.partner_name IN ('SMSA', 'SPL', 'Nawel')
                        )
                    )
                """
                term = 'AND'
            elif data.get('date_to'):
                query += f"""
                    {term} (
                        so.date_order <= '{end_date_utc}'
                        OR (
                            idata.move_type = 'out_refund'
                            AND idata.invoice_date <= '{end_date_utc}'
                        )
                        OR (
                            idata.move_type = 'out_invoice'
                            AND idata.invoice_date <= '{end_date_utc}'
                            AND idata.partner_name IN ('SMSA', 'SPL', 'Nawel')
                        )
                    )
                """

            else:
                query += "Where so.company_id = '%s' AND so.invoice_status IN ('invoiced', 'to invoice')  " % self.env.company.id
            query += """ 
                    GROUP BY so.id,so.name,so.date_order,so.amount_total,res_partner.mobile,res_partner.name,pp.primary_product,pp.price_unit,
                            dd.date_done,dd.state,dd.delivery_address,npp.Premium,npp.Basic_Package,npp.Tamara,npp.Tabby,npp.Moyassar,npp.Discount,npp.discount_referral,
                            npp.delivery_price,npp.shipping_company,npp.needles,npp.alborg_basic_package,npp.alborg_full_package,so.amount_tax,idata.invoice_number,
                            idata.invoice_amount_total,idata.refund_reason,npp.premium_count, cd.cost_of_order,idata.partner_name,idata.invoice_date,idata.premium_refund,sc.shipping_company
                        HAVING
                            pp.primary_product IS NOT NULL OR npp.premium_count > 0
                        ORDER BY
                            so.date_order; """
            self._cr.execute(query)
            report_by_order_details = self._cr.dictfetchall()
            report_sub_lines.append(report_by_order_details)
        elif data.get('report_type') == 'report_by_product':
            query = '''SELECT so.id,
                              so.date_order,
                              product_template.name as product,
                              product_category.name as category,
                              product_product.default_code,
                              so_line.product_uom_qty,
                              so.amount_total,
                              so.name               as number
                       From sale_order as so
                                inner join sale_order_line as so_line on
                           so.id = so_line.order_id
                                inner join product_product ON
                           so_line.product_id = product_product.id
                                inner join
                            product_template ON product_product.product_tmpl_id =
                                                product_template.id
                                inner join product_category on
                           product_category.id = product_template.categ_id
                       Where 1 = 1 '''

            if data.get('date_from'):
                query += "AND so.date_order >= '%s' " % data.get('date_from')
            if data.get('date_to'):
                query += " AND so.date_order <= '%s' " % data.get('date_to')
            query += "AND so.company_id = '%s' " % self.env.company.id
            query += ("group by so.id,so.date_order,product_template.name,"
                      "product_category.name,product_product.default_code,"
                      "so_line.product_uom_qty")
            self._cr.execute(query)
            report_by_product = self._cr.dictfetchall()
            report_sub_lines.append(report_by_product)
        elif data.get('report_type') == 'report_by_categories':
            query = '''select product_category.name,
                              sum(so_line.product_uom_qty) as qty,
                              sum(so_line.price_subtotal)  as
                                                              amount_total
                       from sale_order_line as so_line
                                inner join
                            product_template on so_line.product_id = product_template.id
                                inner join product_category on product_category.id =
                                                               product_template.categ_id
                                inner join sale_order on so_line.order_id
                           = sale_order.id '''
            term = 'Where '
            if data.get('date_from'):
                query += "Where sale_order.date_order >= '%s' " % data.get(
                    'date_from')
                term = 'AND '
            if data.get('date_to'):
                query += term + "sale_order.date_order <= '%s' " % data.get(
                    'date_to')
            query += "AND sale_order.company_id = '%s' " % self.env.company.id
            query += "group by product_category.name"
            self._cr.execute(query)
            report_by_categories = self._cr.dictfetchall()
            report_sub_lines.append(report_by_categories)
        elif data.get('report_type') == 'report_by_salesperson':
            query = '''
                    select res_partner.name,
                           sum(sale_order_line.product_uom_qty) as qty,
                           sum(sale_order_line.price_subtotal)  as amount,
                           count(so.id) as
                    order
                    from sale_order as so
                        inner join res_users
                    on so.user_id = res_users.id
                        inner join res_partner on res_users.partner_id = res_partner.id
                        inner join sale_order_line on so.id = sale_order_line.order_id '''
            term = 'Where '
            if data.get('date_from'):
                query += "Where so.date_order >= '%s' " % data.get('date_from')
                term = 'AND '
            if data.get('date_to'):
                query += term + "so.date_order <= '%s' " % data.get('date_to')
            query += "AND so.company_id = '%s' " % self.env.company.id
            query += "group by res_partner.name"
            self._cr.execute(query)
            report_by_salesperson = self._cr.dictfetchall()
            report_sub_lines.append(report_by_salesperson)
        elif data.get('report_type') == 'report_by_state':
            query = '''
                    select so.state,
                           count(so.id),
                           sum(sale_order_line.product_uom_qty) as qty,
                           sum(sale_order_line.price_subtotal)  as amount
                    from sale_order as so
                             inner join sale_order_line on so.id = sale_order_line.order_id '''
            term = 'Where '
            if data.get('date_from'):
                query += "Where so.date_order >= '%s' " % data.get('date_from')
                term = 'AND '
            if data.get('date_to'):
                query += term + "so.date_order <= '%s' " % data.get('date_to')
            query += "AND so.company_id = '%s' " % self.env.company.id
            query += "group by so.state"
            self._cr.execute(query)
            report_by_state = self._cr.dictfetchall()
            report_sub_lines.append(report_by_state)
        return report_sub_lines

    def _get_report_total_value(self, data, report):
        """Retrieves the main lines of a report based on the report type in 
        data."""
        report_main_lines = []
        if data.get('report_type') == 'report_by_order':
            self._cr.execute('''
                             select count(so.id) as
                             order, sum (so.amount_total) as amount
                             from sale_order as so
                             ''')
            report_by_order = self._cr.dictfetchall()
            report_main_lines.append(report_by_order)
        elif data.get('report_type') == 'report_by_order_detail':
            self._cr.execute('''
                             select count(so_line.id) as
                             order, sum (so_line.price_subtotal) as total
                             from sale_order_line as so_line ''')
            report_by_order_detail = self._cr.dictfetchall()
            report_main_lines.append(report_by_order_detail)
        elif data.get('report_type') == 'report_by_product':
            self._cr.execute('''
                             select count(so_line.product_id) as
                             order, sum (so_line.price_subtotal)
                                 as amount
                             from sale_order_line as so_line ''')
            report_by_product = self._cr.dictfetchall()
            report_main_lines.append(report_by_product)
        else:
            report_main_lines = False
        return report_main_lines

    def _get_report_values(self, data):
        """ Generate a dictionary of report values based on the input
        data dictionary."""
        docs = data['model']
        date_from = data.get('date_from')
        date_to = data.get('date_to')
        if data['report_type'] == 'report_by_order_detail':
            report = ['Report By Order Detail']
        elif data['report_type'] == 'report_by_product':
            report = ['Report By Product']
        elif data['report_type'] == 'report_by_categories':
            report = ['Report By Categories']
        elif data['report_type'] == 'report_by_salesperson':
            report = ['Report By Sales Person']
        elif data['report_type'] == 'report_by_state':
            report = ['Report By State']
        else:
            report = ['Report By Order']
        report_res_total = self._get_report_total_value(data, report)
        if data.get('report_type'):
            report_res = \
                self._get_report_sub_lines(data, report, date_from, date_to)[0]
        else:
            report_res = self._get_report_sub_lines(data, report, date_from,
                                                    date_to)
        if data.get('report_type') == 'report_by_order':
            report_res_total = self._get_report_total_value(data, report)[0]
        return {
            'doc_ids': self.ids,
            'docs': docs,
            'SALE': report_res,
            'sale_main': report_res_total,
        }

    def get_sale_xlsx_report(self, data, response, report_data, dfrm_data):
        """Generate a sales report in XLSX format based on the specified
        filters."""
        report_data_main = json.loads(report_data)
        output = io.BytesIO()
        filters = json.loads(data)
        dfr_data = json.loads(dfrm_data)
        f_date = dfr_data.get('filters')
        date_from = f_date.get('date_from')
        t_date = dfr_data.get('filters')
        date_to = t_date.get('date_to')
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet()
        head = workbook.add_format({'align': 'center', 'bold': True,
                                    'font_size': '20px'})
        heading = workbook.add_format(
            {'align': 'center', 'bold': True, 'font_size': '10px',
             'border': 2,
             'border_color': 'black'})
        txt_l = workbook.add_format(
            {'align': 'center', 'font_size': '10px', 'border': 1, 'bold': True})
        sheet.merge_range('A2:H3',
                          'Sales Report',
                          head)
        if report_data_main:
            if filters.get('report_type') == 'report_by_order':
                sheet.merge_range('B5:D5', 'Report By Order', txt_l)
                if filters.get('date_from'):
                    sheet.write('A6', 'FROM DATE :', txt_l)
                    sheet.write('B6', date_from, txt_l)
                if filters.get('date_to'):
                    sheet.write('C6', 'TO DATE :', txt_l)
                    sheet.write('D6', date_to, txt_l)
                sheet.write('A7', 'Sale', heading)
                sheet.write('B7', 'Date Order', heading)
                sheet.write('C7', 'Customer', heading)
                sheet.write('D7', 'Customer Mobile', heading)
                sheet.write('E7', 'Product', heading)
                sheet.write('F7', 'Total Qty', heading)
                sheet.write('G7', 'Amount Total', heading)
                sheet.write('H7', 'Delivery Date', heading)
                sheet.write('I7', 'Delivery State', heading)
                sheet.write('J7', 'Package', heading)  # New header for Package column
                sheet.write('K7', 'AWB Number', heading)  # New header for Package column

                row = 7
                col = 0
                sheet.set_column(0, 0, 15)  # Sale
                sheet.set_column(1, 1, 15)  # Date Order
                sheet.set_column(2, 2, 15)  # Customer
                sheet.set_column(3, 3, 15)  # Customer Mobile
                sheet.set_column(4, 4, 15)  # Product
                sheet.set_column(5, 5, 15)  # Total Qty
                sheet.set_column(6, 6, 15)  # Amount Total
                sheet.set_column(7, 7, 15)  # Delivery Date
                sheet.set_column(8, 8, 15)  # Delivery State
                sheet.set_column(9, 9, 15)  # Package  # New column for Package
                sheet.set_column(10, 10, 15)  # awb_number  # New column for awb_number

                for rec_data in report_data_main:
                    row += 1
                    sheet.write(row, col, rec_data['number'], txt_l)
                    sheet.write(row, col + 1, rec_data['date_order'], txt_l)
                    sheet.write(row, col + 2, rec_data['customer'], txt_l)
                    sheet.write(row, col + 3, rec_data['customer_mobile'], txt_l)
                    sheet.write(row, col + 4, rec_data['products'], txt_l)
                    sheet.write(row, col + 5, rec_data['sum'], txt_l)
                    sheet.write(row, col + 6, rec_data['amount_total'], txt_l)
                    sheet.write(row, col + 7, rec_data['date_done'], txt_l)
                    sheet.write(row, col + 8, rec_data['state'], txt_l)
                    sheet.write(row, col + 9, rec_data['package'], txt_l)  # Write Package data
                    sheet.write(row, col + 10, rec_data['awb_number'], txt_l)  # Write Package data

            if filters.get('report_type') == 'report_by_order_detail':
                sheet.merge_range('B5:D5', 'Report By Order Details', txt_l)

                # Date filters
                if filters.get('date_from'):
                    sheet.write('A6', 'FROM DATE :', txt_l)
                    sheet.write('B6', date_from, txt_l)
                if filters.get('date_to'):
                    sheet.write('C6', 'TO DATE :', txt_l)
                    sheet.write('D6', date_to, txt_l)

                # Headings
                sheet.write('A7', 'Ref', heading)
                sheet.write('B7', 'Sale', heading)
                sheet.write('C7', 'Date Order', heading)
                sheet.write('D7', 'Customer Mobile', heading)
                sheet.write('E7', 'Product', heading)
                sheet.write('F7', 'Medicine price', heading)
                sheet.write('G7', 'Amount Total', heading)
                sheet.write('H7', 'Delivery Date', heading)
                sheet.write('I7', 'Delivery State', heading)
                sheet.write('J7', 'Delivery Address', heading)  # New delivery address heading
                sheet.write('K7', 'Tamara fees', heading)
                sheet.write('L7', 'Tabby fees', heading)
                sheet.write('M7', 'Premium', heading)
                sheet.write('N7', 'Discount', heading)
                sheet.write('O7', 'Shipping fees', heading)
                sheet.write('P7', 'Shipping Company', heading)
                sheet.write('Q7', 'Needles', heading)
                sheet.write('R7', 'Vat', heading)
                sheet.write('S7', 'Invoice Number', heading)
                sheet.write('T7', 'Invoice Amount', heading)
                sheet.write('U7', 'Refund Reason', heading)
                sheet.write('V7', 'Reorder', heading)
                sheet.write('W7', 'Order type', heading)
                sheet.write('X7', 'Payment method', heading)
                sheet.write('Y7', 'COGS', heading)
                sheet.write('Z7', 'Partner', heading)
                sheet.write('AA7', 'Payment id', heading)
                sheet.write('AB7', 'invoice date', heading)
                sheet.write('AC7', 'Discount referral', heading)
                sheet.write('AD7', 'Alborg(Basic package)', heading)
                sheet.write('AE7', 'Alborg(Full package)', heading)
                sheet.write('AF7', 'Invoice Partner', heading)
                sheet.write('AG7', 'side_effect_product_price', heading)

                # Set column widths
                sheet.set_column(0, 0, 15)  # Ref
                sheet.set_column(1, 1, 15)  # Sale
                sheet.set_column(2, 2, 15)  # Date Order
                sheet.set_column(3, 3, 15)  # Customer Mobile
                sheet.set_column(4, 4, 15)  # Product
                sheet.set_column(5, 5, 15)  # Medicine price
                sheet.set_column(6, 6, 15)  # Amount Total
                sheet.set_column(7, 7, 15)  # Delivery date
                sheet.set_column(8, 8, 15)  # Delivery state
                sheet.set_column(9, 9, 20)  # Delivery address (New)
                sheet.set_column(10, 10, 15)  # Tamara fees
                sheet.set_column(11, 11, 15)  # Tabby fees
                sheet.set_column(12, 12, 15)  # Premium
                sheet.set_column(13, 13, 15)  # Discount
                sheet.set_column(14, 14, 15)  # Shipping fees
                sheet.set_column(15, 15, 15)  # Shipping SPL fees
                sheet.set_column(16, 16, 15)  # Needles
                sheet.set_column(17, 17, 15)  # Vat
                sheet.set_column(18, 18, 15)  # Invoice Number
                sheet.set_column(19, 19, 15)  # Invoice Amount
                sheet.set_column(20, 20, 15)  # Refund Reason
                sheet.set_column(21, 21, 15)  # Reorder
                sheet.set_column(22, 22, 15)  # Order type (is_replacement)
                sheet.set_column(23, 23, 15)  # payment_method
                sheet.set_column(24, 24, 15)  # COGS
                sheet.set_column(25, 25, 15)  # partner
                sheet.set_column(26, 26, 15)  # payment_id
                sheet.set_column(27, 27, 15)  # invoice date
                sheet.set_column(28, 28, 15)  # discount_referral
                sheet.set_column(29, 29, 15)  # Alborg(Basic package)
                sheet.set_column(30, 30, 15)  # Alborg(Full package)
                sheet.set_column(31, 31, 15)  # invoice_partner
                sheet.set_column(32, 32, 15)  # side_effect_product_price

                # Initialize row and last_sale_order
                row = 7
                col = 0
                last_sale_order = None

                # Data rows
                for rec_data in report_data_main:
                    is_refund = bool(rec_data.get('refund_reason'))
                    if rec_data['id'] != last_sale_order:
                        row += 1
                        sheet.write(row, col, rec_data['number'], txt_l)  # Ref
                        sheet.write(row, col + 1, rec_data.get('number', ''), txt_l)  # Sale
                        sheet.write(row, col + 2, rec_data['date_order'], txt_l)  # Date Order
                        sheet.write(row, col + 3, rec_data['customer_mobile'], txt_l)  # Customer Mobile
                        sheet.write(row, col + 4, rec_data['products'], txt_l)  # Product
                        # Check for None values before performing multiplication
                        if rec_data.get('primary_price_unit') is not None:
                            sheet.write(row, col + 5, rec_data['primary_price_unit'] * (-1 if is_refund else 1),
                                        txt_l)  # Medicine price
                        else:
                            sheet.write(row, col + 5, '', txt_l)  # Leave it blank if None

                        if rec_data.get('amount_total') is not None:
                            sheet.write(row, col + 6, rec_data['amount_total'] * (-1 if is_refund else 1),
                                        txt_l)  # Amount Total
                        else:
                            sheet.write(row, col + 6, '', txt_l)  # Leave it blank if None

                        if rec_data.get('tamara') is not None:
                            sheet.write(row, col + 10, rec_data['tamara'] * (-1 if is_refund else 1),
                                        txt_l)  # Tamara fees
                        else:
                            sheet.write(row, col + 10, '', txt_l)  # Leave it blank if None

                        if rec_data.get('tabby') is not None:
                            sheet.write(row, col + 11, rec_data['tabby'] * (-1 if is_refund else 1),
                                        txt_l)  # Tabby fees
                        else:
                            sheet.write(row, col + 11, '', txt_l)  # Leave it blank if None

                        if rec_data.get('premium') is not None:
                            sheet.write(row, col + 12, rec_data['premium'] * (-1 if is_refund else 1), txt_l)  # Premium
                        else:
                            sheet.write(row, col + 12, '', txt_l)  # Leave it blank if None

                        if rec_data.get('discount') is not None:
                            sheet.write(row, col + 13, rec_data['discount'] * (-1 if is_refund else 1),
                                        txt_l)  # Discount
                        else:
                            sheet.write(row, col + 13, '', txt_l)  # Leave it blank if None

                        if rec_data.get('delivery_fee') is not None:
                            sheet.write(row, col + 14, rec_data['delivery_fee'] * (-1 if is_refund else 1),
                                        txt_l)  # Shipping fees
                        else:
                            sheet.write(row, col + 14, '', txt_l)  # Leave it blank if None

                        if rec_data.get('needles') is not None:
                            sheet.write(row, col + 16, rec_data['needles'] * (-1 if is_refund else 1), txt_l)  # Needles
                        else:
                            sheet.write(row, col + 16, '', txt_l)  # Leave it blank if None

                        if rec_data.get('amount_tax') is not None:
                            sheet.write(row, col + 17, rec_data['amount_tax'] * (-1 if is_refund else 1), txt_l)  # Vat
                        else:
                            sheet.write(row, col + 17, '', txt_l)  # Leave it blank if None

                        if rec_data.get('invoice_amount_total') is not None:
                            sheet.write(row, col + 19, rec_data['invoice_amount_total'] * (-1 if is_refund else 1),
                                        txt_l)  # Invoice Amount
                        else:
                            sheet.write(row, col + 19, '', txt_l)  # Leave it blank if None
                        if rec_data.get('cost_of_order') is not None:
                            cost_of_order = rec_data['cost_of_order']
                            if is_refund and rec_data.get(
                                    'premium_refund'):  # Check if it's a refund and premium_refund is true
                                cost_of_order = 0
                            sheet.write(row, col + 24, cost_of_order * (-1 if is_refund else 1),
                                        txt_l)  # cost_of_order
                        else:
                            sheet.write(row, col + 24, '', txt_l)  # Leave it blank if None
                        if rec_data.get('discount_referral') is not None:
                            sheet.write(row, col + 28, rec_data['discount_referral'] * (-1 if is_refund else 1),
                                        txt_l)  # Discount Referral
                        else:
                            sheet.write(row, col + 28, '', txt_l)  # Leave it blank if None
                        if rec_data.get('alborg_basic_package') is not None:
                            sheet.write(row, col + 29, rec_data['alborg_basic_package'] * (-1 if is_refund else 1),
                                        txt_l)  # alborg_basic_package
                        else:
                            sheet.write(row, col + 29, '', txt_l)  # Leave it blank if None
                        if rec_data.get('alborg_full_package') is not None:
                            sheet.write(row, col + 30, rec_data['alborg_full_package'] * (-1 if is_refund else 1),
                                        txt_l)  # alborg_full_package
                        else:
                            sheet.write(row, col + 30, '', txt_l)  # Leave it blank if None
                        sheet.write(row, col + 7, rec_data['date_done'], txt_l)  # Delivery Date
                        sheet.write(row, col + 8, rec_data['state'], txt_l)  # Delivery State
                        sheet.write(row, col + 9, rec_data.get('delivery_address', ''), txt_l)  # Delivery Address (New)
                        sheet.write(row, col + 15, rec_data['delivery_company'], txt_l)  # Shipping SPL fees
                        sheet.write(row, col + 18, rec_data.get('invoice_number', ''), txt_l)  # Invoice Number
                        sheet.write(row, col + 20, rec_data.get('refund_reason', ''), txt_l)  # Refund Reason
                        sheet.write(row, col + 21, 'Yes' if rec_data['reorder'] else 'No', txt_l)  # Reorder
                        sheet.write(row, col + 22, 'B2B' if rec_data['is_replacement'] else 'B2C', txt_l)  # Order Type
                        sheet.write(row, col + 23, rec_data.get('payment_method', ''), txt_l)  # Payment method
                        sheet.write(row, col + 25, rec_data.get('partner_name', ''), txt_l)  # partner_name
                        sheet.write(row, col + 26, rec_data.get('payment_id', ''), txt_l)  # payment_id
                        sheet.write(row, col + 27, rec_data.get('invoice_date', ''), txt_l)  # invoice_date
                        sheet.write(row, col + 31, rec_data.get('invoice_partner', ''), txt_l)  # invoice_partner
                        sheet.write(row, col + 32, rec_data.get('side_effect_product_price', ''), txt_l)  # side_effect_product_price

                    else:
                        # Additional invoice rows for the same sale order
                        # Check if Refund Reason exists and set is_refund to True if it does
                        row += 1
                        sheet.write(row, col, rec_data.get('number', ''), txt_l)  # Ref
                        sheet.write(row, col + 1, rec_data.get('number', ''), txt_l)  # Sale
                        sheet.write(row, col + 2, rec_data.get('date_order', ''), txt_l)  # Date Order
                        sheet.write(row, col + 3, rec_data.get('customer_mobile', ''), txt_l)  # Customer Mobile
                        sheet.write(row, col + 4, rec_data.get('products', ''), txt_l)  # Product

                        # Check for None values before performing multiplication
                        if rec_data.get('primary_price_unit') is not None:
                            sheet.write(row, col + 5, rec_data['primary_price_unit'] * (-1 if is_refund else 1),
                                        txt_l)  # Medicine price
                        else:
                            sheet.write(row, col + 5, '', txt_l)  # Leave it blank if None

                        if rec_data.get('amount_total') is not None:
                            sheet.write(row, col + 6, rec_data['amount_total'] * (-1 if is_refund else 1),
                                        txt_l)  # Amount Total
                        else:
                            sheet.write(row, col + 6, '', txt_l)  # Leave it blank if None

                        if rec_data.get('tamara') is not None:
                            sheet.write(row, col + 10, rec_data['tamara'] * (-1 if is_refund else 1),
                                        txt_l)  # Tamara fees
                        else:
                            sheet.write(row, col + 10, '', txt_l)  # Leave it blank if None

                        if rec_data.get('tabby') is not None:
                            sheet.write(row, col + 11, rec_data['tabby'] * (-1 if is_refund else 1),
                                        txt_l)  # Tabby fees
                        else:
                            sheet.write(row, col + 11, '', txt_l)  # Leave it blank if None

                        if rec_data.get('premium') is not None:
                            sheet.write(row, col + 12, rec_data['premium'] * (-1 if is_refund else 1), txt_l)  # Premium
                        else:
                            sheet.write(row, col + 12, '', txt_l)  # Leave it blank if None

                        if rec_data.get('discount') is not None:
                            sheet.write(row, col + 13, rec_data['discount'] * (-1 if is_refund else 1),
                                        txt_l)  # Discount
                        else:
                            sheet.write(row, col + 13, '', txt_l)  # Leave it blank if None

                        if rec_data.get('delivery_fee') is not None:
                            sheet.write(row, col + 14, rec_data['delivery_fee'] * (-1 if is_refund else 1),
                                        txt_l)  # Shipping fees
                        else:
                            sheet.write(row, col + 14, '', txt_l)  # Leave it blank if None

                        if rec_data.get('needles') is not None:
                            sheet.write(row, col + 16, rec_data['needles'] * (-1 if is_refund else 1), txt_l)  # Needles
                        else:
                            sheet.write(row, col + 16, '', txt_l)  # Leave it blank if None

                        if rec_data.get('amount_tax') is not None:
                            sheet.write(row, col + 17, rec_data['amount_tax'] * (-1 if is_refund else 1), txt_l)  # Vat
                        else:
                            sheet.write(row, col + 17, '', txt_l)  # Leave it blank if None

                        if rec_data.get('invoice_amount_total') is not None:
                            sheet.write(row, col + 19, rec_data['invoice_amount_total'] * (-1 if is_refund else 1),
                                        txt_l)  # Invoice Amount
                        else:
                            sheet.write(row, col + 19, '', txt_l)  # Leave it blank if None
                        if rec_data.get('cost_of_order') is not None:
                            cost_of_order = rec_data['cost_of_order']
                            if is_refund and rec_data.get(
                                    'premium_refund'):  # Check if it's a refund and premium_refund is true
                                cost_of_order = 0
                            sheet.write(row, col + 24, cost_of_order * (-1 if is_refund else 1),
                                        txt_l)  # cost_of_order
                        else:
                            sheet.write(row, col + 24, '', txt_l)  # Leave it blank if None
                        if rec_data.get('discount_referral') is not None:
                            sheet.write(row, col + 28, rec_data['discount_referral'] * (-1 if is_refund else 1),
                                        txt_l)  # Discount Referral
                        else:
                            sheet.write(row, col + 28, '', txt_l)  # Leave it blank if None
                        if rec_data.get('alborg_basic_package') is not None:
                            sheet.write(row, col + 29, rec_data['alborg_basic_package'] * (-1 if is_refund else 1),
                                        txt_l)  # alborg_basic_package
                        else:
                            sheet.write(row, col + 29, '', txt_l)  # Leave it blank if None
                        if rec_data.get('alborg_full_package') is not None:
                            sheet.write(row, col + 30, rec_data['alborg_full_package'] * (-1 if is_refund else 1),
                                        txt_l)  # alborg_full_package
                        else:
                            sheet.write(row, col + 30, '', txt_l)  # Leave it blank if None
                        # Other fields
                        sheet.write(row, col + 7, rec_data.get('date_done', ''), txt_l)  # Delivery Date
                        sheet.write(row, col + 8, rec_data.get('state', ''), txt_l)  # Delivery State
                        sheet.write(row, col + 9, rec_data.get('delivery_address', ''), txt_l)  # Delivery Address (New)
                        sheet.write(row, col + 15, rec_data.get('delivery_company', ''),
                                    txt_l)  # Delivery Address (New)
                        sheet.write(row, col + 18, rec_data.get('invoice_number', ''), txt_l)  # Invoice Number
                        sheet.write(row, col + 20, rec_data.get('refund_reason', ''), txt_l)  # Refund Reason
                        sheet.write(row, col + 21, 'Yes' if rec_data['reorder'] else 'No', txt_l)  # Reorder
                        sheet.write(row, col + 22, 'B2B' if rec_data['is_replacement'] else 'B2C', txt_l)  # Order Type
                        sheet.write(row, col + 23, rec_data.get('payment_method', ''), txt_l)  # Payment method
                        sheet.write(row, col + 25, rec_data.get('invoice_partner', ''), txt_l)  # invoice  Partner Name
                        sheet.write(row, col + 26, rec_data.get('payment_id', ''), txt_l)  # Payment ID
                        sheet.write(row, col + 27, rec_data.get('invoice_date', ''), txt_l)  # Invoice Date
                        sheet.write(row, col + 31, rec_data.get('invoice_partner', ''), txt_l)  # invoice_partner
                        sheet.write(row, col + 31, rec_data.get('side_effect_product_price', ''), txt_l)  # side_effect_product_price


                        # Clear unused columns
                        for i in range(17):  # Skip first 17 columns (sale order details)
                            sheet.write(row, col + i, '')

                    last_sale_order = rec_data['id']

            if filters.get('report_type') == 'report_by_product':
                sheet.merge_range('B5:D5', 'Report By Products', txt_l)
                if filters.get('date_from'):
                    sheet.write('A6', 'FROM DATE :', txt_l)
                    sheet.write('B6', date_from, txt_l)
                if filters.get('date_to'):
                    sheet.write('C6', 'TO DATE :', txt_l)
                    sheet.write('D6', date_to, txt_l)
                sheet.write('A7', 'Product', heading)
                sheet.write('B7', 'Category', heading)
                sheet.write('C7', 'Product Code', heading)
                sheet.write('D7', 'Quantity', heading)
                sheet.write('E7', 'Amount Total', heading)
                lst = []
                for rec in report_data_main[0]:
                    lst.append(rec)
                row = 6
                col = 0
                sheet.set_column(3, 0, 15)
                sheet.set_column(4, 1, 15)
                sheet.set_column(5, 2, 15)
                sheet.set_column(6, 3, 15)
                sheet.set_column(7, 4, 15)
                for rec_data in report_data_main:
                    row += 1
                    sheet.write(row, col, rec_data['product']['en_US'], txt_l)
                    sheet.write(row, col + 1, rec_data['category'], txt_l)
                    sheet.write(row, col + 2, rec_data['default_code'], txt_l)
                    sheet.write(row, col + 3, rec_data['product_uom_qty'], txt_l)
                    sheet.write(row, col + 4, rec_data['amount_total'], txt_l)
            if filters.get('report_type') == 'report_by_categories':
                sheet.merge_range('B5:D5', 'Report By Categories', txt_l)
                if filters.get('date_from'):
                    sheet.write('A6', 'FROM DATE :', txt_l)
                    sheet.write('B6', date_from, txt_l)
                if filters.get('date_to'):
                    sheet.write('C6', 'TO DATE :', txt_l)
                    sheet.write('D6', date_to, txt_l)
                sheet.write('B7', 'Category', heading)
                sheet.write('C7', 'Qty', heading)
                sheet.write('D7', 'Amount Total', heading)
                lst = []
                for rec in report_data_main[0]:
                    lst.append(rec)
                row = 6
                col = 1
                sheet.set_column(3, 1, 15)
                sheet.set_column(4, 2, 15)
                sheet.set_column(5, 3, 15)
                for rec_data in report_data_main:
                    row += 1
                    sheet.write(row, col, rec_data['name'], txt_l)
                    sheet.write(row, col + 1, rec_data['qty'], txt_l)
                    sheet.write(row, col + 2, rec_data['amount_total'], txt_l)
            if filters.get('report_type') == 'report_by_salesperson':
                sheet.merge_range('B5:D5', 'Report By Salesperson', txt_l)
                if filters.get('date_from'):
                    sheet.write('A6', 'FROM DATE :', txt_l)
                    sheet.write('B6', date_from, txt_l)
                if filters.get('date_to'):
                    sheet.write('C6', 'TO DATE :', txt_l)
                    sheet.write('D6', date_to, txt_l)
                sheet.write('A7', 'Sales Person', heading)
                sheet.write('B7', 'Total Order', heading)
                sheet.write('C7', 'Total Qty', heading)
                sheet.write('D7', 'Total Amount', heading)
                lst = []
                for rec in report_data_main[0]:
                    lst.append(rec)
                row = 6
                col = 0
                sheet.set_column(3, 0, 15)
                sheet.set_column(4, 1, 15)
                sheet.set_column(5, 2, 15)
                sheet.set_column(6, 3, 15)
                for rec_data in report_data_main:
                    row += 1
                    sheet.write(row, col, rec_data['name'], txt_l)
                    sheet.write(row, col + 1, rec_data['order'], txt_l)
                    sheet.write(row, col + 2, rec_data['qty'], txt_l)
                    sheet.write(row, col + 3, rec_data['amount'], txt_l)
            if filters.get('report_type') == 'report_by_state':
                sheet.merge_range('B5:D5', 'Report By State ', txt_l)
                if filters.get('date_from'):
                    sheet.write('A6', 'FROM DATE :', txt_l)
                    sheet.write('B6', date_from, txt_l)
                if filters.get('date_to'):
                    sheet.write('C6', 'TO DATE :', txt_l)
                    sheet.write('D6', date_to, txt_l)
                sheet.write('A7', 'State', heading)
                sheet.write('B7', 'Total Count', heading)
                sheet.write('C7', 'Quantity', heading)
                sheet.write('D7', 'Amount', heading)
                lst = []
                for rec in report_data_main[0]:
                    lst.append(rec)
                row = 6
                col = 0
                sheet.set_column(3, 0, 15)
                sheet.set_column(4, 1, 15)
                sheet.set_column(5, 2, 15)
                sheet.set_column(6, 3, 15)
                for rec_data in report_data_main:
                    row += 1
                    if rec_data['state'] == 'draft':
                        sheet.write(row, col, 'Quotation', txt_l)
                    elif rec_data['state'] == 'sent':
                        sheet.write(row, col, 'Quotation Sent', txt_l)
                    elif rec_data['state'] == 'sale':
                        sheet.write(row, col, 'Sale Order', txt_l)
                    sheet.write(row, col + 1, rec_data['count'], txt_l)
                    sheet.write(row, col + 2, rec_data['qty'], txt_l)
                    sheet.write(row, col + 3, rec_data['amount'], txt_l)
        workbook.close()
        output.seek(0)
        response.stream.write(output.read())
        output.close()
