# -*- coding: utf-8 -*-
import json
from datetime import datetime, timedelta
import logging

import requests

from odoo import fields
from .controllers import contains_manufacturing_product, process_manufacturing_order, \
    validate_delivery, create_return_picking
from odoo import http as cthttp
from odoo import http
from odoo.http import request

from odoo import _, api

_logger = logging.getLogger(__name__)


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


def _send_webhook(order, parent_order):
    """Send webhook for order creation."""
    url = request.env['ir.config_parameter'].sudo().get_param('create_order_url')
    auth = request.env['ir.config_parameter'].sudo().get_param('update_product_auth')
    order_info = order.prepare_order_info()
    order_info['parent_order_id'] = parent_order.id
    payload = {'params': order_info}
    headers = {
        'Content-Type': 'application/json',
        'Authorization': auth
    }

    response = requests.post(url, data=json.dumps(payload), headers=headers)
    if response.status_code == 200:
        _logger.info("Webhook request sent successfully.")
    else:
        _logger.error(f"Failed to send webhook request. Status code: {response.status_code}")


class PartialRefundService:
    @staticmethod
    def create_partial_refund_credit_note(old_invoice, sale_order, reason, target_lines):
        tax_ids = []
        price_unit = 0

        for line in target_lines:
            if line.tax_id:
                # Refund with tax included
                price_unit = line.price_unit  # Refund with the original unit price including tax
                tax_ids = [(6, 0, line.tax_id.ids)]  # Keep the same tax
            else:
                # Calculate tax-inclusive price manually for refund
                tax_rate = 0.15  # Modify according to your tax rate
                price_unit = line.price_unit * (1 + tax_rate)  # Tax-inclusive price unit
                tax_ids = [(6, 0, [])]  # Set to zero tax on refund

        # Create a credit note for the refunded product(s)
        credit_note_vals = {
            'move_type': 'out_refund',
            'invoice_origin': sale_order.name,
            "reversed_entry_id": old_invoice.id,
            'ref': 'Reversal of: {}, {}'.format(old_invoice.name, reason),
            'line_ids': [(0, 0, {
                'product_id': line.product_id.id,
                'quantity': line.product_uom_qty,
                'price_unit': price_unit,
                'tax_ids': tax_ids,
            }) for line in target_lines],
        }

        # Create and post the credit note
        credit_note = old_invoice._reverse_moves(default_values_list=[credit_note_vals])
        credit_note.action_post()

        return credit_note

    @staticmethod
    def get_sale_order_and_invoices(sale_order_id):
        # Fetch the sale order by ID
        sale_order = request.env['sale.order'].sudo().browse(sale_order_id)
        if not sale_order:
            return {'success': False, 'message': 'Sale order not found.'}

        # Get the posted invoices related to the sale order
        invoice = request.env['account.move'].sudo().search([
            ('move_type', 'in', ['out_invoice', 'out_refund']),  # Include refunds
            ('invoice_origin', '=', sale_order.name),  # Use sale order name
            ('state', '=', 'posted')
        ])
        if not invoice:
            raise Exception("No posted invoice found for this sale order.")
        # If more than one invoice is found, raise an error
        if len(invoice) > 1:
            raise Exception("Multiple posted invoices found for the sale order. Please check the data.")

        return sale_order, invoice

    @staticmethod
    def add_credit_note_lines_to_sale_order_invoices(target_lines, credit_note):
        # Link the credit note lines to sale order lines
        for order_line in target_lines:
            matching_line = credit_note.line_ids.filtered(lambda l: l.product_id == order_line.product_id)
            if matching_line:
                order_line.invoice_lines = [(4, matching_line.id)]

    @staticmethod
    def get_related_payments(invoice):
        # Receivable Lines and Reconciled Lines
        invoice_receivable_lines = invoice.line_ids.filtered(
            lambda line: line.account_id.account_type in ('asset_receivable', 'liability_payable'))
        _logger.info(f"Invoice receivable lines: {invoice_receivable_lines}")

        if not invoice_receivable_lines:
            raise Exception("No receivable/payable lines found for this invoice.")

        reconciled_lines = invoice_receivable_lines.mapped('matched_credit_ids') | invoice_receivable_lines.mapped(
            'matched_debit_ids')
        _logger.info(f"Reconciled lines: {reconciled_lines}")

        # Ensure reconciled lines are not None or empty
        if not reconciled_lines:
            _logger.error("No reconciled lines found, this may be causing the issue.")
            raise Exception("No reconciled lines found.")

        related_payments = reconciled_lines.mapped('credit_move_id.payment_id') | reconciled_lines.mapped(
            'debit_move_id.payment_id')
        _logger.info(f"Related payments: {related_payments}")

        if not related_payments:
            _logger.error("No related payments found, this may be causing the issue.")
            raise Exception("No related payments found.")

        if not related_payments[0].move_id or not related_payments[0].move_id.journal_id:
            raise Exception("No journal id found for this payment.")

        return related_payments


