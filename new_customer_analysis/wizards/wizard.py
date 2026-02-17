import logging

import pytz
from dateutil.relativedelta import relativedelta

from odoo import models, fields, api
from odoo.tools import date_utils

_logger = logging.getLogger(__name__)


class NewCustomerAnalysisWizard(models.TransientModel):
    _name = 'new.customer.analysis.wizard'
    _description = 'New Customer Analysis Wizard'

    report_type = fields.Selection([
        ('new_customers_period', 'New Customers in Specific Period'),
        ('new_customers_last_month', 'New Customers of Last Month Who Ordered Within 30 Days of Their First Order'),
        ('new_customers_last_month_premium',
         'New Customers of Last Month Who Ordered Within 30 Days of Their First Order and First Order Contains Premium and Reorder Premium'),
    ], string='Report Type', required=True)

    start_date = fields.Datetime(string='Start Date')
    end_date = fields.Datetime(string='End Date')

    def generate_report(self):
        report_name_map = {
            'new_customers_period': 'new_customer_analysis.action_new_customers_period',
            'new_customers_last_month': 'new_customer_analysis.action_new_customers_last_month',
            'new_customers_last_month_premium': 'new_customer_analysis.action_new_customers_last_month_premium'
        }
        report_name = report_name_map.get(self.report_type)
        if not report_name:
            raise ValueError("Invalid report type selected")
        # Fetch report values
        data = self._get_report_values()
        # Make sure to include the report_type in the data
        data['report_type'] = self.report_type
        return self.env.ref(report_name).report_action(self, data={'doc': data})

    def view_report(self):
        report_name_map = {
            'new_customers_period': 'new_customer_analysis.action_new_customers_period_html',
            'new_customers_last_month': 'new_customer_analysis.action_new_customers_last_month_html',
            'new_customers_last_month_premium': 'new_customer_analysis.action_new_customers_last_month_premium_html'
        }
        report_name = report_name_map.get(self.report_type)
        if not report_name:
            raise ValueError("Invalid report type selected")

        # Fetch report values
        data = self._get_report_values()
        data['report_type'] = self.report_type
        logging.info(f"Selected report type: {report_name}")

        return self.env.ref(report_name).report_action(self, data={'doc': data})

    def _get_report_values(self):
        report_type = self.report_type
        start_date = self.start_date
        end_date = self.end_date
        start_date_3 = start_date + relativedelta(hours=3)
        previous_month = date_utils.subtract(start_date_3, months=1)
        previous_month_start = date_utils.start_of(previous_month, "month")
        previous_month_end = date_utils.end_of(previous_month, "month")
        # Define the user's timezone
        user_tz = pytz.timezone('Asia/Riyadh')

        # Convert to utc for db
        previous_month_start = user_tz.localize(previous_month_start).astimezone(pytz.utc)
        previous_month_end = user_tz.localize(previous_month_end).astimezone(pytz.utc)
        print(start_date, end_date, previous_month_start, previous_month_end)
        logging.info(f"[previous_month_start] [previous_month_start:{previous_month_start}]")
        logging.info(f"[previous_month_end] [previous_month_end:{previous_month_end}]")
        data = {}

        if report_type == 'new_customers_period':
            query = """
                       WITH first_orders AS (
                        SELECT
                            so.partner_id,
                            MIN(so.date_order) AS first_order_date
                        FROM sale_order AS so
                        WHERE so.invoice_status in ('invoiced','no')
                        AND (so.payment_status IS NULL OR so.payment_status != 'غير مدفوع')
                        GROUP BY so.partner_id
                    )
                    SELECT
                        so.partner_id,
                        so.name,
                        p.mobile,
                        ((so.date_order AT TIME ZONE 'UTC') AT TIME ZONE 'Asia/Riyadh') as date_order,
                        so.id
                    FROM
                        sale_order AS so
                    INNER JOIN
                        res_partner p ON so.partner_id = p.id
                    INNER JOIN
                        first_orders fo ON so.partner_id = fo.partner_id AND so.date_order = fo.first_order_date
                    WHERE
                        so.date_order >= %s AND so.date_order < %s
                     AND so.invoice_status in ('invoiced','no') AND so.is_replacement = False
                    ORDER BY
                        so.partner_id, so.date_order;
            """
            params = (start_date, end_date)
            # _logger.info("start date", self.start_date)
            # _logger.info("end_date", self.end_date)
            self.env.cr.execute(query, params)
            results = self.env.cr.dictfetchall()

            # Process results and populate data dictionary
            data['order_data'] = results if results else []

        elif report_type == 'new_customers_last_month':
            query = """
                WITH first_orders AS (
                    SELECT
                        so.partner_id,
                        MIN(so.date_order) AS first_order_date
                    FROM
                        sale_order AS so
                    WHERE so.invoice_status in ('invoiced', 'no') 
                    AND (so.payment_status IS NULL OR so.payment_status != 'غير مدفوع')   
                    GROUP BY
                        so.partner_id
                    HAVING
                        MIN(so.date_order) >= %s
                        AND MIN(so.date_order) < %s
                ),
                subsequent_orders AS (
                    SELECT
                        so.partner_id,
                        COUNT(so.id) AS order_count_within_30_days
                    FROM
                        sale_order AS so
                    INNER JOIN
                        first_orders fo ON so.partner_id = fo.partner_id
                    WHERE
                        so.date_order BETWEEN fo.first_order_date AND fo.first_order_date + INTERVAL '30 days' AND so.date_order <= %s
                        and state!='cancel' and so.state!='cancel' AND so.invoice_status in ('invoiced', 'no')
                    GROUP BY
                        so.partner_id
                )
                SELECT
                    fo.partner_id,
                    ((fo.first_order_date AT TIME ZONE 'UTC') AT TIME ZONE 'Asia/Riyadh') as first_order_date,
                    rp.mobile
                FROM
                    first_orders fo
                INNER JOIN
                    res_partner rp ON fo.partner_id = rp.id
                INNER JOIN
                    subsequent_orders so2 ON fo.partner_id = so2.partner_id
                WHERE
                    so2.order_count_within_30_days > 1
            """
            self.env.cr.execute(query, (previous_month_start, previous_month_end, end_date))
            results = self.env.cr.dictfetchall()

            # Process results and populate data dictionary
            data['order_data'] = results if results else []

        elif report_type == 'new_customers_last_month_premium':
            query = """
                         WITH first_orders AS (
                            SELECT
                                so.partner_id,
                                MIN(so.id) AS first_order_id,  -- Include the id of the first order
                                MIN(so.date_order) AS first_order_date
                            FROM
                                sale_order AS so
                            WHERE so.invoice_status in ('invoiced', 'no')
                            AND (so.payment_status IS NULL OR so.payment_status != 'غير مدفوع')   
                            GROUP BY
                                so.partner_id
                            HAVING
                                MIN(so.date_order) >= %s
                                AND MIN(so.date_order) < %s
                        ),
                        subsequent_orders AS (
                            SELECT
                                so.partner_id,
                                COUNT(so.id) AS order_count_within_30_days
                            FROM
                                sale_order AS so
                            INNER JOIN
                                first_orders fo ON so.partner_id = fo.partner_id
                            INNER JOIN
                                sale_order_line sol ON so.id = sol.order_id
                            INNER JOIN
                                product_product pp ON sol.product_id = pp.id
                            INNER JOIN
                                product_template pt ON pp.product_tmpl_id = pt.id
                            WHERE
                                pt.name ->> 'en_US' = 'Premium'  -- Filter for premium products
                                AND so.date_order BETWEEN fo.first_order_date AND fo.first_order_date + INTERVAL '30 days' AND so.date_order <= %s
                                and so.state!='cancel' AND so.invoice_status in ('invoiced', 'no')

                            GROUP BY
                                so.partner_id
                        )
                        SELECT
                            fo.partner_id,
                            ((fo.first_order_date AT TIME ZONE 'UTC') AT TIME ZONE 'Asia/Riyadh') as first_order_date,
                            rp.mobile
                        FROM
                            first_orders fo
                        INNER JOIN
                            res_partner rp ON fo.partner_id = rp.id
                        INNER JOIN
                            sale_order so ON fo.first_order_id = so.id
                        INNER JOIN
                            sale_order_line sol ON so.id = sol.order_id
                        INNER JOIN
                            product_product pp ON sol.product_id = pp.id
                        INNER JOIN
                            product_template pt ON pp.product_tmpl_id = pt.id
                        INNER JOIN
                            subsequent_orders so2 ON fo.partner_id = so2.partner_id
                        WHERE
                            pt.name ->> 'en_US' = 'Premium'  -- Ensure the first order contains premium products
                        AND
                            so2.order_count_within_30_days > 1;
            """
            self.env.cr.execute(query, (previous_month_start, previous_month_end, end_date))
            results = self.env.cr.dictfetchall()

            # Process results and populate data dictionary
            data['order_data'] = results if results else []
        return data
