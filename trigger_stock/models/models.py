# -*- coding: utf-8 -*-
import json
from odoo import models, fields, api
import logging
import requests

_logger = logging.getLogger(__name__)


class StockMove(models.Model):
    _inherit = 'stock.move'

    def write(self, vals):
        result = super(StockMove, self).write(vals)

        if vals.get('state') == 'assigned' or vals.get('state') == 'cancel':
            self._trigger_webhook()

        return result


    def _trigger_webhook(self):
        updated_product_ids = []

        for move in self:
            product = move.product_id
            if product:
                # product_info = self._prepare_product_info(product)
                updated_product_ids.append(product.id)

                # Find all manufactured products (BoMs) where this product is a component
                # bom_lines = self.env['mrp.bom.line'].search([('product_id', '=', product.id)])
                # for bom_line in bom_lines:
                #     manufactured_product = bom_line.bom_id.product_tmpl_id.product_variant_id
                #     if manufactured_product:
                #         manufactured_product_info = self._prepare_product_info(manufactured_product)
                #         product_infos.append(manufactured_product_info)

        if updated_product_ids:
            self._send_webhook(updated_product_ids)

    def _prepare_product_info(self, product):
        """Helper method to prepare product information."""
        # Sum the tax amounts
        total_tax_amount = sum(product.taxes_id.mapped('amount')) / 100 if product.taxes_id else 0

        # Calculate the price with tax if there are multiple taxes
        price_with_tax = product.lst_price
        if product.taxes_id:
            taxes = product.taxes_id.compute_all(product.lst_price)
            price_with_tax = taxes['total_included']

        return {
            "id": product.id,
            "name": product.name,
            "virtual_available": product.free_qty,
            "internal_reference": product.default_code,
            "tax": total_tax_amount,
            "purchase_ok": product.purchase_ok,
            "sale_ok": product.sale_ok,
            "price_without_tax": product.lst_price,
            "price_with_tax": price_with_tax,
        }

    def _send_webhook(self, updated_product_ids):
        """Helper method to send webhook data."""
        update_products_url = self.env['ir.config_parameter'].sudo().get_param('update_products_url')
        auth = self.env['ir.config_parameter'].sudo().get_param('update_product_auth')
        headers = {
            'Content-Type': 'application/json',
            'Authorization': auth
        }

        payload = {
            "odoo_product_ids": updated_product_ids
        }  # Payload is a list of product objects

        try:
            response = requests.post(url=update_products_url, json=payload, headers=headers)
            response.raise_for_status()
            _logger.info("Webhook request sent successfully: %s", response.text)
            _logger.info("payload %s", payload)
        except requests.exceptions.RequestException as e:
            _logger.error("Failed to send webhook request: %s", str(e))
            _logger.error("url || auth: %s", update_products_url)



