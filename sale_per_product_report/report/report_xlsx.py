from odoo import models


class SalePerProductExcel(models.AbstractModel):
    _name = 'report.sale_per_product_excel'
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
            first_part = ['Product', 'Category', 'Qty', 'Price']
            second_part = data['dynamic_columns']
            third_part = ['Vat', 'Product Discount', 'Total']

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
                    obj.get('product', ''),
                    category,
                    obj.get('qty', 0),
                    obj.get('price_unit', 0)
                ]
                # Accumulate overall totals
                overall_total_qty += obj.get('qty', 0)
                overall_total_vat += obj.get('vat', 0)
                overall_total_discount += obj.get('product_discount', 0)
                overall_total_total += obj.get('total', 0)

                # Find the indices of 'Revenue' and 'Vat'
                price_index = all_columns.index('Price')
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
                    obj.get('total', 0)
                ])

                categories[category].append(row_data)

            # Write data rows grouped by category
            current_row = 2
            for category, rows in categories.items():
                # Write category name
                sheet.write(current_row, 1, category, header_format)
                current_row += 1

                # Write products in the category
                for row in rows:
                    sheet.write_row(current_row, 0, row, data_format)
                    sheet.set_row(current_row, 15)
                    current_row += 1

                # Calculate category totals
                if rows:
                    category_start_row = current_row - len(rows)  # Calculate starting row for category
                    # Calculate column sums dynamically for columns between 'Revenue' and 'Vat'
                    vat_index = all_columns.index('Vat')
                    dynamic_columns_indices = range(price_index + 1, vat_index)  # Indices for dynamic columns

                    # Construct SUM formulas for dynamic columns
                    sum_formulas = [f'SUM({chr(65 + idx)}{category_start_row + 1}:{chr(65 + idx)}{current_row})' for idx
                                    in dynamic_columns_indices]

                    qty_formula = f'=SUM(C{category_start_row + 1}:C{current_row})'
                    # Calculate the column letter dynamically based on the length of second_part
                    vat_column_letter = chr(69 + len(second_part))

                    # Create the SUM formula for VAT calculation
                    vat_formula = f'=SUM({vat_column_letter}{category_start_row + 1}:{vat_column_letter}{current_row})' #k
                    discount_formula = f'=SUM({chr(70 + len(second_part))}{category_start_row + 1}:{chr(70 + len(second_part))}{current_row})'  # 'l' for Product Discount
                    total_formula = f'=SUM({chr(71 + len(second_part))}{category_start_row + 1}:{chr(71 + len(second_part))}{current_row})'  # 'm' for Total

                    sheet.write(current_row, 0, 'Category Total', total_format)
                    sheet.write_formula(current_row, 2, qty_formula, total_format)
                    sheet.write_formula(current_row, 4 + len(second_part), vat_formula, total_format)
                    sheet.write_formula(current_row, 5 + len(second_part), discount_formula, total_format)
                    sheet.write_formula(current_row, 6 + len(second_part), total_formula, total_format)
                    for idx, formula in enumerate(sum_formulas, start=4):
                        sheet.write_formula(current_row, idx, formula, total_format)
                    current_row += 2  # Move to the next row for the next category

            # Write overall totals:
            overall_total_row = current_row
            sheet.write(overall_total_row, 1, 'Overall Total', total_format)
            sheet.write(overall_total_row, 2, overall_total_qty, total_format)
            sheet.write(overall_total_row, 4 + len(second_part), overall_total_vat, total_format)
            sheet.write(overall_total_row, 5 + len(second_part), overall_total_discount, total_format)
            sheet.write(overall_total_row, 6 + len(second_part), overall_total_total, total_format)
            # Write credit note information:
            credit_note_count = data['credit_note'].get('credit_note_count', 0)
            total_credit_value = data['credit_note'].get('total_credit_value', 0)

            credit_note_row = overall_total_row + 2
            sheet.write(credit_note_row, 1, 'Credit Notes Count', header_format)
            sheet.write(credit_note_row, 2, credit_note_count, data_format)
            sheet.write(credit_note_row + 1, 1, 'Total Credit Value', header_format)
            sheet.write(credit_note_row + 1, 2, total_credit_value, data_format)