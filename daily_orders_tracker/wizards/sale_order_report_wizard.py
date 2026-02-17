from datetime import datetime

import pytz

from odoo import models, fields, api


class SaleOrderReportWizard(models.TransientModel):
    _name = 'sale.order.report.wizard'
    _description = 'Daily Orders Report Wizard'

    start_date = fields.Datetime(
        string="Start Date",
        required=True,
        default=lambda self: self._get_start_of_month()
    )

    end_date = fields.Datetime(
        string="End Date",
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
        data = {
            'start_date': self.start_date,
            'end_date': self.end_date,
        }
        return self.env.ref('daily_orders_tracker.sale_order_report_action').report_action(self, data=data)

    def print_report(self):
        data = {
            'start_date': self.start_date,
            'end_date': self.end_date,
        }
        return self.env.ref('daily_orders_tracker.sale_order_report_action_pdf').report_action(self, data=data)