# class TriggerProduction(models.Model):
#     _inherit = 'mrp.production'  # Replace with the actual model name
#
#     def action_confirm(self):
#         # Call the original action_confirm method
#         result = super(TriggerProduction, self).action_confirm()
#
#         # Collect information for the manufactured product and its BOM
#         product_info = {
#             "id": self.product_id.id,
#             "name": self.product_id.name,
#             "quantity": self.product_qty  # Assuming quantity is in self.product_qty
#         }
#         products_list = [product_info]
#
#         if self.bom_id:  # Check if a BOM is linked
#             for bom_line in self.bom_id.bom_line_ids:
#                 component = {
#                     "id": bom_line.product_id.id,
#                     "name": bom_line.product_id.name,
#                     "quantity": bom_line.product_qty,  # Assuming quantity is in bom_line.product_qty
#                 }
#                 products_list.append(component)
#
#         # Send the webhook request
#         self.send_webhook_request(products_list)
#         return result
#
#         # Return the original result (if applicable)
#         # return result  # Comment out if not applicable
#
#     @staticmethod
#     def send_webhook_request(self,products_list):
#         url = "https://webhook.site/1662af40-7b6c-4307-ac90-36de099245d4"  # Replace with your actual webhook URL
#         payload = products_list  # Payload is now a list of product objects
#         headers = {
#             "Content-Type": "application/json"
#         }
#         response = requests.post(url, data=json.dumps(payload), headers=headers)
#         if response.status_code == 200:
#             print("Webhook request sent successfully.")
#         else:
#             print(f"Failed to send webhook request. Status code: {response.status_code}")
#
#
# class StockQuant(models.Model):
#     _inherit = 'stock.quant'
#
#     @api.model
#     def _compute_inventory_quantity_auto_apply(self):
#         super(StockQuant, self)._compute_inventory_quantity_auto_apply()
#         for record in self:
#             product = record.product_id
#             quantity = record.inventory_quantity_auto_apply  # Assuming this holds the new quantity
#
#             # Send webhook request with product and quantity
#             self.send_webhook_request(product.name, product.id, quantity)
#
#     @api.model
#     def _compute_inventory_quantity_set(self):
#         super(StockQuant, self)._compute_inventory_quantity_set()
#         for record in self:
#             product = record.product_id
#             quantity = record.inventory_quantity_auto_apply  # Assuming this holds the new quantity
#
#             # Send webhook request with product and quantity
#             self.send_webhook_request(product.name, product.id, quantity)
#
#     @staticmethod
#     def send_webhook_request(product_name, product_id, quantity):
#         url = "https://webhook.site/1662af40-7b6c-4307-ac90-36de099245d4"  # Replace with your actual webhook URL
#         payload = {
#             "product_name": product_name,
#             "product_id": product_id,
#             "quantity": quantity,
#         }
#         headers = {
#             "Content-Type": "application/json"
#         }
#         response = requests.post(url, data=json.dumps(payload), headers=headers)
#         if response.status_code == 200:
#             print("Webhook request sent successfully.")
#         else:
#             print(f"Failed to send webhook request. Status code: {response.status_code}")


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    # @api.model
    # def create(self, values):
    #     # Call the original create method
    #     product = super(ProductTemplate, self).create(values)
    #     # Trigger the API request when a product is created
    #     self.send_webhook_request(self, product,'created')
    #
    #     return product

    def write(self, values):
        # Call the original write method
        result = super(ProductTemplate, self).write(values)

        # Prepare the final payload after write operation
        payload_data = {
            "odoo_product_ids": [self.product_variant_id.id],  # Ensure correct product.product ID is used
        }

        # Send the webhook with all updated data
        self.send_webhook_request(payload_data)

        return result

    @staticmethod
    def _convert_to_json_serializable(value):
        """
        Convert Odoo model instances and other non-serializable values
        into JSON-serializable formats.
        """
        if isinstance(value, models.BaseModel):
            if len(value) > 1:
                # Handle Many2many or One2many fields
                return [rec.id for rec in value]  # Return a list of IDs
            else:
                # Handle Many2one fields
                return value.id if value else None
        elif isinstance(value, bytes):
            # Handle binary fields
            return value.decode('utf-8')
        elif isinstance(value, list) and all(isinstance(item, tuple) for item in value):
            # Handle Many2many commands (e.g., [(4, 1), (3, 2)])
            # Extract the IDs from the commands
            return [item[1] for item in value if item[0] == 4]  # Only include "add" commands (4)
        else:
            # Handle other types (e.g., strings, integers, floats)
            return value

    def send_webhook_request(self,payload):
        url = self.env['ir.config_parameter'].sudo().get_param('update_products_url')
        auth = self.env['ir.config_parameter'].sudo().get_param('update_product_auth')
        headers = {
            "Content-Type": "application/json",
            "Authorization": auth}
        response = requests.post(url, data=json.dumps(payload), headers=headers)
        if response.status_code == 200:
            print("Webhook request sent successfully:{}".format(payload))
        else:
            _logger.error("Failed to send webhook request: %s", str(response.text))
            _logger.error("url : %s", url)
            print(f"Failed to send webhook request. Status code: {response.status_code}")


