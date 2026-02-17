# -*- coding: utf-8 -*-
import json
import logging

from odoo import fields, http
from odoo.http import request

from .controllers import api_key_required
from .functions import _prepare_picking_data,create_return_picking,validate_delivery

_logger = logging.getLogger(__name__)


class OdooApi(http.Controller):
    @http.route('/update-sale-order-shipping', methods=["POST"], type="json", auth="none", csrf=False)
    @api_key_required
    def update_sale_order_shipping(self, **kwargs):
        _logger.info(f"Received payload for create_sale_order: {json.dumps(kwargs)}")
        sale_order_id = kwargs.get('sale_order_id')
        shipping_products = kwargs.get('shipping_products')
        new_warehouse_id = kwargs.get('warehouse_id')  # may be None
        # todo  update it to get list of warehouse (item:warehouse)
        if not sale_order_id or not shipping_products:
            return {'status_code': 400, 'message': 'sale_order_id and shipping_products are required'}

        sale_order = request.env['sale.order'].sudo().browse(sale_order_id)
        if not sale_order.exists():
            return {'status_code': 404, 'message': 'Sale order not found'}

        try:
            shipping_product_ids = [int(sp["id"]) for sp in shipping_products]
            shipping_company_ids = request.env['shipping.company'].sudo().search([
                ('product_id', 'in', shipping_product_ids)
            ]).ids

            if len(shipping_company_ids) != len(shipping_product_ids):
                return {'status_code': 400, 'message': 'shipping company and product ids do not match'}

            # Update shipping companies
            sale_order.write({'shipping_company_ids': [(6, 0, shipping_company_ids)]})

            original_confirmation_date = sale_order.date_order

            response_data = {
                'status_code': 200,
                'pickings': _prepare_picking_data(sale_order)  # Get current pickings before changes
            }

            if new_warehouse_id:
                warehouse = request.env['stock.warehouse'].sudo().browse(new_warehouse_id)
                if not warehouse.exists():
                    return {'status_code': 404, 'message': 'Warehouse not found'}

                # Check if any line has a different warehouse than the new one
                needs_update = any(
                    line.product_warehouse_id.id != warehouse.id
                    for line in sale_order.order_line
                    if line.product_warehouse_id
                )

                if needs_update:
                    # Process existing pickings
                    out_pickings = sale_order.picking_ids.filtered(
                        lambda p: p.picking_type_code == 'outgoing' and p.state not in ['draft', 'cancel'])

                    for picking in out_pickings:
                        if picking.state not in ['cancel', 'draft']:
                            return_picking = create_return_picking(picking)
                            return_picking.write({
                                'date_done': original_confirmation_date
                            })
                            self.update_journal_entry_date(return_picking, original_confirmation_date)

                    # Update warehouse and reconfirm
                    sale_order.action_cancel()
                    sale_order.write({
                        'state': 'draft',
                        'warehouse_id': warehouse.id
                    })

                    # Update line warehouses
                    for line in sale_order.order_line.filtered(lambda l: l.product_warehouse_id):
                        line.write({'product_warehouse_id': warehouse.id})

                    sale_order.action_confirm()
                    sale_order.write({'date_order': original_confirmation_date})

                    # Process new pickings
                    new_out_pickings = sale_order.picking_ids.filtered(
                        lambda p: p.picking_type_code == 'outgoing' and p.state != 'done')
                    validate_delivery(sale_order)

                    for picking in new_out_pickings:
                        self.update_journal_entry_date(picking, original_confirmation_date)
                        picking.write({
                            'date_deadline': original_confirmation_date,
                            'date_done': original_confirmation_date
                        })

                    # Update response with new picking data
                    response_data['pickings'] = _prepare_picking_data(sale_order)
                    response_data['warehouse_changed'] = True
                    response_data['new_warehouse'] = {
                        'id': warehouse.id,
                        'name': warehouse.name
                    }

            return response_data

        except Exception as e:
            _logger.error(f"Error in update_sale_order_shipping_company: {e}")
            return {'status_code': 500, 'message': str(e)}

    def update_journal_entry_date(self, picking, new_date):
        """Update accounting date for all journal entries related to a picking"""
        # Get all stock moves related to the picking
        stock_moves = picking.move_ids

        # Get all account moves linked to these stock moves
        account_moves = stock_moves.mapped('account_move_ids')

        for move in account_moves:
            try:
                # Only update if date is different
                if move.date != new_date:
                    # Unpost if necessary (can't modify posted entries)
                    if move.state == 'posted':
                        move.button_draft()
                    # Clear sequences for moves crossing month/year boundaries
                    for move in account_moves:
                        if move.name and move.name != '/':
                            current_date = fields.Date.from_string(move.date)
                            new_date_parsed = fields.Date.from_string(new_date)
                            if current_date.year != new_date_parsed.year or \
                                    current_date.month != new_date_parsed.month:
                                move.write({'name': '/'})
                    # Update date on the journal entry
                    move.write({'date': new_date})

                    # Update all move lines to maintain consistency
                    move.line_ids.write({'date': new_date})

                    # Repost if we unposted it
                    if move.state == 'draft':
                        move.action_post()
            except Exception as e:
                _logger.error(f"Failed to update journal entry {move.id}: {str(e)}")
                raise
