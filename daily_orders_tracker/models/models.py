from odoo import models, fields, api
from datetime import date as dt_date
import pytz
import logging

_logger = logging.getLogger(__name__)


class SaleOrderReport(models.AbstractModel):
    _name = 'report.daily_orders_tracker.sale_order_report_template'
    _description = 'Sale Order Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        start_date = data.get('start_date')
        end_date = data.get('end_date')

        # Get user timezone
        user_tz = self.env.user.tz or 'UTC'
        user_timezone = pytz.timezone(user_tz)

        start_date = fields.Datetime.from_string(start_date)
        end_date = fields.Datetime.from_string(end_date)
        sale_orders = self.env['sale.order'].search([
            ('date_order', '>=', start_date),
            ('date_order', '<=', end_date),
            ('invoice_status', '!=', 'to invoice'),
            ('is_replacement', '!=', True),
            ('state', '=', 'sale')
        ])

        report_data = {}
        total_sales = 0.0
        total_orders = 0

        for order in sale_orders:
            # Convert order date to user's timezone
            order_date = order.date_order.astimezone(user_timezone).date()
            if order_date not in report_data:
                report_data[order_date] = {
                    'new_customers': 0,
                    'resub_customers': 0,
                    'total_customers': 0,
                    'sales': 0.0,
                }

            if order.is_first_order:
                report_data[order_date]['new_customers'] += 1
            else:
                report_data[order_date]['resub_customers'] += 1

            report_data[order_date]['total_customers'] += 1
            report_data[order_date]['sales'] += order.amount_untaxed  # Use amount_untaxed
            total_sales += order.amount_untaxed  # Use amount_untaxed
            total_orders += 1

        # Calculate percentages and AOV with consistent rounding
        for date, data in report_data.items():
            data['sales'] = round(data['sales'], 2)
            data['percent_new'] = round((data['new_customers'] / data['total_customers']) * 100, 2) if data[
                'total_customers'] else 0
            data['percent_resub'] = round((data['resub_customers'] / data['total_customers']) * 100, 2) if data[
                'total_customers'] else 0
            data['aov'] = round(data['sales'] / data['total_customers'], 2) if data['total_customers'] else 0

        total_aov = round(total_sales / total_orders, 2) if total_orders else 0
        rounded_total_sales = round(total_sales, 2)
        formatted_total_sales = f'{rounded_total_sales:,.2f} SAR'
        formatted_total_aov = f'{round(total_aov, 2):,.2f} SAR'

        _logger.info(f'Total Sales: {total_sales}, Formatted Total Sales: {formatted_total_sales}')
        _logger.info(f'Total Orders: {total_orders}')
        _logger.info(f'Total AOV: {total_aov}, Formatted Total AOV: {formatted_total_aov}')

        return {
            'doc_ids': docids,
            'doc_model': 'sale.order.report.wizard',
            'docs': report_data,
            'data': {
                'start_date': start_date.astimezone(user_timezone).strftime('%Y-%m-%d %H:%M:%S'),
                'end_date': end_date.astimezone(user_timezone).strftime('%Y-%m-%d %H:%M:%S'),
                'total_sales': formatted_total_sales,
                'total_customers': total_orders,
                'total_aov': formatted_total_aov,
                'footer_total_aov': formatted_total_aov,
                'today_date': dt_date.today().strftime('%Y-%m-%d')
            },
        }