# class trigger_stock(models.Model):
#     _inherit = 'stock.picking'
#
#     def button_validate(self):
#         # Call the original action_done method
#         result = super(trigger_stock, self).button_validate()
#
#         # Trigger the API request when a product is delivered
#         # Collect information for all delivered products
#         delivered_receipt_products = []
#         for picking in self:
#             for move in picking.move_ids:
#                 product_data = {
#                     "product_id": move.product_id.id,
#                     "product_name": move.product_id.name,
#                 }  # Add any other relevant fields
#                 delivered_receipt_products.append(product_data)
#
#         # Send a single webhook request with all delivered products
#         self.send_webhook_request(delivered_receipt_products)
#
#         return result

# def send_webhook_request(delivered_receipt_products):
#     url = "https://webhook.site/1662af40-7b6c-4307-ac90-36de099245d4"
#     payload = {
#         "delivered_receipt_products": delivered_receipt_products
#     }
#     headers = {
#         "Content-Type": "application/json"
#     }
#     response = requests.post(url, data=json.dumps(payload), headers=headers)
#     if response.status_code == 200:
#         print("Webhook request sent successfully.")
#     else:
#         print(f"Failed to send webhook request. Status code: {response.status_code}")


# class AccountMove(models.Model):
#     _inherit = 'account.move'
#
#     def button_validate(self):
#         # Call the original action_post method
#         result = super(AccountMove, self).button_validate()
#
#         # Collect information for all validated invoice lines
#         validated_lines = []
#         for move in self:
#             for line in move.invoice_line_ids:
#                 line_data = {
#                     "product_id": line.product_id.id,
#                     "product_name": line.product_id.name,
#                     # Add any other relevant fields from the invoice line
#                 }
#                 validated_lines.append(line_data)
#
#         # Send a single webhook request with all validated lines
#         self.send_webhook_request(validated_lines)
#
#         return result
#
#     @staticmethod
#     def send_webhook_request(validated_lines):
#         url = "https://webhook.site/591cce41-06d8-4bc7-b21c-1839f0b775b5"
#         payload = {
#             "validated_lines": validated_lines
#         }
#         headers = {
#             "Content-Type": "application/json"
#         }
#         response = requests.post(url, data=json.dumps(payload), headers=headers)
#         if response.status_code == 200:
#             print("Webhook request sent successfully.")
#         else:
#             print(f"Failed to send webhook request. Status code: {response.status_code}")


class CustomAccountMove(models.Model):
    _inherit = 'account.move'

    def send_webhook_request(self, refund_info):

        url = self.env['ir.config_parameter'].sudo().get_param('process_order_refund_url')
        auth = self.env['ir.config_parameter'].sudo().get_param('update_product_auth')
        payload = {
            'refund_info': refund_info,
        }
        _logger.info("Payload: %s", payload)

        response = requests.post(url, data=json.dumps(payload), headers={'Content-Type': 'application/json',
                                                                         'Authorization': auth})

        if response.status_code == 200:
            print("Webhook request sent successfully.")
            _logger.info("Webhook request sent successfully. %s", response.status_code)

        else:
            print(f"Failed to send webhook request. Status code: {response.status_code}")
            _logger.info(f"Failed to send webhook request. Status code{response.status_code}")

    def action_post(self):
        res = super(CustomAccountMove, self).action_post()

        for move in self:
            if move.move_type == 'out_refund':
                invoice_origin = move.invoice_origin

                if invoice_origin:
                    sale_order = self.env['sale.order'].search([('name', '=', invoice_origin)], limit=1)
                    if sale_order:
                        refund_info = {
                            'sale_order_id': sale_order.id,
                            'invoice_id': move.id,
                            'customer': move.partner_id.name,
                            'amount_total': move.amount_total,
                        }

                        # Send the webhook request
                        self.send_webhook_request(refund_info)

        return res

    def js_assign_outstanding_line(self, line_id):
        res = super(CustomAccountMove, self).js_assign_outstanding_line(line_id)
        payment_line = self.env['account.move.line'].browse(line_id)
        origin_order_ref = payment_line.move_id.invoice_origin
        origin_order = self.env['sale.order'].search([
            ('name', '=', origin_order_ref)
        ])
        payment = payment_line.move_id

        if payment.move_type == 'out_refund':
            invoices = payment_line.matched_debit_ids.debit_move_id.move_id.filtered(
                lambda move: move.move_type == 'out_invoice'
            ) | payment_line.matched_credit_ids.credit_move_id.move_id.filtered(
                lambda move: move.move_type == 'out_invoice'
            )
            reference_invoices = invoices.payment_reference
            invoices = self.env['account.move'].search([('payment_reference', '=', reference_invoices)])
            for invoice in invoices:
                sale_orders = self.env['sale.order'].search([
                    ('invoice_ids', 'in', invoice.ids),
                    ('state', '=', 'sale')
                ])
                for sale_order in sale_orders:
                    if sale_order.invoice_status == 'invoiced' and not sale_order.is_replacement:
                        order_info = sale_order.prepare_order_info()
                        order_info['parent_order_id']=origin_order.id
                        sale_order.send_webhook_request(order_info)
        return res


