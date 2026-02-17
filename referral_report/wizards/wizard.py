from datetime import date, datetime

import pytz
from dateutil.relativedelta import relativedelta

from odoo import models, fields, api
import logging

_logger = logging.getLogger(__name__)


class ReferralReportWizard(models.TransientModel):
    _name = 'referral.report.wizard'
    _description = 'Referral Report Wizard'

    start_date = fields.Datetime(
        string='Start Date',
        required=True,
        default=lambda self: self._get_start_of_month()
    )
    end_date = fields.Datetime(
        string='End Date',
        required=True,
        default=fields.Datetime.now
    )

    def _get_start_of_month(self):
        user_tz = self.env.user.tz or 'UTC'  # Get user's timezone or default to UTC
        user_timezone = pytz.timezone(user_tz)
        now = datetime.now(user_timezone)
        start_of_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        return start_of_month.astimezone(pytz.utc).replace(tzinfo=None)  # Convert to UTC for storing

    def generate_report(self):
        # Define the report action
        data = self._get_report_values()
        return self.env.ref('referral_report.referral_report_action').report_action(self, data={'doc': data})

    @api.model
    def _get_report_values(self):
        start_date = self.start_date
        end_date = self.end_date
        print("start_date/end_date", start_date, end_date)
        # User's timezone
        # user_tz = self.env.user.tz or 'UTC'  # Fallback to UTC if no timezone is set

        # Convert the start_date and end_date to user's timezone
        # start_date = self.start_date.astimezone(pytz.timezone(user_tz)) if self.start_date else None
        # end_date = self.end_date.astimezone(pytz.timezone(user_tz)) if self.end_date else None
        #
        # _logger.info("User Timezone: %s, Start Date: %s, End Date: %s", user_tz, start_date, end_date)
        # Execute the complex SQL query
        query = """
                WITH date_series AS (SELECT generate_series(%s::date, %s::date, '1 day'::interval)
                    AS date
                    )
                   , daily_referral_coupons AS (
                SELECT ((lc.create_date AT TIME ZONE 'UTC') AT TIME ZONE 'Asia/Riyadh'):: date AS coupon_date, COUNT (*) AS daily_referral_count
                FROM loyalty_card lc
                WHERE lc.program_type = 'referral'
                GROUP BY ((lc.create_date AT TIME ZONE 'UTC') AT TIME ZONE 'Asia/Riyadh'):: date
                    ),
                    cumulative_referrals AS (
                SELECT ds.date, COALESCE (SUM (dr.daily_referral_count), 0) AS total_referral_coupons
                FROM date_series ds
                    LEFT JOIN daily_referral_coupons dr
                ON dr.coupon_date <= ds.date
                GROUP BY ds.date
                    ),
                    new_customers_referral_per_day AS (
                SELECT ((so.date_order AT TIME ZONE 'UTC') AT TIME ZONE 'Asia/Riyadh'):: date AS order_date, COUNT (DISTINCT so.partner_id) AS new_customers_referral
                FROM sale_order_line sol
                    JOIN sale_order so
                ON sol.order_id = so.id
                    JOIN loyalty_card lc ON lc.id = sol.coupon_id
                WHERE sol.coupon_id IS NOT NULL
                  AND so.partner_id != lc.partner_id
                  AND lc.program_type = 'referral'
                  AND so.invoice_status != 'to invoice'
                GROUP BY ((so.date_order AT TIME ZONE 'UTC') AT TIME ZONE 'Asia/Riyadh'):: date
                    ),
                    new_customers_per_day AS (
                SELECT so.partner_id, MIN (so.date_order:: date) AS first_order_date
                FROM sale_order so
                    JOIN sale_order_line sol
                ON sol.order_id = so.id
                    LEFT JOIN loyalty_card lc ON lc.id = sol.coupon_id
                WHERE (sol.coupon_id IS NULL
                   OR lc.program_type != 'referral')
                  AND so.invoice_status IN ('invoiced'
                    , 'no')
                  AND so.is_replacement = FALSE
                  AND (so.payment_status IS NULL
                   OR so.payment_status != 'غير مدفوع')
                GROUP BY so.partner_id
                    ),
                    non_referral_aov_new_customers_per_day AS (
                SELECT ((so.date_order AT TIME ZONE 'UTC') AT TIME ZONE 'Asia/Riyadh'):: date AS order_date, AVG (so.amount_total) AS non_referral_new_customer_aov
                FROM sale_order so
                    JOIN sale_order_line sol
                ON sol.order_id = so.id
                    LEFT JOIN loyalty_card lc ON lc.id = sol.coupon_id
                    JOIN new_customers_per_day ncpd ON ncpd.partner_id = so.partner_id
                WHERE (sol.coupon_id IS NULL
                   OR lc.program_type != 'referral')
                  AND ncpd.first_order_date = so.date_order:: date
                  AND so.invoice_status IN ('invoiced'
                    , 'no')
                  AND so.is_replacement = FALSE
                  AND (so.payment_status IS NULL
                   OR so.payment_status != 'غير مدفوع')
                GROUP BY ((so.date_order AT TIME ZONE 'UTC') AT TIME ZONE 'Asia/Riyadh'):: date
                    ),
                    referral_aov_per_day AS (
                SELECT ((so.date_order AT TIME ZONE 'UTC') AT TIME ZONE 'Asia/Riyadh'):: date AS order_date, AVG (so.amount_total) AS referral_aov
                FROM sale_order so
                    JOIN sale_order_line sol
                ON sol.order_id = so.id
                    JOIN loyalty_card lc ON lc.id = sol.coupon_id
                WHERE sol.coupon_id IS NOT NULL
                  AND lc.program_type IN ('referral'
                    , 'ewallet')
                  AND so.invoice_status != 'to invoice'
                GROUP BY ((so.date_order AT TIME ZONE 'UTC') AT TIME ZONE 'Asia/Riyadh'):: date
                    ),
                    non_referral_aov_per_day AS (
                SELECT ((so.date_order AT TIME ZONE 'UTC') AT TIME ZONE 'Asia/Riyadh'):: date AS order_date, AVG (so.amount_total) AS non_referral_aov
                FROM sale_order so
                    JOIN sale_order_line sol
                ON sol.order_id = so.id
                    LEFT JOIN loyalty_card lc ON lc.id = sol.coupon_id
                WHERE (sol.coupon_id IS NULL
                   OR lc.program_type != 'referral')
                  AND so.invoice_status != 'to invoice'
                GROUP BY ((so.date_order AT TIME ZONE 'UTC') AT TIME ZONE 'Asia/Riyadh'):: date
                    )

                SELECT ds.date::date   AS report_date, COALESCE(nc.new_customers_referral, 0) AS new_customers_referral,
                       cr.total_referral_coupons,
                       CASE
                           WHEN cr.total_referral_coupons > 0 THEN
                               ROUND(COALESCE(nc.new_customers_referral, 0) * 100.0 / cr.total_referral_coupons, 2)
                           ELSE 0
                           END                                                   AS referral_conversion_rate,
                       ROUND(COALESCE(ra.referral_aov, 0), 2)                    AS referral_aov,
                       ROUND(COALESCE(nra.non_referral_aov, 0), 2)               AS non_referral_aov,
                       CASE
                           WHEN COALESCE(nra.non_referral_aov, 0) > 0 THEN
                               ROUND(COALESCE(ra.referral_aov, 0) * 100.0 / COALESCE(nra.non_referral_aov, 0), 2)
                           ELSE 0
                           END                                                   AS referral_to_non_referral_aov_ratio,
                       ROUND(COALESCE(nrna.non_referral_new_customer_aov, 0), 2) AS non_referral_new_customer_aov,
                       CASE
                           WHEN COALESCE(nrna.non_referral_new_customer_aov, 0) > 0 THEN
                               ROUND(COALESCE(ra.referral_aov, 0) * 100.0 /
                                     COALESCE(nrna.non_referral_new_customer_aov, 0), 2)
                           ELSE 0
                           END                                                   AS referral_to_non_new_referral_aov_ratio
                FROM date_series ds
                         LEFT JOIN new_customers_referral_per_day nc ON nc.order_date = ds.date
                         LEFT JOIN cumulative_referrals cr ON cr.date = ds.date
                         LEFT JOIN referral_aov_per_day ra ON ra.order_date = ds.date
                         LEFT JOIN non_referral_aov_per_day nra ON nra.order_date = ds.date
                         LEFT JOIN non_referral_aov_new_customers_per_day nrna ON nrna.order_date = ds.date
                ORDER BY ds.date; 
                """
        q = self.env.cr.execute(query, (start_date, end_date))
        results = self.env.cr.dictfetchall()

        # Return results to the report template
        return results
