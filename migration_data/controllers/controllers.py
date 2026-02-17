# -*- coding: utf-8 -*-
import logging
from datetime import datetime

from odoo import http
from odoo.http import request

from odoo.exceptions import ValidationError

from odoo import fields
from odoo import api

_logger = logging.getLogger(__name__)


# class MigrationData(http.Controller):
#     @http.route('/migration_data/migration_data', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/migration_data/migration_data/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('migration_data.listing', {
#             'root': '/migration_data/migration_data',
#             'objects': http.request.env['migration_data.migration_data'].search([]),
#         })

#     @http.route('/migration_data/migration_data/objects/<model("migration_data.migration_data"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('migration_data.object', {
#             'object': obj
#         })
def api_key_required(func):
    def wrapper(*args, **kwargs):
        api_key = request.httprequest.headers.get("Authorization")

        if not api_key:
            result = {}
            result['status_code'] = 400
            return result

        user_id = request.env["res.users.apikeys"]._check_credentials(
            scope="rpc", key=api_key
        )

        if not user_id:
            result = {}
            result['status_code'] = 400
            return result
        request.update_env(user_id)
        return func(*args, **kwargs)

    return wrapper


class SaleOrderApiController(http.Controller):

    @http.route('/api/create_sale_orders', type='json', auth='none', methods=['POST'])
    @api_key_required
    def create_sale_orders_api(self, **kwargs):
        try:
            self.create_sale_orders()
            return {'success': True, 'message': 'Sale orders created successfully'}
        except ValidationError as e:
            _logger.error("Validation error: %s", str(e))
            return {'success': False, 'message': str(e)}
        except Exception as e:
            _logger.error("An error occurred: %s", str(e))
            return {'success': False, 'message': 'An error occurred: {}'.format(str(e))}

    def create_sale_orders(self):
        end_of_year = datetime(2024, 1, 1)
        batch_size = 100  # Adjust batch size as necessary

        try:
            imported_data_records = request.env['imported.data'].sudo().search([('add_date', '!=', None)])
            # imported_data_records = request.env['imported.data'].sudo()
            _logger.info("Fetched %d imported data records", len(imported_data_records))

            # Process the fetched records in batches
            self.process_records_in_batches(imported_data_records, batch_size)

        except Exception as e:
            _logger.error("Error searching imported data records: %s", str(e))
            raise ValidationError("Failed to search imported data records.")

    def process_records_in_batches(self, records, batch_size):
        order_products = {}
        for record in records:
            order_products.setdefault(record.order_id, []).append(record)

        customer_in_odoo_dict = {}
        sales_order_list = []

        for order_id, products in order_products.items():
            customer_in_odoo = self.get_or_create_customer(products[0], customer_in_odoo_dict)
            sales_order_vals = self._process_order_batch(products, customer_in_odoo)
            sales_order_list.append(sales_order_vals)

            # Process in batches
            if len(sales_order_list) >= batch_size:
                self.create_and_commit_orders(sales_order_list)
                sales_order_list = []

        # Process any remaining orders
        if sales_order_list:
            self.create_and_commit_orders(sales_order_list)

    def get_or_create_customer(self, product, customer_dict):
        customer_in_odoo = customer_dict.get(product.mobile)
        if not customer_in_odoo:
            partner_info = {
                'name': product.partner_name,
                'mobile': product.mobile,
                'email': product.email,
                'city': product.city,
            }
            try:
                customer_in_odoo = request.env['res.partner'].sudo().search(
                    [('mobile', '=', partner_info['mobile'])], limit=1)
                if not customer_in_odoo:
                    customer_in_odoo = request.env['res.partner'].sudo().create(partner_info)
                customer_dict[product.mobile] = customer_in_odoo
            except Exception as e:
                _logger.error("Error searching or creating partner with mobile %s: %s", partner_info['mobile'], str(e))
                raise ValidationError(
                    "Failed to search or create partner with mobile {}".format(partner_info['mobile']))
        return customer_in_odoo

    def create_and_commit_orders(self, sales_order_list):
        try:
            request.env['sale.order'].sudo().create(sales_order_list)
            request.env.cr.commit()
            _logger.info("Created and committed %d sales orders", len(sales_order_list))
        except Exception as e:
            _logger.error("Error creating or committing sale orders: %s", str(e))
            raise ValidationError("Failed to create or commit sale orders.")

    def _process_order_batch(self, products, customer_in_odoo):
        order_line_vals = []
        payment_status = None
        order_status = None
        add_date = None

        standard_delivery_product = request.env['product.product'].sudo().search(
            [('default_code', '=', 'Delivery_007')], limit=1)
        discount_product = request.env['product.product'].sudo().search(
            [('default_code', '=', 'discount_007')], limit=1)
        for product in products:
            order_line_vals.append((0, 0, self.prepare_order_line(product)))
            order_id = product.order_id
            if product.payment_status:
                payment_status = product.payment_status
            if product.order_status:
                order_status = product.order_status
            if product.add_date:
                add_date = product.add_date

        if any(product.shipping != 0 for product in products) and standard_delivery_product:
            order_line_vals.append((0, 0, {
                'product_id': standard_delivery_product.id,
                'product_uom_qty': 1,
                'price_unit': products[0].shipping if isinstance(products[0].shipping, (int, float)) else 0.0
            }))
        # Calculate total discount and determine the applicable tax
        if any(product.discount != 0 for product in products) and discount_product:
            total_discount = sum(product.discount for product in products if product.discount)
            applicable_tax_id = None

            # Check VAT values and get the corresponding tax
            for product in products:
                if product.product_vat_value > 0:
                    tax = request.env['account.tax'].sudo().search(
                        [('type_tax_use', '=', 'sale'), ('amount', '=', product.product_vat_value * 100)], limit=1)
                    if tax:
                        applicable_tax_id = tax.id
                        break

            order_line_vals.append((0, 0, {
                'product_id': discount_product.id,
                'product_uom_qty': 1,
                'price_unit': -total_discount,  # Add discount as a negative value
                'tax_id': [(6, 0, [applicable_tax_id])] if applicable_tax_id else False  # Add tax if applicable
            }))

        sale_order_vals = {
            'partner_id': customer_in_odoo.id,
            'order_line': order_line_vals,
            'date_order': add_date,
            'state': 'draft',  # Ensure the sale order is created in draft status
            'validity_date': add_date,
            'order_status': order_status,
            'payment_status': payment_status,
            'order_id': order_id
        }

        return sale_order_vals

    def prepare_order_line(self, product):
        order_line_vals = {
            'product_id': int(product.product_id),
            'product_uom_qty': product.product_qty if product.product_qty else 1,
            'price_unit': product.product_price_exclude_vat if isinstance(product.product_price_exclude_vat,
                                                                          (int, float)) else 0.0,
        }
        return order_line_vals

    # unused
    @http.route('/api/create_and_confirm_sale_orders', type='json', auth='none', methods=['POST'])
    @api_key_required
    def create_and_confirm_sale_orders_api(self, **kwargs):
        try:
            self.create_and_confirm_sale_orders()
            return {'success': True, 'message': 'Sale orders created and processed successfully'}
        except ValidationError as e:
            _logger.error("Validation error: %s", str(e))
            return {'success': False, 'message': str(e)}
        except Exception as e:
            _logger.error("An error occurred: %s", str(e))
            return {'success': False, 'message': 'An error occurred: {}'.format(str(e))}

    def create_and_confirm_sale_orders(self):
        start_of_year = fields.Date.from_string('2024-12-31')
        end_of_period = fields.Date.from_string('2024-01-02')

        batch_size = 100  # Adjust batch size as necessary

        try:
            # imported_data_records = request.env['imported.data'].sudo().search([('add_date', '>=', start_of_year)])
            imported_data_records = request.env['imported.data'].sudo().search([('order_id', '=', '36919597')])
            _logger.info("Fetched %d imported data records", len(imported_data_records))

            # Process the fetched records in batches
            self.process_records_2024_in_batches(imported_data_records, batch_size)

        except Exception as e:
            _logger.error("Error searching imported data records: %s", str(e))
            raise ValidationError("Failed to search imported data records.")

    def process_records_2024_in_batches(self, records, batch_size):
        order_products = {}
        for record in records:
            order_products.setdefault(record.order_id, []).append(record)

        customer_in_odoo_dict = {}
        sales_order_list = []

        for order_id, products in order_products.items():
            customer_in_odoo = self.get_or_create_customer(products[0], customer_in_odoo_dict)
            sales_order_vals = self._process_order_batch(products, customer_in_odoo)
            sales_order_list.append(sales_order_vals)

            # Process in batches
            if len(sales_order_list) >= batch_size:
                self.create_and_confirm_orders(sales_order_list)
                sales_order_list = []

        # Process any remaining orders
        if sales_order_list:
            self.create_and_confirm_orders(sales_order_list)

    def get_or_create_customer(self, product, customer_dict):
        customer_in_odoo = customer_dict.get(product.mobile)
        if not customer_in_odoo:
            partner_info = {
                'name': product.partner_name,
                'mobile': product.mobile,
                'email': product.email,
                'city': product.city,
            }
            try:
                customer_in_odoo = request.env['res.partner'].sudo().search(
                    [('mobile', '=', partner_info['mobile'])], limit=1)
                if not customer_in_odoo:
                    # _logger.error("Error searching or creating partner with mobile %s: %s", partner_info['mobile'])
                    customer_in_odoo = request.env['res.partner'].sudo().create(partner_info)
                customer_dict[product.mobile] = customer_in_odoo
            except Exception as e:
                _logger.error("Error searching or creating partner with mobile %s: %s", partner_info['mobile'],
                              str(e))
                raise ValidationError(
                    "Failed to search or create partner with mobile {}".format(partner_info['mobile']))
        return customer_in_odoo

    def create_and_confirm_orders(self, sales_order_list):
        try:
            for sale_order_vals in sales_order_list:
                order_status = sale_order_vals.pop('order_status', None)
                payment_status = sale_order_vals.pop('payment_status', None)
                add_date = sale_order_vals.pop('date_order', fields.Date.today())
                sale_order = request.env['sale.order'].sudo().create(sale_order_vals)
                sale_order.date_order = add_date
                request.env.cr.commit()
                _logger.info("Created sale order ID %d", sale_order.id)
                if payment_status == 'مدفوع':
                    self.confirm_order(sale_order, add_date, mark_paid=True)
                    if order_status in ('تم التوصيل', 'تم الإلغاء'):
                        self.validate_delivery(sale_order, add_date)
                elif payment_status == ' غير مدفوع':
                    if order_status == 'تم التوصيل':
                        self.validate_delivery(sale_order, add_date)
                        self.confirm_order(sale_order, add_date, mark_paid=True)  #
                # if order_status == 'جديد':
                #     if payment_status == 'مدفوع':
                #         self.confirm_order(sale_order, mark_paid=True)
                #     # Leave as draft if not paid
                # elif order_status == 'تم الإلغاء':
                #     sale_order.action_cancel()
                #     _logger.info("Canceled sale order ID %d", sale_order.id)
                # elif order_status == 'تم التوصيل':
                #     self.confirm_order(sale_order, mark_paid=(payment_status == 'مدفوع'))
                #     self.validate_delivery(sale_order)
                # else:
                #     self.confirm_order(sale_order, mark_paid=(payment_status == 'مدفوع'))

                # Handle manufacturing transactions
                if self.contains_manufacturing_product(sale_order):
                    self.process_manufacturing_order(sale_order, add_date)
            request.env.cr.commit()
        except Exception as e:
            _logger.error("Error processing sale orders: %s", str(e))
            raise ValidationError("Failed to process sale orders.")

    def contains_manufacturing_product(self, sale_order):
        manufacturing_references = ['Z.203248.170118293498432', 'Z.203248.17041012711190538']
        for line in sale_order.order_line:
            if line.product_id.default_code in manufacturing_references:
                return True
        return False

    def process_manufacturing_order(self, sale_order, add_date):
        manufacturing_references = ['Z.203248.170118293498432', 'Z.203248.17041012711190538']
        for line in sale_order.order_line:
            product = line.product_id
            if product.default_code in manufacturing_references:
                mrp_production = request.env['mrp.production'].sudo().search([
                    ('product_id', '=', product.id),
                    ('origin', '=', sale_order.name),
                    ('state', 'not in', ['done', 'cancel'])
                ], limit=1)
                if mrp_production:
                    mrp_production.write({'date_start': add_date, 'date_finished': add_date})
                    mrp_production.button_mark_done()
                    _logger.info("Manufacturing order marked as done for product %s", product.default_code)

    def confirm_order(self, sale_order, add_date, mark_paid=False):
        sale_order.action_confirm()
        sale_order.date_order = add_date  # Ensure the date_order is set correctly after confirmation
        sale_order.write({'date_order': add_date})  # Force update the date_order
        # Set the scheduled_date for pickings
        for picking in sale_order.picking_ids:
            if picking.state not in ('done', 'cancel'):
                picking.scheduled_date = add_date  # Set the scheduled date to add_date

        request.env.cr.commit()
        _logger.info("Confirmed sale order ID %d", sale_order.id)
        if mark_paid:
            invoice_line_ids = [(0, 0, {
                'product_id': line.product_id.id,
                'name': line.name,
                'quantity': line.product_uom_qty,
                'price_unit': line.price_unit,
                'tax_ids': [(6, 0, line.tax_id.ids)],
            }) for line in sale_order.order_line]

            # Create the invoice
            try:
                invoices = sale_order._create_invoices({'move_type': 'out_invoice',
                                                        'partner_id': sale_order.partner_id.id,
                                                        'invoice_line_ids': invoice_line_ids,
                                                        'invoice_date': add_date, })
            except Exception as e:
                _logger.error(f"An error occurred in create invoice: {e}")
                return {'status_code': 400}

            invoice = invoices
            if invoice:
                try:
                    invoice.action_post()
                    invoice.invoice_date = add_date
                    invoice.action_register_payment()
                except Exception as e:
                    _logger.error(f"An error occurred: {e}")
                    return {'status_code': 400}

                # Register the payment
                payment = self.register_payment(invoice, sale_order.partner_id)
                return {'status_code': 200, 'message': 'Order created and payment registered successfully',
                        'sale_order_id': sale_order.id, 'payment_id': payment.id}

    def register_payment(self, invoice, partner):
        # Check for specific products in invoice lines to determine the journal
        tamara_product_exists = any(line.product_id.name == "Tamara" for line in invoice.invoice_line_ids)
        tabby_product_exists = any(line.product_id.name == "Tabby" for line in invoice.invoice_line_ids)
        zid_product_exists = any(line.product_id.name == "Zid" for line in invoice.invoice_line_ids)
        moyasar_product_exists = any(line.product_id.name == "Moyasar" for line in invoice.invoice_line_ids)

        if tamara_product_exists:
            journal = request.env['account.journal'].sudo().search(
                [('name', '=', 'Tamara'), ('company_id', '=', invoice.company_id.id)], limit=1)
        elif tabby_product_exists:
            journal = request.env['account.journal'].sudo().search(
                [('name', '=', 'Tabby'), ('company_id', '=', invoice.company_id.id)], limit=1)
        elif zid_product_exists:
            journal = request.env['account.journal'].sudo().search(
                [('name', '=', 'Zid'), ('company_id', '=', invoice.company_id.id)], limit=1)
        elif moyasar_product_exists:
            journal = request.env['account.journal'].sudo().search(
                [('name', '=', 'Moyasar'), ('company_id', '=', invoice.company_id.id)], limit=1)
        else:
            journal = request.env['account.journal'].sudo().search(
                [('name', '=', 'Cash'), ('company_id', '=', invoice.company_id.id)], limit=1)

        try:
            payment = request.env['account.payment'].sudo().create({
                "payment_type": "inbound",
                "partner_type": "customer",
                "company_id": invoice.company_id.id,
                "partner_id": partner.id,
                "country_code": "SA",
                "currency_id": invoice.currency_id.id,
                "journal_id": journal.id,
                'amount': invoice.amount_total,
                "create_date": invoice.invoice_date,
                "date": invoice.invoice_date,
            })
        except Exception as e:
            _logger.error(f"An error occurred: {e}")
            return {'status_code': 400}

        payment.action_post(API=True)

        receivable_line = payment.line_ids.filtered('credit')
        if receivable_line:
            invoice.js_assign_outstanding_line(receivable_line.id)

        return payment

    def validate_delivery(self, sale_order, add_date):
        for picking in sale_order.picking_ids:
            if picking.state not in ('done', 'cancel'):
                picking.action_confirm()
                picking.action_assign()
                picking.scheduled_date = add_date  # Set the scheduled date to add_date
                picking.date_done = add_date  # Set the effective date to add_date
                for move in picking.move_ids_without_package:
                    move.date = add_date  # Set the date of the move to add_date
                    move.write({'quantity': move.product_uom_qty})
                picking.button_validate()

                # Explicitly set date_done after validation
                picking.write({'date_done': add_date})

                # Update the stock move lines' dates
                for move_line in picking.move_line_ids:
                    move_line.date = add_date

                # Update the stock journal entries to reflect add_date
                for move in picking.move_ids_without_package:
                    move.write({'date': add_date})

                # Find related account moves and update their dates
                account_moves = request.env['account.move'].sudo().search(
                    [('stock_move_id', 'in', picking.move_ids_without_package.ids)])
                for account_move in account_moves:
                    account_move.date = add_date
                    account_move.line_ids.write({'date': add_date})
                    account_move.write({'date': add_date})

                request.env.cr.commit()
                _logger.info("Validated delivery for sale order ID %d", sale_order.id)
                _logger.info("Validated delivery for sale order ID %d", sale_order.id)