class CustomSaleOrder(models.Model):
    _inherit = 'sale.order'

    def send_webhook_request(self, order_info):
        url = self.env['ir.config_parameter'].sudo().get_param('create_order_url')
        auth = self.env['ir.config_parameter'].sudo().get_param('update_product_auth')
        payload = {'params': order_info}
        headers = {
            'Content-Type': 'application/json',
            'Authorization': auth
        }

        response = requests.post(url, data=json.dumps(payload), headers=headers)
        if response.status_code == 200:
            print("Webhook request sent successfully.")
        else:
            print(f"Failed to send webhook request. Status code: {response.status_code}")

    def prepare_order_info(self):
        product_ids = []
        total_exclude_vat = 0.0
        total_include_vat = 0.0
        total_vat = 0.0

        for line in self.order_line:
            price_exclude_vat = line.price_unit * (1 - (line.discount or 0.0) / 100.0)
            vat_value = sum(tax.amount for tax in line.tax_id) / 100.0 if line.tax_id else 0.0
            vat_calc = price_exclude_vat * vat_value
            price_include_vat = price_exclude_vat + vat_calc
            coupon_data=None
            wallet=None
            if line.coupon_id.id:
                if line.coupon_id.program_type=='ewallet':
                    # If eWallet, store it in "wallets" instead of "coupon"
                    wallet={
                        'coupon_code': line.coupon_id.code,
                        'balance': line.coupon_id.points,
                        'expiration_date': line.coupon_id.expiration_date.isoformat() if line.coupon_id.expiration_date else None
                    }
                else:
                    reward = self.env['loyalty.reward'].search([('program_id', '=', line.coupon_id.program_id.id)],
                                                                  limit=1)
                    reward_rule = self.env['loyalty.rule'].search([('program_id', '=', line.coupon_id.program_id.id)],
                                                                     limit=1)
                    apply_added_products = [
                        {'id': product.id, 'name': product.name}
                        for product in reward_rule.product_ids if reward_rule and reward_rule.product_ids
                    ]
                    required_one_of_products = [
                        {'id': product.id, 'name': product.name}
                        for product in reward_rule.required_one_of if reward_rule and reward_rule.required_one_of
                    ]
                    products_to_replace = [
                        {'id': product.id, 'name': product.name}
                        for product in reward_rule.products_to_replace if
                        reward_rule and reward_rule.products_to_replace
                    ]
                    discount_value = reward.discount if reward else 0  # Fallback to reward discount

                    discount_type = "FIXED_VALUE" if reward and reward.discount_mode == (
                        'per_order') else "PERCENTAGE" if reward else ""

                    coupon_data={
                        'id': line.coupon_id.id,
                        'code': line.coupon_id.code,
                        'expiration_date': line.coupon_id.expiration_date.isoformat() if line.coupon_id.expiration_date else None,
                        'discount_value': discount_value,
                        'discount_type': discount_type,
                        'program_name': reward.description if reward else "",
                        'apply_added_products': apply_added_products,
                        'products_to_replace': products_to_replace,
                        'required_one_of_products': required_one_of_products,
                        'uses_wallet': line.coupon_id.program_id.uses_wallet,
                        'apply_on_first_order_only': line.coupon_id.program_id.apply_on_first_order_only,
                        'discount_product_id': reward.discount_line_product_id.id if reward else False,
                    }
            product_ids.append({
                'id': line.product_id.id,
                'quantity': line.product_uom_qty,
                'reference': line.product_id.default_code,
                'price_exclude_vat': price_exclude_vat,
                'vat_value': vat_value,
                'vat_calc': vat_calc,
                'price_include_vat': price_include_vat,
                'coupon': coupon_data,
                'wallet':wallet
            })


            total_exclude_vat += price_exclude_vat * line.product_uom_qty
            total_include_vat += price_include_vat * line.product_uom_qty
            total_vat += vat_calc * line.product_uom_qty

        partner_info = {
            'partner_name': self.partner_id.name,
            'mobile': self.partner_id.mobile if self.partner_id.mobile else '',
            'email': self.partner_id.email if self.partner_id.email else '',
            'city': self.partner_id.city if self.partner_id.city else '',
        }

        payment_status = 'not_paid' if self.invoice_status == 'to invoice' else 'paid'

        order_info = {
            'product_ids': product_ids,
            'partner_info': partner_info,
            'total_exclude_vat': total_exclude_vat,
            'total_include_vat': total_include_vat,
            'total_vat': total_vat,
            'payment_status': payment_status,
            'sale_order_id': self.id}
        print(order_info)

        return order_info


