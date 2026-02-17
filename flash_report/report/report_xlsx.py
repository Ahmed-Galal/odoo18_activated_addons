from odoo import models

class SalePerProductExcel(models.AbstractModel):
    _name = 'report.flash_excel'
    _inherit = 'report.report_xlsx.abstract'

    def generate_xlsx_report(self, workbook, data, model_data):
        # Define formats:
        header_format = workbook.add_format(
            {'border': 2, 'border_color': 'black', 'bold': True, 'font_color': 'white',
             'align': 'center', 'valign': 'vcenter', 'size': 12, 'fg_color': '#32CD32', })
        data_format = workbook.add_format(
            {'border': 1, 'border_color': 'black', 'align': 'center',
             'font_color': 'black', 'bold': False, 'size': 12,
             'text_wrap': 'true', 'valign': 'vcenter', 'num_format': '#,##0.00', })
        total_format = workbook.add_format(
            {'border': 2, 'border_color': 'black', 'align': 'center',
             'font_color': 'black', 'bold': True, 'size': 12,
             'text_wrap': 'true', 'valign': 'vcenter', 'num_format': '#,##0.00', })

        if data['records']:
            sheet = workbook.add_worksheet()
            sheet.set_column('A:A', 30)
            sheet.set_column('B:AZ', 15)

            # Write header row:
            first_part = ['Category', 'Number of orders ', 'Product Revenue']
            second_part = data['dynamic_columns']
            third_part = ['Vat', 'Product Discount', 'Total','COGS','Moyassar Payment','Tabby Payment','Tamara payment','R&D']

            all_columns = first_part + second_part + third_part
            for i, column_name in enumerate(all_columns):
                sheet.write(1, i, column_name, header_format)

            # Group data by category
            categories = {}
            overall_total_qty = 0
            overall_total_vat = 0
            overall_total_discount = 0
            overall_total_total = 0
            for obj in data['records']:
                category = obj.get('categ_name', '')
                if category not in categories:
                    categories[category] = []

                # Only include relevant data for the row
                row_data = [
                    category,
                    obj.get('qty', 0),
                    obj.get('revenue', 0)
                ]
                # Accumulate overall totals
                overall_total_qty += obj.get('qty', 0)
                overall_total_vat += obj.get('vat', 0)
                overall_total_discount += obj.get('product_discount', 0)
                overall_total_total += obj.get('total', 0)

                # Find the indices of 'Revenue' and 'Vat'
                price_index = all_columns.index('Product Revenue')
                vat_index = all_columns.index('Vat')

                # Append dynamic column values between 'Revenue' and 'Vat'
                start_index = price_index + 1
                end_index = vat_index
                all_values = list(obj.values())
                for idx in range(start_index, end_index):
                    if idx < len(all_columns):  # Ensure index is within bounds
                        row_data.append(all_values[idx])

                row_data.extend([
                    obj.get('vat', 0),
                    obj.get('product_discount', 0),
                    obj.get('total', 0),
                    obj.get('cogs', 0),
                    obj.get('moyassar_payment', 0),
                    obj.get('tabby_payment', 0),
                    obj.get('tamara_payment', 0),
                    obj.get('saud_order', 0)
                ])

                categories[category].append(row_data)

            # Write data rows grouped by category
            current_row = 2
            for category, rows in categories.items():
                # Write category name
                sheet.write(current_row, 0, category, data_format)

                for row in rows:
                    for col_num, cell_value in enumerate(row):
                        sheet.write(current_row, col_num, cell_value, data_format)
                    current_row += 1
