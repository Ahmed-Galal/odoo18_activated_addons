import calendar

import pytz
from dateutil.relativedelta import relativedelta

from odoo import models, fields, api
from datetime import datetime, date
import logging
from odoo.tools import date_utils

_logger = logging.getLogger(__name__)


class NewCustomerAnalysisSummary(models.Model):
    _name = 'new.customer.analysis.summary'
    _description = 'New Customer Analysis Summary'

    name = fields.Char('New Customer Analysis Summary')
    report_date = fields.Date(string='Report Date', default=fields.Date.context_today, readonly=True)
    start_date = fields.Datetime(string='Start Date', required=True)
    end_date = fields.Datetime(string='End Date', required=True)
    total_new_customers = fields.Integer(string='Total New Customers', compute='_compute_totals')
    total_new_customers_previous_month = fields.Integer(string='Total New Customers Prv month',
                                                        compute='_compute_totals')
    total_within_30_days = fields.Integer(string='Total Within 30 Days', compute='_compute_totals')
    total_premium_reorders = fields.Integer(string='Total Premium Reorders', compute='_compute_totals')
    total_orders = fields.Integer(string='Total Orders', compute='_compute_totals')
    total_new_premium_orders = fields.Integer(string='Total New Premium Orders', compute='_compute_totals')
    total_new_premium_orders_prv_month = fields.Integer(string='Total New Premium Orders prv month',
                                                        compute='_compute_totals')
    total_premium_orders = fields.Integer(string='Total Premium Orders', compute='_compute_totals')
    percentage_total_premium_orders = fields.Float(string='% Total Premium Orders', compute='_compute_totals')
    percentage_within_30_days = fields.Float(string='% Within 30 Days', compute='_compute_totals')
    percentage_premium_within_30_days = fields.Float(string='%  premium Within 30 Days', compute='_compute_totals')
    new_referral_users = fields.Integer(string='Total New Referral users', compute='get_new_referral_users')
    referred_aov = fields.Float(string='Referred AOV', compute='calc_aov_referral')
    non_referred_aov = fields.Float(string='Non_Referred AOV', compute='calc_aov_referral')

    @api.model
    def init(self):
        self.get_or_create_default_record()

    @api.model
    def default_get(self, fields_list):
        res = super(NewCustomerAnalysisSummary, self).default_get(fields_list)
        now = datetime.now()
        first_day = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        last_day = now.replace(day=calendar.monthrange(now.year, now.month)[1], hour=23, minute=59, second=59,
                               microsecond=999999)

        res.update({
            'start_date': first_day,
            'end_date': last_day,
        })
        return res

    @api.model
    def get_or_create_default_record(self):
        user_tz = self.env.user.tz or 'UTC'
        user_timezone = pytz.timezone(user_tz)
        record = self.search([('id', '=', 1)], limit=1)
        now = datetime.now(user_timezone)

        start_date = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).astimezone(pytz.utc).replace(
            tzinfo=None)
        end_date = now.astimezone(pytz.utc).replace(tzinfo=None)
        if not record:
            record = self.create({
                'start_date': start_date,
                'end_date': end_date
            })
        else:
            record.write({
                'start_date': start_date,
                'end_date': end_date
            })
        return record._compute_totals()

    @api.depends('start_date', 'end_date')
    def _compute_totals(self):
        for record in self:
            start_date = record.start_date if record.start_date else record.report_date
            end_date = record.end_date if record.end_date else record.report_date.replace(
                day=calendar.monthrange(record.report_date.year, record.report_date.month)[1])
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
            # _logger.info("start_date",start_date)
            # _logger.info("end_date",end_date)
            # Total New Customers
            self.env.cr.execute("""
                WITH first_orders AS (
                    SELECT
                        so.partner_id,
                        MIN(so.date_order) AS first_order_date
                    FROM sale_order AS so
                    WHERE so.invoice_status in ('invoiced', 'no') AND so.is_replacement = False 
                    AND (so.payment_status IS NULL OR so.payment_status != 'غير مدفوع')
                    GROUP BY so.partner_id
                )
                SELECT COUNT(so.partner_id) AS total
                FROM sale_order AS so
                INNER JOIN first_orders fo ON so.partner_id = fo.partner_id AND so.date_order = fo.first_order_date
                WHERE so.date_order >= %s AND so.date_order <= %s
            """, (start_date, end_date))
            record.total_new_customers = self.env.cr.fetchone()[0] or 0
            # Total New Customers prv month
            self.env.cr.execute("""
                WITH first_orders AS (
                    SELECT
                        so.partner_id,
                        MIN(so.date_order) AS first_order_date
                    FROM sale_order AS so
                    WHERE so.invoice_status in ('invoiced', 'no') AND so.is_replacement = False
                    AND (so.payment_status IS NULL OR so.payment_status != 'غير مدفوع')
                    GROUP BY so.partner_id
                )
                SELECT COUNT(so.partner_id) AS total
                FROM sale_order AS so
                INNER JOIN first_orders fo ON so.partner_id = fo.partner_id AND so.date_order = fo.first_order_date
                WHERE so.date_order >= %s AND so.date_order <= %s
            """, (previous_month_start, previous_month_end))
            record.total_new_customers_previous_month = self.env.cr.fetchone()[0] or 0
            # Total Within 30 Days
            self.env.cr.execute("""
                WITH first_orders AS (
                    SELECT
                        so.partner_id,
                        MIN(so.date_order) AS first_order_date
                    FROM sale_order AS so
                    WHERE so.invoice_status in ('invoiced', 'no')
                    AND (so.payment_status IS NULL OR so.payment_status != 'غير مدفوع')
                    GROUP BY so.partner_id
                    HAVING MIN(so.date_order) >= %s
                       AND MIN(so.date_order) < %s
                ),
                subsequent_orders AS (
                    SELECT
                        so.partner_id,
                        COUNT(so.id) AS order_count_within_30_days
                    FROM sale_order AS so
                    INNER JOIN first_orders fo ON so.partner_id = fo.partner_id
                    WHERE so.date_order BETWEEN fo.first_order_date AND fo.first_order_date + INTERVAL '30 days' AND so.date_order <= %s
                      AND so.state != 'cancel' AND so.invoice_status in ('invoiced', 'no')
                    GROUP BY so.partner_id
                )
                SELECT COUNT(*)
                FROM first_orders fo
                INNER JOIN res_partner rp ON fo.partner_id = rp.id
                INNER JOIN subsequent_orders so2 ON fo.partner_id = so2.partner_id
                WHERE so2.order_count_within_30_days > 1
            """, (previous_month_start, previous_month_end, end_date))
            record.total_within_30_days = self.env.cr.fetchone()[0] or 0

            # Total Premium Reorders
            self.env.cr.execute("""
                WITH first_orders AS (
                    SELECT
                        so.partner_id,
                        MIN(so.id) AS first_order_id,
                        MIN(so.date_order) AS first_order_date
                    FROM sale_order AS so
                    WHERE so.invoice_status in ('invoiced', 'no')
                    AND (so.payment_status IS NULL OR so.payment_status != 'غير مدفوع')
                    GROUP BY so.partner_id
                    HAVING MIN(so.date_order) >= %s
                       AND MIN(so.date_order) < %s
                ),
                subsequent_orders AS (
                    SELECT
                        so.partner_id,
                        COUNT(so.id) AS order_count_within_30_days
                    FROM sale_order AS so
                    INNER JOIN first_orders fo ON so.partner_id = fo.partner_id
                    INNER JOIN sale_order_line sol ON so.id = sol.order_id
                    INNER JOIN product_product pp ON sol.product_id = pp.id
                    INNER JOIN product_template pt ON pp.product_tmpl_id = pt.id
                    WHERE pt.name ->> 'en_US' = 'Premium'
                      AND so.date_order BETWEEN fo.first_order_date AND fo.first_order_date + INTERVAL '30 days' AND so.date_order <= %s
                      AND so.state != 'cancel' AND so.invoice_status in ('invoiced', 'no')
                    GROUP BY so.partner_id
                )
                SELECT COUNT(*)
                FROM first_orders fo
                INNER JOIN res_partner rp ON fo.partner_id = rp.id
                INNER JOIN sale_order so ON fo.first_order_id = so.id
                INNER JOIN sale_order_line sol ON so.id = sol.order_id
                INNER JOIN product_product pp ON sol.product_id = pp.id
                INNER JOIN product_template pt ON pp.product_tmpl_id = pt.id
                INNER JOIN subsequent_orders so2 ON fo.partner_id = so2.partner_id
                WHERE pt.name ->> 'en_US' = 'Premium'
                  AND so2.order_count_within_30_days > 1;
            """, (previous_month_start, previous_month_end, end_date))
            record.total_premium_reorders = self.env.cr.fetchone()[0] or 0

            # Total Orders in Specific Period Without Refund or Replacement
            self.env.cr.execute("""
                SELECT COUNT(*)
                FROM sale_order AS so
                WHERE so.date_order >= %s AND so.date_order <= %s
                  AND so.is_replacement = False AND so.invoice_status in ('invoiced', 'no')  AND so.state ='sale'
                  AND (so.payment_status IS NULL OR so.payment_status != 'غير مدفوع') 
            """, (start_date, end_date))
            record.total_orders = self.env.cr.fetchone()[0] or 0

            # Total New Premium Orders
            self.env.cr.execute("""
                WITH first_orders AS (
                    SELECT
                        so.partner_id,
                        MIN(so.id) AS first_order_id,
                        MIN(so.date_order) AS first_order_date
                    FROM sale_order AS so
                    GROUP BY so.partner_id
                    HAVING MIN(so.date_order) >= %s
                       AND MIN(so.date_order) < %s
                )
                SELECT COUNT(*)
                FROM sale_order so
                INNER JOIN first_orders fo ON so.partner_id = fo.partner_id
                INNER JOIN sale_order_line sol ON so.id = sol.order_id
                INNER JOIN product_product pp ON sol.product_id = pp.id
                INNER JOIN product_template pt ON pp.product_tmpl_id = pt.id
                WHERE pt.name ->> 'en_US' = 'Premium'
                  AND so.date_order = fo.first_order_date
                  AND so.is_replacement = False AND so.invoice_status in ('invoiced', 'no')  AND so.state != 'cancel'
                  AND (so.payment_status IS NULL OR so.payment_status != 'غير مدفوع')
            """, (start_date, end_date))
            record.total_new_premium_orders = self.env.cr.fetchone()[0] or 0

            # Total New Premium Orders prv month
            self.env.cr.execute("""
                WITH first_orders AS (
                    SELECT
                        so.partner_id,
                        MIN(so.id) AS first_order_id,
                        MIN(so.date_order) AS first_order_date
                    FROM sale_order AS so
                    GROUP BY so.partner_id
                    HAVING MIN(so.date_order) >= %s
                       AND MIN(so.date_order) < %s
                )
                SELECT COUNT(*)
                FROM sale_order so
                INNER JOIN first_orders fo ON so.partner_id = fo.partner_id
                INNER JOIN sale_order_line sol ON so.id = sol.order_id
                INNER JOIN product_product pp ON sol.product_id = pp.id
                INNER JOIN product_template pt ON pp.product_tmpl_id = pt.id
                WHERE pt.name ->> 'en_US' = 'Premium'
                  AND so.date_order = fo.first_order_date
                  AND so.is_replacement = False AND so.invoice_status in ('invoiced', 'no')  AND so.state != 'cancel'
                  AND (so.payment_status IS NULL OR so.payment_status != 'غير مدفوع')
            """, (previous_month_start, previous_month_end))
            record.total_new_premium_orders_prv_month = self.env.cr.fetchone()[0] or 0

            # Total Premium Orders in Specific Period
            self.env.cr.execute("""
                SELECT COUNT(*)
                FROM sale_order AS so
                INNER JOIN sale_order_line sol ON so.id = sol.order_id
                INNER JOIN product_product pp ON sol.product_id = pp.id
                INNER JOIN product_template pt ON pp.product_tmpl_id = pt.id
                WHERE pt.name ->> 'en_US' = 'Premium'
                  AND so.date_order >= %s AND so.date_order <= %s
                  AND so.is_replacement = False AND so.invoice_status in ('invoiced', 'no')  AND so.state != 'cancel'
                  AND (so.payment_status IS NULL OR so.payment_status != 'غير مدفوع')
            """, (start_date, end_date))
            record.total_premium_orders = self.env.cr.fetchone()[0] or 0

            # Percentage for Total Within 30 Days
            if record.total_new_customers_previous_month > 0:
                record.percentage_within_30_days = (
                        record.total_within_30_days / record.total_new_customers_previous_month)
            else:
                record.percentage_within_30_days = 0

            # Percentage for premium Within 30 Days
            if record.total_new_premium_orders_prv_month > 0:
                record.percentage_premium_within_30_days = (
                        record.total_premium_reorders / record.total_new_premium_orders_prv_month)
            else:
                record.percentage_premium_within_30_days = 0
            # Percentage for Total premium orders
            if record.total_orders > 0:
                record.percentage_total_premium_orders = (
                        record.total_premium_orders / record.total_orders)
            else:
                record.percentage_total_premium_orders = 0

    @api.depends('start_date', 'end_date')
    def get_new_referral_users(self):
        start_date = self.start_date if self.start_date else self.report_date
        end_date = self.end_date if self.end_date else self.report_date.replace(
            day=calendar.monthrange(self.report_date.year, self.report_date.month)[1])
        # Update the SQL query to include checks for refunded orders
        self.env.cr.execute("""
            SELECT COUNT(DISTINCT r.res_partner_id) AS new_users_acquired
            FROM loyalty_card_res_partner_rel r
            JOIN res_partner p ON p.id = r.res_partner_id
            JOIN sale_order so ON so.partner_id = p.id  -- Assuming the relationship
            WHERE p.create_date >= %s 
                AND p.create_date <= %s
                AND so.is_replacement = False AND so.invoice_status in ('invoiced', 'no')  AND so.state != 'cancel'
                AND (so.payment_status IS NULL OR so.payment_status != 'غير مدفوع')
        """, (start_date, end_date))
        result = self.env.cr.fetchone()
        self.new_referral_users = result[0] if result else 0

    @api.depends('start_date', 'end_date')
    def calc_aov_referral(self):
        start_date = self.start_date if self.start_date else self.report_date
        end_date = self.end_date if self.end_date else self.report_date.replace(
            day=calendar.monthrange(self.report_date.year, self.report_date.month)[1])
        self.env.cr.execute("""WITH referred_orders AS (
                    SELECT 
                        so.id AS order_id,
                        so.amount_total AS total_revenue  -- Total order value
                    FROM sale_order_line sol
                    JOIN sale_order so ON sol.order_id = so.id
                    JOIN loyalty_card lc ON sol.coupon_id = lc.id  -- Ensure the coupon is from a loyalty program
                    JOIN loyalty_card_res_partner_rel lcrp ON so.partner_id = lcrp.res_partner_id  -- Ensure the partner is a referee
                    WHERE lc.program_type = 'referral'  -- Only include referral programs
                    AND so.date_order BETWEEN %s AND %s  -- Date filter for referred orders
                    AND so.is_replacement = False AND so.invoice_status in ('invoiced', 'no')  AND so.state != 'cancel'
                    AND (so.payment_status IS NULL OR so.payment_status != 'غير مدفوع')
                    GROUP BY so.id
                ),
                non_referred_orders AS (
                    SELECT 
                        so.id AS order_id,
                        so.amount_total AS total_revenue  -- Total order value
                    FROM sale_order_line sol
                    JOIN sale_order so ON sol.order_id = so.id
                    LEFT JOIN loyalty_card lc ON sol.coupon_id = lc.id  -- LEFT JOIN to include orders with no coupon
                    WHERE (lc.program_type IS NULL OR lc.program_type != 'referral')  -- Non-referred orders
                    AND so.date_order BETWEEN %s AND %s  -- Date filter for non-referred orders
                    AND so.is_replacement = False AND so.invoice_status in ('invoiced', 'no')  AND so.state != 'cancel'
                    AND (so.payment_status IS NULL OR so.payment_status != 'غير مدفوع')
                    GROUP BY so.id
                )
                -- Calculate AOV for referred users
                SELECT 
                    (SELECT SUM(ro.total_revenue) FROM referred_orders ro) /
                    (SELECT COUNT(ro.order_id) FROM referred_orders ro) AS referred_aov,
                
                -- Calculate AOV for non-referred users
                    (SELECT SUM(nro.total_revenue) FROM non_referred_orders nro) / 
                    (SELECT COUNT(nro.order_id) FROM non_referred_orders nro) AS non_referred_aov;""" ,(start_date, end_date,start_date, end_date))
        result = self.env.cr.fetchone()
        self.referred_aov = result[0] if result else 0
        self.non_referred_aov = result[1] if result else 0

    def read(self, fields=None, load='_classic_read'):
        print("sanaaaaa123")
        result = super(NewCustomerAnalysisSummary, self).read(fields=fields, load=load)
        self.get_or_create_default_record()
        # Add custom logic if needed
        return result