class CustomAccountPayment(models.Model):
    _inherit = 'account.payment'

    def action_post(self, API=False):
        res = super(CustomAccountPayment, self).action_post()
        for rec in self:
            if rec.payment_type == 'inbound' and rec.partner_type == 'customer':
                # Fetch related invoices from the payment's reference
                reference_invoices = rec.move_id.ref
                if reference_invoices:
                    invoices = self.env['account.move'].search([('name', '=', reference_invoices)])
                    for invoice in invoices:
                        sale_orders = self.env['sale.order'].search([
                            ('invoice_ids', 'in', invoice.ids),
                            ('state', '=', 'sale')
                        ])
                        for sale_order in sale_orders:
                            if sale_order.invoice_status == 'invoiced' and not API and not sale_order.is_replacement:
                                order_info = sale_order.prepare_order_info()
                                sale_order.send_webhook_request(order_info)
        return res
class StockQuant(models.Model):
    _inherit = 'stock.quant'

    @api.model
    def create(self, vals_list):
        records = super().create(vals_list)
        self.env['discount.group'].update_discount_group_status()
        return records

    def write(self, vals):
        res = super().write(vals)
        self.env['discount.group'].update_discount_group_status()
        return res

class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def write(self, vals):
        res = super(StockPicking, self).write(vals)

        if 'delivery_date_smsa' in vals:
            # Prepare a list to collect all payloads
            payload_list = []

            # Loop through each record in self (assuming it's a recordset)
            for picking in self:
                # Collect the necessary data for each picking
                payload = {
                    "order_id": picking.order_seq_id,
                    "delivery_date_smsa": vals.get('delivery_date_smsa')
                }
                payload_list.append(payload)

            # Send all data in one webhook request if there are records
            if payload_list:
                url = self.env['ir.config_parameter'].sudo().get_param('delivery_picked_up')
                auth = self.env['ir.config_parameter'].sudo().get_param('update_product_auth')
                headers = {
                    'Content-Type': 'application/json',
                    'Authorization': auth
                }

                # Send the webhook request with the full list of payloads
                try:
                    response = requests.post(url, json=payload_list, headers=headers)
                    if response.status_code != 200:
                        _logger.error("Webhook call failed: %s", response.text)
                    else:
                        # Log the delivery_date_smsa and order_id for each payload
                        for p in payload_list:
                            _logger.info("Webhook call successful for order_id: %s, delivery_date_smsa: %s",
                                         p['order_id'], p['delivery_date_smsa'])
                except Exception as e:
                    _logger.error("Failed to send webhook: %s", str(e))

        return res
