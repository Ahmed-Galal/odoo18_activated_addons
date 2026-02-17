# -*- coding: utf-8 -*-

import base64
import csv
import io
import logging
from datetime import datetime

from odoo import models, fields, api


class ImportedData(models.Model):
    _name = 'imported.data'
    _description = 'Imported Data'

    partner_name = fields.Char(string='Partner Name')
    mobile = fields.Char(string='Mobile')
    email = fields.Char(string='Email')
    city = fields.Char(string='City')

    product_reference = fields.Char(string='Product Reference')
    order_id = fields.Integer(string='order_id')
    product_price_exclude_vat = fields.Float(string='Product Price Excl.VAT')
    product_vat_value = fields.Float(string='Product VAT Value')
    product_price_include_vat = fields.Float(string='Product Price Incl.VAT')
    order_status = fields.Char(string='Order Status')
    shipping = fields.Float(string='shipping')
    data_file = fields.Binary(string='Data File')
    updated_at = fields.Datetime(string='updated_at')
    add_date = fields.Datetime(string='add_date')
    payment_status = fields.Char(string='payment_status')
    product_id = fields.Char(string='Product_id')
    product_name = fields.Char(string='product_name')
    product_qty = fields.Integer(string='product_qty')
    discount = fields.Float(string='discount')
    Total = fields.Float(string='Total')
    coupon_code = fields.Char(string='coupon_code')
    coupon_name = fields.Char(string='coupon_name')
    unit_price = fields.Float(string='unit_price')

    def import_data_from_excel(self):
        if self.data_file:
            # Decode base64 data and create an IO stream
            excel_data = base64.b64decode(self.data_file)
            excel_stream = io.BytesIO(excel_data)

            # Read CSV data using the csv module with the correct delimiter
            excel_stream.seek(0)  # Reset stream position to the beginning
            excel_text = excel_stream.read().decode('utf-8')  # Decode bytes to string

            # Determine the delimiter based on the file content (e.g., ',' or '\t')
            delimiter = ',' if ',' in excel_text else '\t'

            csv_data = csv.DictReader(io.StringIO(excel_text), delimiter=delimiter)
            print(f"CSV Header: {csv_data.fieldnames}")  # Debug: Check the parsed headers

            for row in csv_data:
                try:
                    # Convert specific fields to desired types
                    product_vat_value = float(row['vat']) if row['vat'].strip() else 0.0
                    product_price_include_vat = float(row['sub_totals']) if row['sub_totals'].strip() else 0.0
                    shipping_cost = float(row['shipping']) if row['shipping'].strip() else 0.0

                    # Process each row of data and create/update records
                    updated_at = self.parse_datetime(row.get('last_update_at')) if row.get('last_update_at') else None
                    add_date = self.parse_datetime(row.get('added_at')) if row.get('added_at') else None

                    imported_data = self.create({
                        'partner_name': row.get('customer_name', ''),
                        'mobile': row.get('customer_mobile', ''),
                        'email': row.get('customer_email', ''),
                        'city': row.get('shipping_city', ''),
                        'product_reference': row.get('sku', ''),
                        'product_price_exclude_vat': float(row.get('unit_price', 0.0)),
                        'product_vat_value': product_vat_value,
                        'product_price_include_vat': product_price_include_vat,
                        'order_status': row.get('order_status', ''),
                        'shipping': shipping_cost,
                        'order_id': int(row.get('id', 0)),
                        'updated_at': updated_at,
                        'add_date': add_date,
                        'product_name': row.get('product_name', ''),
                        'unit_price': row.get('unit_price', ''),
                        'product_qty': row.get('quantity', ''),
                        'discount': row.get('discount', ''),
                        'Total': row.get('total', ''),
                        'coupon_code': row.get('coupon_code', ''),
                        'coupon_name': row.get('coupon_name', ''),
                        'payment_status': row.get('payment_status', '')
                    })
                except ValueError as e:
                    # Handle specific conversion errors here
                    print(f"Error converting value: {e}")
                    continue  # Skip current row and proceed to the next one

    def parse_datetime(self, datetime_str):
        if datetime_str:
            try:
                return datetime.strptime(datetime_str, '%Y-%m-%d %I:%M %p')
            except ValueError:
                return None
        return None

    # class SaleOrderCreator(models.TransientModel):
    #     _name = 'sale.order.creator'
        #
        # def create_sale_orders(self):
        #     # Construct the datetime object for the year boundary (January 1, year)
        #     end_of_year = datetime(2024, 1, 1)
        #     imported_data_records = self.env['imported.data'].search([('add_date', '<', end_of_year)])
        #     # imported_data_records = self.env['imported.data'].search([('order_id', '<', '24048152')])
        #     payment_status = None
        #     order_status = None
        #     add_date = None
        #     # Group data by order_id
        #     order_products = {}
        #     for record in imported_data_records:
        #         if record.order_id not in order_products:
        #             order_products[record.order_id] = []
        #         order_products[record.order_id].append(record)
        #     # Create sale orders and order lines
        #     for order_id, products in order_products.items():
        #         partner_info = {
        #             'name': products[0].partner_name,
        #             'mobile': products[0].mobile,
        #             'email': products[0].email,
        #             'city': products[0].city,
        #         }
        #         customer_in_odoo = self.env['res.partner'].sudo().search([('mobile', '=', partner_info.get('mobile'))],
        #                                                                  limit=1)
        #         if not customer_in_odoo:
        #             customer_in_odoo = self.env['res.partner'].sudo().create(
        #                 {'name': partner_info.get('name'), 'mobile': partner_info.get('mobile'),
        #                  'email': partner_info.get('email'),
        #                  'city': partner_info.get('city')})
        #         order_line_vals = []
        #         for product in products:
        #             order_line_vals.append((0, 0, self.prepare_order_line(product)))
        #             if product.payment_status:
        #                 payment_status = product.payment_status
        #             if product.order_status:
        #                 order_status = product.order_status
        #             if product.add_date:
        #                 add_date = product.add_date
        #             if product.add_date:
        #                 add_date = product.add_date
        #         # Convert add_date to a datetime object if it's not None
        #         print("date_time", add_date)
        #         if add_date:
        #             try:
        #                 add_date = fields.Datetime.to_datetime(add_date)
        #             except ValueError:
        #                 add_date = None  # Handle the case where add_date is not a valid datetime
        #         # Check if shipping isn't 0 to add standard delivery product
        #         if any(product.shipping != 0 for product in products):
        #             standard_delivery_product = self.env['product.product'].sudo().search(
        #                 [('name', '=', 'Standard delivery')], limit=1)
        #             if standard_delivery_product:
        #                 order_line_vals.append((0, 0, {
        #                     'product_id': standard_delivery_product.id,
        #                     'product_uom_qty': 1,
        #                     'price_unit': products[0].shipping  # Assuming shipping price is consistent for the order
        #                 }))
        #
        #         sale_order_vals = {
        #             'partner_id': customer_in_odoo.id,
        #             'order_line': order_line_vals,
        #             'date_order': add_date,
        #             'validity_date': add_date,
        #             'order_status': order_status,
        #             'payment_status': payment_status,
        #             # Assuming same payment status for all products in an order
        #         }
        #         sale_order = self.env['sale.order'].create(sale_order_vals)
        #         # You can perform additional operations or validations here
        #
        # def prepare_order_line(self, product):
        #     order_line_vals = {
        #         'product_id': int(product.product_id),
        #         'product_uom_qty': 1,  # Assuming quantity is 1 for each product
        #         'price_unit': product.product_price_exclude_vat,
        #     }
        #     return order_line_vals
