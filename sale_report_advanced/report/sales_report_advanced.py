import json

from odoo import models


class SalePerProductExcel(models.AbstractModel):
    _name = 'report.sale_advanced_excel'
    _inherit = 'report.report_xlsx.abstract'

    def generate_xlsx_report(self, workbook, data, model_data):
        # Create a worksheet
        worksheet = workbook.add_worksheet('Product Sales Report')

        # Define cell formats
        bold_format = workbook.add_format({'bold': True})

        # Write headers
        headers = ['Product', 'Total Quantity Sold', 'Total Cost', 'Total Price', 'Profit']
        for col, header in enumerate(headers):
            worksheet.write(0, col, header, bold_format)

        # Get filters from data (assuming data dictionary has 'date_from', 'date_to')
        start_date = data.get('from_date')
        end_date = data.get('to_date')
        print(start_date,".....",end_date)
        # Domain for filtering sale orders
        domain = [('state', '!=', 'cancel')]
        if start_date and end_date:
            domain.append(('date_order', '>=', start_date))
            domain.append(('date_order', '<=', end_date))

        # Query sale orders with filtering
        sales_orders = self.env['sale.order'].search(domain)
        print("sales_orders",sales_orders)
        # Calculate product totals for Excel report
        product_totals = {}
        for order in sales_orders:
            for line in order.order_line:
                product = line.product_id
                if product not in product_totals:
                    product_totals[product] = {
                        'quantity': 0,
                        'cost': 0.0,
                        'price': 0.0,
                        'profit': 0.0
                    }
                product_totals[product]['quantity'] += line.product_uom_qty
                product_totals[product]['cost'] += line.purchase_price
                product_totals[product]['price'] += line.price_total
                # Calculate profit for each product
                profit = round(line.product_id.list_price - line.purchase_price, 2)
                product_totals[product]['profit'] += profit

        # Write product sales data to worksheet
        row = 1
        for product, totals in product_totals.items():
            worksheet.write(row, 0, product.name or '')
            worksheet.write(row, 1, totals['quantity'])
            worksheet.write(row, 2, totals['cost'])
            worksheet.write(row, 3, totals['price'])
            worksheet.write(row, 4, totals['profit'])
            row += 1

        # Close workbook and return action
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s?download=true' % (workbook.filename),
            'target': 'self',
        }