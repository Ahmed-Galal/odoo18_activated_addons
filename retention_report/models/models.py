from datetime import datetime, timedelta, date
import json

import pytz

from odoo import models, fields, api
import xlsxwriter
import io
import base64


class RetentionReport(models.Model):
    _name = 'retention.report'
    _description = 'Retention Report'

    def generate_retention_report(self, data):
        query = '''WITH primary_products AS (
                SELECT
                    so.id AS sale_order_id,
                    MIN(pt.name ->> 'en_US') AS primary_product,
                    MIN(pt.default_code) AS internal_ref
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
                    MAX(CASE
                        WHEN pt.name ->> 'en_US' = 'Premium' AND pt.is_primary = False THEN 'Premium'
                        ELSE NULL
                    END) AS package,
                    SUM(CASE
                        WHEN pt.name ->> 'en_US' = 'Premium' THEN 1
                        ELSE 0
                    END) AS premium_count,
                    SUM(CASE
                        WHEN pt.name ->> 'en_US' != 'Premium' THEN 1
                        ELSE 0
                    END) AS non_premium_count
                FROM
                    sale_order AS so
                INNER JOIN
                    sale_order_line AS sol ON so.id = sol.order_id
                INNER JOIN
                    product_product AS pp ON sol.product_id = pp.id
                INNER JOIN
                    product_template AS pt ON pp.product_tmpl_id = pt.id
                WHERE
                    pt.is_primary = False
                GROUP BY
                    so.id
            )

            SELECT
                so.id,
                so.name AS number,
                so.date_order,
                so.partner_id,
                so.amount_total,
                so.user_id,
                res_partner.name AS customer,
                res_partner.mobile AS customer_mobile,
                SUM(sale_order_line.product_uom_qty) AS total_qty,
                pp.primary_product AS products,
                MIN(pp.internal_ref) AS internal_ref,
                MIN(sp.delivery_date_smsa) AS date_done,
                MIN(sp.awb_number) AS awb_number,
                CASE
                    WHEN MIN(sp.delivery_date_smsa) IS NOT NULL THEN 'done'
                    ELSE 'not delivered' END AS state,
                npp.package,
                CASE
                    WHEN npp.premium_count > 0 AND npp.non_premium_count = 0 THEN 'premium_alone'
                    ELSE 'mixed'
                END AS product_type,
                (SELECT MIN(so_inner.date_order) FROM sale_order so_inner WHERE so_inner.partner_id = so.partner_id AND so.invoice_status in ('invoiced','no')) AS first_order_date
            FROM
                sale_order AS so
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
        term = 'WHERE '
        if data.get('date_from'):
            query += "WHERE so.date_order >= '%s' " % data.get('date_from')
            term = 'AND '
        if data.get('date_to'):
            query += term + "so.date_order <= '%s' " % data.get('date_to')
        if data.get('date_from') and data.get('date_to'):
            query += """ AND so.company_id = '%s' AND so.invoice_status in ('invoiced','no') AND so.is_replacement = False
                                AND (so.payment_status IS NULL OR so.payment_status != 'غير مدفوع') """  % self.env.company.id

        else:
            query += (""" WHERE so.company_id = '%s' AND so.invoice_status in ('invoiced','no') AND so.is_replacement = False 
                                AND (so.payment_status IS NULL OR so.payment_status != 'غير مدفوع') """ % self.env.company.id)
        query += """ GROUP BY
                        so.user_id, res_partner.name, res_partner.mobile,
                        so.partner_id, so.date_order, pp.primary_product, so.name, so.amount_total, so.id, npp.package, npp.premium_count, npp.non_premium_count
                    HAVING
                        pp.primary_product IS NOT NULL OR npp.premium_count > 0"""
        print(query)
        self._cr.execute(query)
        retention_reports = self._cr.dictfetchall()

        # Group orders by customer
        grouped_orders = {}
        for report in retention_reports:
            customer_mobile = report['customer_mobile']
            if customer_mobile in grouped_orders:
                grouped_orders[customer_mobile]['orders'].append(report)
            else:
                grouped_orders[customer_mobile] = {
                    'customer_mobile': customer_mobile,
                    'first_order_date': report['first_order_date'],

                    'orders': [report]
                }

        data['grouped_orders'] = list(grouped_orders.values())
        return data

    from datetime import datetime, timedelta

    def export_to_excel(self, data):
        # Create an in-memory output file for the new workbook.
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        worksheet = workbook.add_worksheet()

        # Write data headers
        headers = ['Patient Name', 'Customer mobile', 'Cohort', 'Order Number', 'Payment Date', 'Medication', 'Package',
                   'Amount Total', 'State', 'Delivery Date', 'AWB Number', 'Dose Number', 'Reorder Date', 'Is Active']
        for col_num, header in enumerate(headers):
            worksheet.write(0, col_num, header)

        row = 1
        current_date = datetime.now().date()
        for group in data['grouped_orders']:
            customer_mobile = group['customer_mobile']
            first_order_date = group['first_order_date']
            cohort = ''
            if first_order_date:
                if isinstance(first_order_date, object):
                    cohort = first_order_date.strftime('%B %Y')
                else:
                    cohort = first_order_date

            first_row = row
            dose_number = len(group['orders'])
            saxenda_first_order = True  # Initialize flag to identify the first Saxenda order
            for index, order in enumerate(group['orders']):
                worksheet.write(row, 0, order['customer'] if row == first_row else "")
                worksheet.write(row, 1, customer_mobile if row == first_row else "")
                worksheet.write(row, 2, cohort if row == first_row else "")
                worksheet.write(row, 3, order['number'])
                # Convert order date to string
                order_date = order['date_order']
                if isinstance(order_date, object):
                    order_date = order_date.strftime('%Y-%m-%d')
                worksheet.write(row, 4, order_date)
                worksheet.write(row, 5, order['products'])
                worksheet.write(row, 6, order['package'])
                worksheet.write(row, 7, order['amount_total'])
                worksheet.write(row, 8, order['state'])
                # Convert date_done to string and calculate reorder date
                date_done = order['date_done']
                reorder_date = 'N/A'
                if date_done and isinstance(date_done, object):
                    date_done_str = date_done.strftime('%Y-%m-%d')
                    if 'Z.203248.16769914870013266' in order['internal_ref']:  # Check if the product is Saxenda
                        if saxenda_first_order:
                            reorder_date = (order['date_done'] + timedelta(days=39)).strftime('%Y-%m-%d')
                        else:
                            reorder_date = (order['date_done'] + timedelta(days=28)).strftime('%Y-%m-%d')
                    else:
                        reorder_date = (order['date_done'] + timedelta(days=28)).strftime('%Y-%m-%d')
                else:
                    date_done_str = 'N/A'
                worksheet.write(row, 9, date_done_str)
                worksheet.write(row, 10, order['awb_number'])
                worksheet.write(row, 11, dose_number if row == first_row else "")
                worksheet.write(row, 12, reorder_date)

                # Check if this is the last order for the customer
                if index == len(group['orders']) - 1:
                    is_active = 'No'
                    if date_done:
                        date_done_date = date_done.date()  # Convert datetime to date
                        days_to_add = 45 if order['internal_ref'] and 'Z.203248.16769914870013266' in order[
                            'internal_ref'] and saxenda_first_order else 30
                        if date_done_date + timedelta(days=days_to_add) > current_date:
                            is_active = 'Yes'
                    worksheet.write(row, 13, is_active)

                # Mark the first Saxenda order as processed
                if order['internal_ref'] and 'Z.203248.16769914870013266' in order['internal_ref'] and saxenda_first_order:
                    saxenda_first_order = False

                row += 1
            # Add an empty row after each customer's orders for better readability
            row += 1

        workbook.close()
        output.seek(0)

        # Encode the output file to base64
        file_base64 = base64.b64encode(output.read()).decode('utf-8')

        return file_base64

    def get_retention_report(self, data):
        report_data = self.generate_retention_report(data)
        return self.export_to_excel(report_data)


class RetentionReportWizard(models.TransientModel):
    _name = 'retention.report.wizard'
    _description = 'Retention Report Wizard'

    date_from = fields.Datetime(string='Date From')
    date_to = fields.Datetime(string='Date To')
    report_file = fields.Binary(string='Report File')
    file_name = fields.Char(string='File Name', default='retention_report.xlsx')

    def generate_report(self):
        data = {
            'date_from': self.date_from,
            'date_to': self.date_to
        }
        report_model = self.env['retention.report']
        report_file_base64 = report_model.get_retention_report(data)

        self.write({
            'report_file': report_file_base64,
            'file_name': 'retention_report.xlsx'
        })

        return {
            'type': 'ir.actions.act_window',
            'res_model': 'retention.report.wizard',
            'view_mode': 'form',
            'res_id': self.id,
            'target': 'new',
        }
