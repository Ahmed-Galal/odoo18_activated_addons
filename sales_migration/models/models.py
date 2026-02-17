from odoo import models, fields, api
import base64
import pandas as pd
from io import BytesIO



class SalesFileUpload(models.Model):
    _name = 'sales.file.upload'
    _description = 'Sales File Upload'

    name = fields.Char(string="File Name")
    file_data = fields.Binary(string="Upload File")
    file_name = fields.Char(string="File Name")

    def process_file(self):
        """ This method will be triggered to process the uploaded file """
        for record in self:
            if record.file_data:
                try:
                    # Decode the uploaded file data
                    file_content = base64.b64decode(record.file_data)
                    file_io = BytesIO(file_content)

                    # Use Pandas to read the Excel file from the binary data
                    df = pd.read_excel(file_io)

                    # Validate file content before processing
                    required_columns = ['Sale', 'Product', 'Medicine price', 'Shipping fees', 'Tamara fees',
                                        'Tabby fees', 'Premium', 'Discount', 'Vat']


                    # Drop rows where any of the required columns have NaN values
                    df = df.dropna(subset=required_columns)

                    # Call the method to create journal entries from the sales data
                    self.create_journal_entries_from_sales(df)

                except Exception as e:
                    raise print(f"Error processing file: {e}")

    def create_journal_entries_from_sales(self, df):
        """ Logic for creating journal entries from the Excel file """
        for _, row in df.iterrows():
            sale_reference = row['Sale']
            product_name = row['Product']
            product_price = row['Medicine price']
            shipping_fees = row['Shipping fees']
            tamara_fees = row.get('Tamara fees', 0)
            tabby_fees = row.get('Tabby fees', 0)
            premium = row.get('Premium', 0)
            needles = row.get('Needles', 0)
            discount = row.get('Discount', 0)
            vat = row.get('Vat', 0)
            payment_method = row['Payment method']
            quantity = row['Quantity']  # Fetch quantity from the file
            amount_total = product_price + shipping_fees - discount + vat + tamara_fees + tabby_fees + premium + needles

            # Fetch the date from the "Date Order" column
            order_date = row['Date Order']
            journal_entry_vals = {
                'journal_id': self._get_sales_journal_id(),
                'date': order_date,  # Set journal entry date to "Date Order"
                'ref': sale_reference,
                'line_ids': [],
            }

            journal_lines = []

            # Step 2: Add Sales Revenue line (Credit)
            if product_price > 0:
                sales_revenue_account = self.env['account.account'].search([('name', '=', '4000 · Sales Revenue')],
                                                                           limit=1)
                journal_lines.append((0, 0, {
                    'account_id': sales_revenue_account.id,
                    'credit': product_price,  # Sales revenue is credited
                    'name': product_name,
                }))

            # Step 3: Add Premium Care line (Credit) if premium > 0
            if premium > 0:
                premium_care_account = self.env['account.account'].search([('name', '=', '4041 - Premium care')],
                                                                          limit=1)
                journal_lines.append((0, 0, {
                    'account_id': premium_care_account.id,
                    'credit': premium,
                    'name': 'Premium Care',
                }))
            # Step 4: Add Needles line (Credit) if needles > 0
            if needles > 0:
                needles_account = self.env['account.account'].search([('name', '=', 'Needles  -New GL')],
                                                                     limit=1)
                if needles_account:
                    journal_lines.append((0, 0, {
                        'account_id': needles_account.id,
                        'credit': needles,
                        'name': 'Needles',
                    }))
            # Step 5: Add Shipping Revenue line (Credit) if shipping fees > 0
            if shipping_fees > 0:
                shipping_revenue_account = self.env['account.account'].search(
                    [('name', '=', '4040 · Shipping Revenue')], limit=1)
                journal_lines.append((0, 0, {
                    'account_id': shipping_revenue_account.id,
                    'credit': shipping_fees,
                    'name': 'Shipping Revenue',
                }))

            # Step 6: Add Other Revenue line (Credit) for Tamara/Tabby fees if applicable
            if tamara_fees > 0:
                other_revenue_account = self.env['account.account'].search([('name', '=', '4042 - Other Revenue')],
                                                                           limit=1)
                journal_lines.append((0, 0, {
                    'account_id': other_revenue_account.id,
                    'credit': tamara_fees,
                    'name': 'Tamara Fees',
                }))
            elif tabby_fees > 0:
                other_revenue_account = self.env['account.account'].search([('name', '=', '4042 - Other Revenue')],
                                                                           limit=1)
                journal_lines.append((0, 0, {
                    'account_id': other_revenue_account.id,
                    'credit': tabby_fees,
                    'name': 'Tabby Fees',
                }))

            # Step 7: Add VAT Payable line (Credit) if vat > 0
            if vat > 0:
                vat_account = self.env['account.account'].search([('name', '=', '2490 - VAT Payable -2495 Output VAT')],
                                                                 limit=1)
                journal_lines.append((0, 0, {
                    'account_id': vat_account.id,
                    'credit': vat,
                    'name': 'VAT Payable',
                }))

            # Step 8: Add Discount line (Debit) if discount > 0
            if discount > 0:
                discount_account = self.env['account.account'].search([('name', '=', '4010 · Discount on sale')],
                                                                      limit=1)
                journal_lines.append((0, 0, {
                    'account_id': discount_account.id,
                    'debit': discount,
                    'name': 'Discount',
                }))

            # Step 9: Add Cost of Goods Sold (COGS) line (Debit)
            if product_price > 0:
                # Define fixed costs for each product
                product_cost_mapping = {
                    'Mounjaro': 1135.95,
                    'Ozempic': 351.55,
                    'Saxenda': 757.65,
                    'Rybelsus': 415.19,
                }
                product = self.env['product.template'].search([('brand_name', '=', product_name)], limit=1)
                product_cost = product_cost_mapping.get(product_name, 0)  # Get cost based on product name
                cogs_account = self.env['account.account'].search([('name', '=', '5000 · Cost of Goods Sold')], limit=1)
                total_cogs = product_cost * quantity  # Multiply COGS by quantity

                if cogs_account and product_cost:
                    journal_lines.append((0, 0, {
                        'account_id': cogs_account.id,
                        'debit': total_cogs,  # Use product cost for COGS
                        'name': 'Cost of Goods Sold',
                    }))

                # Step 10: Add Inventory/Stock line (Credit) for reducing stock
                stock_account = product.categ_id.property_stock_valuation_account_id
                if stock_account and product_cost:
                    journal_lines.append((0, 0, {
                        'account_id': stock_account.id,
                        'credit': total_cogs,  # Match the cost for inventory out
                        'name': 'Inventory Out',
                    }))
            # Step 11: Add Payment Account line (Debit) based on payment method
            if payment_method == 'Tamara':
                payment_account = self.env['account.account'].search([('name', '=', '1061-Tamara')], limit=1)
                if payment_account:
                    journal_lines.append((0, 0, {
                        'account_id': payment_account.id,
                        'debit': amount_total,
                        'name': 'Tamara Payment',
                    }))
            elif payment_method == 'tabby fee':
                payment_account = self.env['account.account'].search([('name', '=', '1062 -Tabby fee')], limit=1)
                if payment_account:
                    journal_lines.append((0, 0, {
                        'account_id': payment_account.id,
                        'debit': amount_total,
                        'name': 'Tabby Payment',
                    }))
            elif payment_method == 'Zid':
                payment_account = self.env['account.account'].search([('name', '=', '1060 - Zid')], limit=1)
                if payment_account:
                    journal_lines.append((0, 0, {
                        'account_id': payment_account.id,
                        'debit': amount_total,
                        'name': 'Zid Payment',
                    }))

            journal_entry_vals['line_ids'] = journal_lines
            self.env['account.move'].create(journal_entry_vals)

    def _get_sales_journal_id(self):
        """ Return the sales journal id """
        journal = self.env['account.journal'].search([('code', '=', 'MISC')], limit=1)
        return journal.id if journal else False