class OdooApi(cthttp.Controller):

    @http.route('/list_credit_note_reasons', type='json', auth="none", csrf=False)
    @api_key_required
    def list_credit_note_reasons(self):
        try:
            reasons = request.env['credit.note.reason'].search([])
            reason_list = []
            for reason in reasons:
                reason_list.append({
                    'id': reason.id,
                    'name': reason.name,
                    'action': reason.action,
                    'events': reason.events,
                })
            return {
                'status': 'success',
                'reasons': reason_list
            }
        except Exception as e:
            return {
                'status': 'error',
                'message': str(e)
            }

    @http.route('/create_credit_note', type='json', auth="none", csrf=False)
    @api_key_required
    def create_credit_note(self, **kwargs):
        _logger.info(f"Received payload for create_credit_note: {json.dumps(kwargs)}")
        sale_order_id = kwargs.get('sale_order_id')
        reason_id = kwargs.get('reason_id')
        new_warehouse_id = kwargs.get("new_warehouse_id")
        note = kwargs.get("note")
        new_product_id = kwargs.get('new_product_id')
        # Ensure at least one of reason_id or new_product_id exists
        if not reason_id and not new_product_id:
            return {'status_code': 400, 'message': 'Either reason_id or new_product_id must be provided'}
        try:
            # Validate Sale Order and Reason
            sale_order = request.env['sale.order'].browse(sale_order_id)
            _logger.info(f"Processing credit note for Sale Order ID: {sale_order}")
            if not sale_order.exists():
                return {'status_code': 400, 'message': 'Sale Order not found'}
            warehouse_id = sale_order.warehouse_id.id
            # Validate the warehouse ID
            if new_warehouse_id:
                warehouse = request.env['stock.warehouse'].sudo().browse(new_warehouse_id)
                if not warehouse.exists():
                    return {'status_code': 400, 'message': 'Invalid warehouse ID'}
                warehouse_id = warehouse.id
            reason = request.env['credit.note.reason'].browse(reason_id)
            _logger.info(f"Processing credit note for reason: {reason}")
            if not reason.exists():
                return {'status_code': 400, 'message': 'Reason not found'}
            # Log Sale Order Name
            _logger.info(f"Sale Order Name: {sale_order.name}")
            if not sale_order.name:
                return {'status_code': 400, 'message': 'Sale Order does not have a valid name'}
            invoice = request.env['account.move'].sudo().search([
                ('move_type', 'in', ['out_invoice', 'out_refund']),  # Include refunds
                ('invoice_origin', '=', sale_order.name),  # Use sale order name
                ('state', '=', 'posted')
            ])
            # If more than one invoice is found, raise an error
            if len(invoice) > 1:
                return {'status_code': 400,
                        'message': 'Multiple posted invoices found for the sale order. Please check the data.'}
            _logger.info(f"Processing credit note for invoice: {invoice}")

            related_payments = PartialRefundService.get_related_payments(invoice)

            try:
                # Reverse the invoice
                _logger.info(f"Invoice_name: {invoice.name}")
                credit_note = invoice._reverse_moves(default_values_list=[{
                    'move_type': 'out_refund',
                    'ref': 'Reversal of: {}, {},{}'.format(invoice.name, reason.name, note),
                }])
                _logger.info(f"Credit Note Created: {credit_note if credit_note else 'None'}")
                if not credit_note or not credit_note.exists():
                    return {'status_code': 400, 'message': 'Failed to create credit note'}

                # Post the credit note
                credit_note.action_post()
                _logger.info(f"Credit Note Posted: {credit_note.name}")

            except Exception as e:
                _logger.error(f"Error during credit note creation: {str(e)}")
                return {'status_code': 400, 'message': f"An error occurred: {str(e)}"}
            # Handle dosage change if new_product_id is provided
            if new_product_id:
                self.change_dosage(sale_order, new_product_id, credit_note)

            # Register Payment for Credit Note
            if reason.action in ['return_to_stock_no_damage_us', 'return_to_stock_damage_us',
                                 'return_to_stock_no_damage_shipping', 'return_to_stock_damage_shipping',
                                 'return_to_stock_damage_preparation']:
                journal = request.env['account.journal'].sudo().search(
                    [('id', '=', related_payments[0].move_id.journal_id.id)],
                    limit=1)
                payment_method = request.env['account.payment.method'].sudo().search([('name', '=', 'Manual')], limit=1)

                payment_vals = {
                    'payment_type': 'outbound',
                    'partner_type': 'customer',
                    'partner_id': sale_order.partner_id.id,
                    'amount': credit_note.amount_total,
                    'journal_id': journal.id,
                    'payment_method_id': payment_method.id,
                    'ref': 'Reversal of: {}, {}'.format(invoice.name, reason.name),
                }

                payment = request.env['account.payment'].sudo().create(payment_vals)
                payment.action_post()

                # Reconcile the payment with the credit note
                receivable_lines = (credit_note + payment.move_id).line_ids.filtered(
                    lambda line: line.account_id.account_type in ('asset_receivable', 'liability_payable')
                )
                receivable_lines.reconcile()

            if reason.action in ['replace_return_to_stock_no_damage_us', 'replace_return_to_stock_damage_us',
                                 'replace_return_to_stock_no_damage_shipping',
                                 'replace_return_to_stock_damage_shipping',
                                 'replace_return_to_stock_damage_preparation']:
                # Step 1: Duplicate the sale order
                duplicated_order = sale_order.copy()
                # Step 3: Update the duplicated order with the required changes
                # Move `order_seq_id` to `refund_seq_id` and clear `order_seq_id`
                duplicated_order.write({
                    'refund_seq_id': duplicated_order.order_seq_id,
                    'order_seq_id': False,
                    'warehouse_id': warehouse_id,  # New: Assign warehouse

                })
                # Step 3: Confirm the duplicated sale order
                duplicated_order.action_confirm()
                # Step 3: Create an invoice for the duplicated sale order
                invoice_line_vals = []
                for line in duplicated_order.order_line:
                    invoice_line_vals.append((0, 0, {
                        'product_id': line.product_id.id,
                        'quantity': line.product_uom_qty,
                        'price_unit': line.price_unit,
                        'tax_ids': [(6, 0, line.tax_id.ids)],  # Handling taxes if applicable
                        'sale_line_ids': [(4, line.id)],
                    }))
                # Step 3: Create an invoice for the duplicated sale order
                invoice_vals = {
                    'move_type': 'out_invoice',
                    'partner_id': duplicated_order.partner_id.id,
                    'invoice_origin': duplicated_order.name,
                    'invoice_line_ids': invoice_line_vals
                }
                if contains_manufacturing_product(duplicated_order):
                    process_manufacturing_order(duplicated_order)
                validate_delivery(duplicated_order)
                new_invoice = request.env['account.move'].sudo().create(invoice_vals)
                new_invoice.action_post()

                # Step 4: Reconcile the new invoice with the credit note
                receivable_lines = (credit_note + new_invoice).line_ids.filtered(
                    lambda line: line.account_id.account_type in ('asset_receivable', 'liability_payable')
                )
                receivable_lines.reconcile()
                _send_webhook(duplicated_order, sale_order)

            if reason.action in ['replace_return_to_stock_damage_shipping',
                                 'replace_return_to_stock_damage_preparation',
                                 'return_to_stock_damage_shipping', 'return_to_stock_damage_preparation']:
                # Step 4: Create an invoice for the SMSA sale order
                invoice_line_vals = []
                # First, ensure you fetch the account with code 500013
                other_revenue_account = request.env['account.account'].search([('code', '=', '500013')], limit=1)
                sale_revenue_account = request.env['account.account'].search([('code', '=', '500001')], limit=1)
                # Determine the partner and journal
                is_nawel_shipping = False
                if reason.action in (
                        'replace_return_to_stock_damage_preparation',
                        'return_to_stock_damage_preparation') or any('Nawel' in line.product_id.name for line in sale_order.order_line):
                    is_nawel_shipping =True
                    partner_name = 'Nawel'
                    journal_name = 'NAWEL damage order'
                elif any('SPL' in line.product_id.name for line in sale_order.order_line):
                    partner_name = 'SPL'
                    journal_name = 'SPL damage order'
                else:
                    partner_name = 'SMSA Express'
                    journal_name = 'SMSA damage order'

                # Fetch the partner
                partner = request.env['res.partner'].sudo().search([('name', '=', partner_name)], limit=1)
                if not partner:
                    return {'status_code': 400, 'message': f'{partner_name} contact not found'}
                # Assuming 100 USD needs to be converted to company currency
                company = request.env.company
                currency_usd = request.env['res.currency'].sudo().search([('name', '=', 'USD')], limit=1)

                # Convert 100 USD to company currency on today’s rate
                converted_price = currency_usd._convert(
                    100,  # USD amount
                    company.currency_id,  # Target currency
                    company,  # Company
                    fields.Date.today()  # Date for rate
                )
                for line in sale_order.order_line:
                    if line.product_id.is_primary:
                        invoice_line_vals.append((0, 0, {
                            'product_id': line.product_id.id,
                            'quantity': line.product_uom_qty,
                            'price_unit': converted_price if is_nawel_shipping else line.price_unit,
                            'tax_ids': [(6, 0, line.tax_id.ids)],  # Handling taxes if applicable
                            'sale_line_ids': [(4, line.id)],
                            'account_id':other_revenue_account.id if other_revenue_account else sale_revenue_account.id
                        }))

                invoice_vals = {
                    'move_type': 'out_invoice',
                    'partner_id': partner.id,  # SMSA Express ,Nawel,or SPL as the customer
                    'invoice_origin': sale_order.name,  # Link the invoice to the original sale order
                    'invoice_line_ids': invoice_line_vals,
                }
                shipping_invoice = request.env['account.move'].sudo().create(invoice_vals)
                shipping_invoice.action_post()

                # Step 6: Pay the invoice from the SMSA damage order journal
                shipping_damage_account = request.env['account.journal'].sudo().search(
                    [('name', '=', journal_name)], limit=1)
                if not shipping_damage_account:
                    return {'status_code': 400, 'message': 'shipping Damage Account not found'}

                payment_vals = {
                    'payment_type': 'inbound',
                    'partner_type': 'customer',
                    'partner_id': partner.id,
                    'amount': shipping_invoice.amount_total,
                    'journal_id': shipping_damage_account.id,
                    'payment_method_id': request.env['account.payment.method'].sudo().search(
                        [('name', '=', 'Manual')], limit=1).id,
                    'ref': 'Reversal of: {}, {}'.format(invoice.name, reason.name),
                }

                shipping_payment = request.env['account.payment'].sudo().create(payment_vals)
                shipping_payment.action_post()

                # Step 7: Reconcile the new invoice with the payment
                receivable_lines = (shipping_invoice + shipping_payment.move_id).line_ids.filtered(
                    lambda line: line.account_id.account_type in ('asset_receivable', 'liability_payable')
                )
                receivable_lines.reconcile()
            # Stock Return Processing
            try:
                return_pickings = []
                pickings = sale_order.picking_ids.filtered(
                    lambda p: p.state == 'done' and p.picking_type_id.code in ['outgoing','dropship'])

                if not pickings:
                    return {'status_code': 400, 'message': 'No completed delivery found for this sale order'}

                for picking in pickings:
                    return_picking = create_return_picking(picking)
                    if return_picking:
                        return_pickings.append(return_picking)

                        if reason.action in ['return_to_stock_damage_us', 'return_to_stock_damage_shipping',
                                             'replace_return_to_stock_damage_us',
                                             'replace_return_to_stock_damage_shipping',
                                             'return_to_stock_damage_preparation',
                                             'replace_return_to_stock_damage_preparation'
                                             ]:
                            picking.write({'is_scrapped': True})
                            self._scrap_products(return_picking)

                if not return_pickings:
                    return {'success': 400, 'message': 'Failed to create return pickings'}

                return {'success': True,
                        'picking_refs': [p.name for p in return_pickings],
                        'credit_note_ref': credit_note.name}
            except Exception as e:
                return {'success': 400, 'message': f'An error occurred: {str(e)}'}
        except Exception as e:
            _logger.error(f"An error occurred: {str(e)}")
            return {'status_code': 400, 'message': f"An error occurred: {str(e)}"}

    def _scrap_products(self, return_picking):
        # Get the scrap location by name
        scrap_location = request.env['stock.location'].search([('name', '=', 'Scrap')], limit=1)
        if not scrap_location:
            raise ValueError("Scrap location not found in the system.")

        # Create scrap moves for each move line in the return picking
        for move_line in return_picking.move_ids_without_package:
            if move_line.product_uom_qty > 0:
                scrap_vals = {
                    'product_id': move_line.product_id.id,
                    'scrap_qty': move_line.product_uom_qty,
                    'product_uom_id': move_line.product_uom.id,
                    'location_id': move_line.location_dest_id.id,
                    'scrap_location_id': scrap_location.id,
                    'origin': return_picking.name,
                }
                try:
                    # Create and validate the scrap move
                    scrap_move = request.env['stock.scrap'].create(scrap_vals)
                    _logger.info(f"Created Scrap Move: {scrap_move.name} (ID: {scrap_move.id})")
                    scrap_move.sudo().action_validate()  # Validate the scrap move
                    _logger.info(f"Scrap Move validated successfully: {scrap_move.name}")
                except Exception as e:
                    _logger.error(f"Error during scrap validation: {str(e)}")

    def change_dosage(self, sale_order, new_product_id, credit_note):
        """
        Handle dosage change by replacing the primary product in the sale order with a new product.
        """
        # Step 1: Find the primary product line in the sale order
        primary_line = sale_order.order_line.filtered(lambda line: line.product_id.product_tmpl_id.is_primary)
        if not primary_line:
            return {'status_code': 400, 'message': 'No primary product found in the sale order'}

        # Step 2: Validate the new product
        new_product = request.env['product.product'].browse(new_product_id)
        if not new_product.exists():
            return {'status_code': 400, 'message': 'New product not found'}
        # Step 4: Create a new sale order with all order lines, replacing only the primary product
        new_order = sale_order.copy(default={
            'order_line': [(0, 0, {
                'product_id': new_product.id if line.id == primary_line.id else line.product_id.id,
                'product_uom_qty': line.product_uom_qty,
                'price_unit': line.price_unit,  # Keep the same price
                'tax_id': line.tax_id,
            }) for line in sale_order.order_line]
        })
        new_order.write({
            'refund_seq_id': sale_order.order_seq_id,
            'order_seq_id': False,
        })

        # Step 5: Confirm the new sale order
        new_order.action_confirm()

        # Step 6: Create an invoice for the new sale order
        new_invoice = new_order._create_invoices()
        new_invoice.action_post()

        # Step 7: Reconcile the new invoice with the credit note
        if credit_note:
            receivable_lines = (credit_note + new_invoice).line_ids.filtered(
                lambda line: line.account_id.account_type in ('asset_receivable', 'liability_payable')
            )
            receivable_lines.reconcile()
            _send_webhook(new_order, sale_order)
        if contains_manufacturing_product(new_order):
            process_manufacturing_order(new_order)
        validate_delivery(new_order)

        return {'status_code': 200, 'message': 'Dosage successfully changed'}

    @http.route('/refund_premium', type='json', auth="none", csrf=False)
    @api_key_required
    def refund_premium(self, sale_order_id, reason):
        try:
            sale_order, invoice = PartialRefundService.get_sale_order_and_invoices(sale_order_id)

            # Filter the premium product(s) (assuming a 'is_premium' field in the product template)
            premium_lines = sale_order.order_line.filtered(lambda line: line.product_id.name == 'Premium')
            if not premium_lines:
                return {'success': False, 'message': 'No premium products found in this order.'}

            credit_note = PartialRefundService.create_partial_refund_credit_note(invoice, sale_order, reason,
                                                                                 premium_lines)
            PartialRefundService.add_credit_note_lines_to_sale_order_invoices(premium_lines, credit_note)

            related_payments = PartialRefundService.get_related_payments(invoice)

            # Register the payment for the credit note using the same account and journal as the original payment
            payment_vals = {
                'payment_type': 'outbound',  # Set as refund payment
                'partner_type': 'customer',
                'partner_id': invoice.partner_id.id,
                'amount': credit_note.amount_total,
                'payment_reference': 'Refund for: {}'.format(invoice.name),
                'journal_id': related_payments[0].move_id.journal_id.id,  # Use the same journal
            }
            payment = request.env['account.payment'].sudo().create(payment_vals)
            payment.action_post()
            # Step 7: Reconcile the new invoice with the payment
            receivable_lines = (credit_note + payment.move_id).line_ids.filtered(
                lambda line: line.account_id.account_type in ('asset_receivable', 'liability_payable')
            )
            receivable_lines.reconcile()
            return {'success': True, 'message': 'Refund processed successfully.', 'credit_note_id': credit_note.id}

        except Exception as e:
            return {'status_code': 400, 'message': f"An error occurred: {str(e)}"}

    @http.route('/partial_refund_items', type='json', auth="none", csrf=False)
    @api_key_required
    def partial_refund_items(self, sale_order_id, reason_id, product_ids):
        try:
            sale_order, invoice = PartialRefundService.get_sale_order_and_invoices(sale_order_id)
            reason = request.env['credit.note.reason'].browse(reason_id)
            _logger.info(f"Processing Partial refund for reason: {reason}")
            if not reason.exists():
                return {'status_code': 400, 'message': 'Reason not found'}

            # Filter product lines by provided IDs
            target_lines = sale_order.order_line.filtered(lambda l: l.product_id.id in product_ids)
            if not target_lines:
                return {'success': False, 'message': 'No valid product lines found for refund.'}

            credit_note = PartialRefundService.create_partial_refund_credit_note(invoice, sale_order, reason.name,
                                                                                 target_lines)

            PartialRefundService.add_credit_note_lines_to_sale_order_invoices(target_lines, credit_note)
            related_payments = PartialRefundService.get_related_payments(invoice)

            # Register Payment for Credit Note
            if reason.action in ['return_to_stock_no_damage_us', 'return_to_stock_damage_us',
                                 'return_to_stock_no_damage_shipping', 'return_to_stock_damage_shipping',
                                 'return_to_stock_damage_preparation']:
                journal = request.env['account.journal'].sudo().search(
                    [('id', '=', related_payments[0].move_id.journal_id.id)],
                    limit=1)

                payment_method = request.env['account.payment.method'].sudo().search([('name', '=', 'Manual')], limit=1)

                payment_vals = {
                    'payment_type': 'outbound',
                    'partner_type': 'customer',
                    'partner_id': sale_order.partner_id.id,
                    'amount': credit_note.amount_total,
                    'journal_id': journal.id,
                    'payment_method_id': payment_method.id,
                    'ref': 'Partial Refund of: {}, {}'.format(invoice.name, reason.name),
                }

                payment = request.env['account.payment'].sudo().create(payment_vals)
                payment.action_post()

                # Reconcile the payment with the credit note
                receivable_lines = (credit_note + payment.move_id).line_ids.filtered(
                    lambda _line: _line.account_id.account_type in ('asset_receivable', 'liability_payable')
                )
                receivable_lines.reconcile()

            if reason.action in ['replace_return_to_stock_no_damage_us', 'replace_return_to_stock_damage_us',
                                 'replace_return_to_stock_no_damage_shipping',
                                 'replace_return_to_stock_damage_shipping',
                                 'replace_return_to_stock_damage_preparation']:
                # Step 1: Duplicate the sale order
                duplicated_order = sale_order.copy()
                # Step 3: Update the duplicated order with the required changes
                # Move `order_seq_id` to `refund_seq_id` and clear `order_seq_id`
                duplicated_order.write({
                    'refund_seq_id': duplicated_order.order_seq_id,
                    'order_seq_id': False,
                    # 'warehouse_id': warehouse_id,  # New: Assign warehouse
                })
                lines_to_keep = []
                for line in duplicated_order.order_line:
                    if line.product_id.id in product_ids:
                        lines_to_keep.append(line.id)

                # remove the rest
                duplicated_order.order_line.filtered(lambda l: l.id not in lines_to_keep).unlink()

                # Step 3: Confirm the duplicated sale order
                duplicated_order.action_confirm()

                # Step 3: Create an invoice for the duplicated sale order
                invoice_line_vals = []
                for line in duplicated_order.order_line:
                    invoice_line_vals.append((0, 0, {
                        'product_id': line.product_id.id,
                        'quantity': line.product_uom_qty,
                        'price_unit': line.price_unit,
                        'tax_ids': [(6, 0, line.tax_id.ids)],  # Handling taxes if applicable
                        'sale_line_ids': [(4, line.id)],
                    }))
                # Step 3: Create an invoice for the duplicated sale order
                invoice_vals = {
                    'move_type': 'out_invoice',
                    'partner_id': duplicated_order.partner_id.id,
                    'invoice_origin': duplicated_order.name,
                    'invoice_line_ids': invoice_line_vals
                }
                if contains_manufacturing_product(duplicated_order):
                    process_manufacturing_order(duplicated_order)
                validate_delivery(duplicated_order)
                new_invoice = request.env['account.move'].sudo().create(invoice_vals)
                new_invoice.action_post()

                # Step 4: Reconcile the new invoice with the credit note
                receivable_lines = (credit_note + new_invoice).line_ids.filtered(
                    lambda line: line.account_id.account_type in ('asset_receivable', 'liability_payable')
                )
                receivable_lines.reconcile()
                _send_webhook(duplicated_order, sale_order)

            if reason.action in ['replace_return_to_stock_damage_shipping',
                                 'replace_return_to_stock_damage_preparation',
                                 'return_to_stock_damage_shipping', 'return_to_stock_damage_preparation']:
                # Step 4: Create an invoice for the SMSA sale order
                invoice_line_vals = []
                for line in sale_order.order_line:
                    if line.product_id.is_primary and line.product_id.id in product_ids:
                        invoice_line_vals.append((0, 0, {
                            'product_id': line.product_id.id,
                            'quantity': line.product_uom_qty,
                            'price_unit': line.price_unit,
                            'tax_ids': [(6, 0, line.tax_id.ids)],  # Handling taxes if applicable
                            'sale_line_ids': [(4, line.id)],
                        }))

                # Determine the partner and journal based on the delivery product
                if reason.action in (
                        'replace_return_to_stock_damage_preparation', 'return_to_stock_damage_preparation') or any(
                    'Nawel' in line.product_id.name for line in sale_order.order_line):
                    partner_name = 'Nawel'
                    journal_name = 'NAWEL damage order'
                elif any('SPL' in line.product_id.name for line in sale_order.order_line):
                    partner_name = 'SPL'
                    journal_name = 'SPL damage order'
                else:
                    partner_name = 'SMSA Express'
                    journal_name = 'SMSA damage order'

                # Fetch the partner based on the determined name
                partner = request.env['res.partner'].sudo().search([('name', '=', partner_name)], limit=1)
                if not partner:
                    return {'status_code': 400, 'message': f'{partner_name} contact not found'}

                invoice_vals = {
                    'move_type': 'out_invoice',
                    'partner_id': partner.id,  # SMSA Express ,Nawel,or SPL as the customer
                    'invoice_origin': sale_order.name,  # Link the invoice to the original sale order
                    'invoice_line_ids': invoice_line_vals,
                }
                shipping_invoice = request.env['account.move'].sudo().create(invoice_vals)
                shipping_invoice.action_post()

                # Step 6: Pay the invoice from the SMSA damage order journal
                shipping_damage_account = request.env['account.journal'].sudo().search(
                    [('name', '=', journal_name)], limit=1)
                if not shipping_damage_account:
                    return {'status_code': 400, 'message': 'shipping Damage Account not found'}

                payment_vals = {
                    'payment_type': 'inbound',
                    'partner_type': 'customer',
                    'partner_id': partner.id,
                    'amount': shipping_invoice.amount_total,
                    'journal_id': shipping_damage_account.id,
                    'payment_method_id': request.env['account.payment.method'].sudo().search(
                        [('name', '=', 'Manual')], limit=1).id,
                    'ref': 'Reversal of: {}, {}'.format(invoice.name, reason.name),
                }

                shipping_payment = request.env['account.payment'].sudo().create(payment_vals)
                shipping_payment.action_post()

                # Step 7: Reconcile the new invoice with the payment
                receivable_lines = (shipping_invoice + shipping_payment.move_id).line_ids.filtered(
                    lambda line: line.account_id.account_type in ('asset_receivable', 'liability_payable')
                )
                receivable_lines.reconcile()
            # Stock Return Processing
            picking = sale_order.picking_ids.filtered(
                lambda p: p.state == 'done' and p.picking_type_id.code == 'outgoing')
            if not picking:
                return {'status_code': 400, 'message': 'No completed delivery found for this sale order'}

            try:
                products_to_refund = request.env['product.product'].sudo().search([
                    ('id', 'in', product_ids),
                    ('type', '=', 'product')
                ])
                if not products_to_refund:  # No need to create pickings
                    return {'success': True, 'picking_ref': "No picking created", 'credit_note_ref': credit_note.name}

                return_picking = create_return_picking(picking, product_ids)
                if reason.action in ['return_to_stock_damage_us', 'return_to_stock_damage_shipping',
                                     'replace_return_to_stock_damage_us', 'replace_return_to_stock_damage_shipping']:
                    picking.write({'is_scrapped': True})
                    self._scrap_products(return_picking)

                return {'success': True, 'picking_ref': return_picking.name, 'credit_note_ref': credit_note.name}
            except Exception as e:
                return {'success': 400, 'message': f'An error occurred: {str(e)}'}

        except Exception as e:
            return {'status_code': 400, 'message': f"An error occurred: {str(e)}"}
