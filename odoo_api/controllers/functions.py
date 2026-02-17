import logging
from datetime import datetime, timedelta

from odoo.http import request
from odoo import _, fields
from odoo.exceptions import UserError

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


def contains_manufacturing_product(sale_order):
    # Dynamically get all products with manufacturing routes and collect their internal references (default_code)
    manufacturing_products = request.env['product.product'].sudo().search([
        ('route_ids.name', 'ilike', 'Manufacture')
    ])
    manufacturing_references = set(manufacturing_products.mapped('default_code'))
    for line in sale_order.order_line:
        if line.product_id.default_code in manufacturing_references:
            return True
    return False


def process_manufacturing_order(sale_order):
    # Dynamically get all products with manufacturing routes and collect their internal references (default_code)
    manufacturing_products = request.env['product.product'].sudo().search([
        ('route_ids.name', 'ilike', 'Manufacture')
    ])
    manufacturing_references = set(manufacturing_products.mapped('default_code'))

    for line in sale_order.order_line:
        product = line.product_id
        if product.default_code in manufacturing_references:
            mrp_production = request.env['mrp.production'].sudo().search([
                ('product_id', '=', product.id),
                ('origin', '=', sale_order.name),
                ('state', 'not in', ['done', 'cancel'])
            ], limit=1)

            if mrp_production:
                warehouse = mrp_production.picking_type_id.warehouse_id
                if warehouse and warehouse.is_vendor_stock:
                    _logger.info("Skipped manufacturing validation for vendor warehouse '%s', product '%s'",
                                 warehouse.name, product.default_code)
                    continue

                mrp_production.button_mark_done()
                _logger.info("Manufacturing order marked as done for product %s", product.default_code)


def _create_mo_from_vendor_location(sale_order, dropship_route):
    """Create Manufacturing Orders from vendor location for dropshipping"""
    if not sale_order or not sale_order.order_line:
        return False

    mo_list = []

    for order_line in sale_order.order_line:
        if not order_line.product_id or order_line.product_id.type != 'product':
            continue

        if not order_line.product_id.detailed_type == 'product' or not order_line.product_id.route_ids.filtered(
                lambda r: r.name == 'Manufacture'):
            continue  # Skip non-manufactured products

        # Find BoM for the product
        bom = order_line.product_id.bom_ids and order_line.product_id.bom_ids[0]
        if not bom:
            raise UserError(_("No Bill of Materials found for the product %s.") % order_line.product_id.display_name)
        # Get the vendor location from the dropshipping route's rules
        vendor_location = False
        for rule in dropship_route.rule_ids:
            if rule.location_src_id.usage == 'supplier':
                vendor_location = rule.location_src_id
                break
        # Create Manufacturing Order
        mo = sale_order.env['mrp.production'].sudo().create({
            'product_id': order_line.product_id.id,
            'product_qty': order_line.product_uom_qty,
            'product_uom_id': order_line.product_uom.id,
            'bom_id': bom.id,
            'location_src_id': vendor_location.id,
            'location_dest_id': vendor_location.id,
            'origin': sale_order.name,
        })

        # Confirm and assign the MO
        mo.action_confirm()
        mo.button_mark_done()

        mo_list.append(mo)

    return mo_list


def validate_delivery(sale_order):
    for picking in sale_order.picking_ids:
        if picking.state not in ('done', 'cancel'):
            is_vendor_warehouse = picking.picking_type_id.warehouse_id.is_vendor_stock

            # Set the order_seq_id
            if sale_order.order_seq_id:
                picking.write({
                    'order_seq_id': sale_order.order_seq_id,
                })

            picking.action_confirm()
            picking.action_assign()

            for move in picking.move_ids_without_package:
                move.write({'quantity': move.product_uom_qty})

            if is_vendor_warehouse:
                _logger.info(
                    "Marked as ready (confirmed) but skipped validation for vendor warehouse '%s', sale order ID %d",
                    picking.picking_type_id.warehouse_id.name, sale_order.id)
                continue  # Skip validation step for vendor stock
            else:
                picking.button_validate()
                _logger.info("Validated delivery for sale order ID %d", sale_order.id)


def create_return_picking(picking, product_ids=None):
    """Handle returns for both regular and dropshipping pickings"""
    # Determine picking type - use same type for dropshipping, return type for others
    picking_type_id = (
        picking.picking_type_id.id
        if picking.picking_type_id.code == 'dropship'
        else picking.picking_type_id.return_picking_type_id.id
    )
    # Prepare return picking values
    return_vals = {
        'picking_type_id': picking_type_id,
        'location_id': picking.location_dest_id.id,
        'location_dest_id': picking.location_id.id,
        'partner_id': picking.partner_id.id,
        'origin': _("Return of %s", picking.name),
        'move_type': 'direct',
        'sale_id': picking.sale_id.id,
        'return_id': picking.id,
    }

    # Create return picking
    return_picking = request.env['stock.picking'].create(return_vals)

    # Create return move lines with quantities
    for move in picking.move_ids_without_package:
        if move.product_uom_qty > 0 and (product_ids is None or move.product_id.id in product_ids):
            return_move_line_vals = {
                'product_id': move.product_id.id,
                'name': move.name,
                'description_picking': move.description_picking,
                'product_uom_qty': move.product_uom_qty,
                'product_uom': move.product_uom.id,
                'picking_id': return_picking.id,
                'location_id': picking.location_dest_id.id,
                'location_dest_id': picking.location_id.id,
                'to_refund': True,
                'origin_returned_move_id': move.id,
                'origin': move.origin,
                'sale_line_id': move.sale_line_id.id
            }
            request.env['stock.move'].create(return_move_line_vals)

    # Confirm and optionally process the return picking
    return_picking.action_confirm()  # Confirm the picking
    return_picking.button_validate()  # validate as done

    return return_picking


def _prepare_picking_data(sale_order):
    """Prepare picking information with product details for a sale order.

    Args:
        sale_order (sale.order): The sale order to get picking data from

    Returns:
        list: List of dictionaries containing picking information with products
        "result": {
        "status_code": 200,
        "pickings": [
            {
                "picking_id": 5802,
                "picking_name": "WH/OUT/05463",
                "state": "done",
                "warehouse_id": 1,
                "warehouse_name": "Main Warehouse",
                "products": [
                    {
                        "product_id": 81,
                        "product_name": "Ozempic 1 mg, 1 pen, 3 ml",
                        "product_code": "Z.203248.16938181690957775",
                        "quantity": 1.0,
                        "warehouse_id": 1,
                        "warehouse_name": "Main Warehouse"
                    },
                    {
                        "product_id": 131,
                        "product_name": "vitamin e",
                        "product_code": "vite",
                        "quantity": 1.0,
                        "warehouse_id": 1,
                        "warehouse_name": "Main Warehouse"
                    }
                ]
            }
        ],
        "warehouse_changed": true,
        "new_warehouse": {
            "id": 1,
            "name": "Main Warehouse"
        }
    }
    """
    picking_data = []
    if sale_order.picking_ids:
        for picking in sale_order.picking_ids:
            # Skip return pickings (where origin contains 'Return of' or is a return type)
            if picking.origin and 'Return of' in picking.origin or picking.picking_type_id.code == 'incoming' or picking.has_return:
                continue
            products_in_picking = []
            for move in picking.move_ids_without_package:
                products_in_picking.append({
                    'product_id': move.product_id.id,
                    'product_name': move.product_id.name,
                    'product_code': move.product_id.default_code,
                    'quantity': move.product_uom_qty,
                    'warehouse_id': picking.picking_type_id.warehouse_id.id,
                    'warehouse_name': picking.picking_type_id.warehouse_id.name
                })

            picking_data.append({
                'picking_id': picking.id,
                'picking_name': picking.name,
                'state': picking.state,
                'warehouse_id': picking.picking_type_id.warehouse_id.id,
                'warehouse_name': picking.picking_type_id.warehouse_id.name,
                'products': products_in_picking
            })
    return picking_data


def process_loyalty_card(loyalty_card, customer_in_odoo, product_data):
    try:
        referrer = request.env['res.partner'].sudo().search([('id', '=', loyalty_card.partner_id.id)], limit=1)

        # Check if the customer is a new customer and hasn't ordered before
        customer_orders = request.env['sale.order'].sudo().search([('partner_id', '=', customer_in_odoo.id)], limit=1)

        # If the customer has no previous orders, handle referral
        if not customer_orders and loyalty_card.program_type == 'referral':
            # Update loyalty card for the referee
            # Manually create the entry in the relation table
            request.env['loyalty_card_res_partner_rel'].sudo().create({
                'loyalty_card_id': loyalty_card.id,
                'res_partner_id': customer_in_odoo.id,
                'added_to_wallet': False  # Set this to the default or required value
            })
            loyalty_card.sudo().write({
                'points': loyalty_card.points + 1,
                'referee_partner_ids': [(4, customer_in_odoo.id)]
            })

            # Update referrer information
            referrer.sudo().write({"referees_ids": [(4, customer_in_odoo.id)]})

            # Update the referrer's wallet based on reward configuration
            referrer_wallet_value = loyalty_card.program_id.reward_ids.discount  # Adjust this logic as needed
            loyalty_card.sudo().write({
                'wallet_referrer': loyalty_card.wallet_referrer + referrer_wallet_value
            })


        # If the customer has previous orders and is the same as the referrer, adjust their points
        elif customer_orders and customer_in_odoo.mobile == referrer.mobile and loyalty_card.program_type == 'referral':
            if loyalty_card.active_wallet_referrer <= 0:
                return {'status_code': 400, 'message': 'Insufficient wallet in loyalty card'}
            total_exclude_vat = 0
            # Loop through the customer's orders to find the discount product
            for product in product_data:
                if 'discount' in product['reference'].lower():  # check discount product has 'discount' in its reference
                    total_exclude_vat = product['price_exclude_vat']
            # Calculate points to subtract
            points_to_subtract = int(total_exclude_vat / loyalty_card.program_id.reward_ids.discount)
            loyalty_card.sudo().write({
                'points': loyalty_card.points + points_to_subtract,
                'wallet_referrer': loyalty_card.wallet_referrer + total_exclude_vat,
                'active_wallet_referrer': loyalty_card.active_wallet_referrer + total_exclude_vat,

            })
        else:
            # Handle points deduction
            if loyalty_card.points > 0:
                try:
                    request.env.cr.execute("UPDATE loyalty_card SET points = points - 1 WHERE id = %s",
                                           (loyalty_card.id,))
                    request.env.cr.commit()  # Ensure changes are committed to the database
                except Exception as e:
                    _logger.error(f"Error occurred while updating loyalty card points: {e}")
                    return {'status_code': 400, 'message': 'Failed to update loyalty card points'}

    except Exception as e:
        _logger.error(f"Error in loyalty card logic: {e}")
        return {'status_code': 400, 'message': 'Failed during referral logic'}

    return {'status_code': 200, 'message': 'Loyalty card processed successfully'}


def _apply_wallet_discount(deducted_wallet, customer, product_data, total_vat):
    wallet_lines = []
    wallet_vat_value = deducted_wallet.get('vat_value', 0.0)  # Default to 0.0 if not provided

    try:
        # Retrieve all wallet programs of type 'ewallet'
        ewallet_programs = request.env['loyalty.program'].sudo().search([('program_type', '=', 'ewallet')])
        if not ewallet_programs:
            return []

        # Retrieve the wallet coupons for the customer, sorted by expiration date in ascending order
        wallet_coupons = request.env['loyalty.card'].sudo().search([
            ('partner_id', '=', customer.id),
            ('program_id', 'in', ewallet_programs.ids),
            ('expiration_date', '>=', fields.Date.today()),
            ('is_used', '=', False)
        ], order='expiration_date')

        remaining_amount = deducted_wallet.get('wallet_amount', 0.0)
        if not wallet_coupons or remaining_amount <= 0:
            return []

        for coupon in wallet_coupons:
            if remaining_amount <= 0:
                return wallet_lines  # Stop processing immediately

            coupon_value = coupon.points
            discount_amount = min(remaining_amount, coupon_value)

            discount_product_code = 'discount_007' if coupon.program_id.next_order else 'discount_referral007'
            discount_product = request.env['product.product'].sudo().search(
                [('default_code', '=', discount_product_code)], limit=1)

            if not discount_product:
                _logger.error("Discount product not found for code: %s", discount_product_code)
                continue

            # Check if all VAT values are zero
            all_vat_zero = all(product.get('vat_calc', 0) == 0 for product in product_data)

            price_unit = -discount_amount
            tax_id = None
            tax_ids = None

            if not all_vat_zero and wallet_vat_value > 0:
                # Calculate the price before tax
                price_unit = -discount_amount / (1 + wallet_vat_value)
                if total_vat != 0 and wallet_vat_value == 0.15:
                    tax_ids = request.env['account.tax'].sudo().search(
                        [('type_tax_use', '=', 'sale'), ('amount', '=', wallet_vat_value * 100)], limit=1)
                tax_id = tax_ids.id if tax_ids else None

            wallet_lines.append((0, 0, {
                'product_id': discount_product.id,
                'product_uom_qty': 1,
                'price_unit': price_unit,
                'coupon_id': coupon.id,
                'tax_id': [(6, 0, [tax_id])] if tax_id else False,
                'discount_program_type_id': coupon.program_id.id,
            }))

            remaining_amount -= discount_amount
            if remaining_amount < 0:
                _logger.warning("Remaining amount after wallet discount: %s", remaining_amount)

            new_points_balance = coupon.points - discount_amount
            coupon.sudo().write({
                'points': new_points_balance,
                'is_used': new_points_balance <= 0
            })

        return wallet_lines

    except Exception as e:
        _logger.error("Error in _apply_wallet_discount: %s", e)
        return {'status_code': 400, 'message': 'Error in _apply_wallet_discount'}


def assign_wallet_to_customer(customer):
    # Find a coupon marked for new customers and active
    new_customer_wallet = request.env['loyalty.program'].sudo().search([
        ('next_order', '=', True),
        ('program_type', '=', 'ewallet'),
        ('active', '=', True)
    ], limit=1)

    if not new_customer_wallet:
        raise ValueError("No active wallet program available for next order")

    # Create a coupon for the new customer
    coupon = request.env['loyalty.card'].sudo().create({
        'expiration_date': fields.Date.today() + timedelta(days=30),
        'partner_id': customer.id,
        'partner_mobile': customer.mobile,
        'points': 50.00,
        'program_id': new_customer_wallet.id,
    })
    coupon.sudo().write({'points': 50.00})  # Explicitly override after creation

    return coupon.code


def _calculate_taxable_products_tax(order_lines):
    """
    Calculate the total tax value of taxable products.
    """
    total_taxable_tax = 0
    for product_dict in order_lines:
        vat_calc = product_dict.get("vat_calc", 0)

        if vat_calc > 0:  # Only consider taxable products
            total_taxable_tax += vat_calc

    return total_taxable_tax


def _adjust_discount_tax(discount_tax_value, total_taxable_tax):
    """
    Adjust the discount's tax value:
    - If the tax value of taxable products is less than the tax value of the discount,
      adjust the discount's tax value to match the sum of the taxable products' tax values.
    """
    if abs(discount_tax_value) > total_taxable_tax:
        return -total_taxable_tax  # Adjust discount tax value
    return discount_tax_value  # No adjustment needed


def _validate_discount(discount, product_dict, order_lines):
    """
    Validate the discount object:
    1. Check if the discount_group_id exists.
    2. Check if the product_id is part of the discount.group's product_ids.
    3. Check if ANY owner_product_id of the discount group exists in the order lines.
    4. Validate the discount value against the product price and discount group value.
    5. Validate the tax applied to the discount.
    """
    discount_group_id = discount.get("discount_group_id")
    discount_product_id = discount.get("product_id")
    discount_value = discount.get("discount_value")
    discount_type = discount.get("discount_type")

    # Fetch the discount group from the database
    discount_group_record = request.env['discount.group'].sudo().browse(discount_group_id)
    if not discount_group_record:
        return {'status_code': 400, 'message': 'Invalid discount group ID'}
    # NEW: Check if discount is currently active based on timeframe
    if not discount_group_record.is_active:
        return {'status_code': 400, 'message': 'Discount is not yet active'}
    # Check if the product is part of the discount group
    if discount_product_id not in discount_group_record.product_ids.ids:
        return {'status_code': 400, 'message': 'Product is not part of the specified discount group'}

    # Check if ANY owner_product_id exists in the order lines
    order_product_ids = [line['id'] for line in order_lines]
    owner_products_in_order = all(
        owner_id in order_product_ids
        for owner_id in discount_group_record.owner_product_ids.ids
    )

    if not owner_products_in_order:
        return {'status_code': 400, 'message': 'No owner products from discount group is in the order lines'}

    # Rest of validation remains the same
    if discount_type not in ['FIXED_VALUE', 'PERCENTAGE']:
        return {'status_code': 400, 'message': 'Invalid discount type'}

    if discount_value != discount_group_record.discount_value:
        return {'status_code': 400, 'message': 'Invalid discount value'}

    discount_tax_value = product_dict.get("vat_calc", 0)
    total_taxable_tax = _calculate_taxable_products_tax(order_lines)

    adjusted_discount_tax = _adjust_discount_tax(discount_tax_value, total_taxable_tax)
    if abs(adjusted_discount_tax - discount_tax_value) > 0.01:
        return {'status_code': 400, 'message': 'Discount tax value is not adjusted correctly'}

    return None  # No errors


def _validate_total_and_tax(order_lines, total_exclude_vat, total_include_vat, total_vat, deducted_wallet):
    """
    Validate the total and tax:
    1. Calculate the total of all products (including discounts).
    2. Compare the calculated totals with the payload totals.
    3. Validate the tax applied to the wallet deduction if present.
    """
    calculated_total_exclude_vat = 0
    calculated_total_include_vat = 0
    calculated_total_vat = 0

    wallet_exclude_tax = 0
    wallet_vat_calc = 0
    wallet_amount = 0

    if deducted_wallet:
        wallet_amount = deducted_wallet.get('wallet_amount', 0.0)
        wallet_vat_value = deducted_wallet.get('vat_value', 0.0)
        if wallet_vat_value:
            wallet_exclude_tax = wallet_amount / (1 + wallet_vat_value)
        else:
            wallet_exclude_tax = wallet_amount
        wallet_vat_calc = wallet_amount - wallet_exclude_tax

    # Sum up the totals from order lines
    for product_dict in order_lines:
        calculated_total_exclude_vat += product_dict.get("price_exclude_vat", 0)
        calculated_total_include_vat += product_dict.get("price_include_vat", 0)
        calculated_total_vat += product_dict.get("vat_calc", 0)

    # Validate totals with tolerances
    if abs((calculated_total_exclude_vat - wallet_exclude_tax) - total_exclude_vat) > 0.01:
        return {'status_code': 400, 'message': 'Total exclude VAT does not match the calculated total'}

    if abs((calculated_total_include_vat - wallet_amount) - total_include_vat) > 0.01:
        return {'status_code': 400, 'message': 'Total include VAT does not match the calculated total'}

    if abs((calculated_total_vat - wallet_vat_calc) - total_vat) > 0.01:
        return {'status_code': 400, 'message': 'Total VAT does not match the calculated VAT'}

    return None  # No validation errors


def generate_wallet_coupon(partner, program_name: str, expiration_days: int, points: int):
    expiration_date = (datetime.now() + timedelta(days=expiration_days)).strftime('%Y-%m-%d')

    program = request.env['loyalty.program'].sudo().search([('name', '=', program_name)], limit=1)
    if not program:
        raise ValueError(f"No {program_name} program found.")

    referral_coupon = request.env['loyalty.card'].sudo().create({
        'program_id': program.id,
        'points': points,
        'expiration_date': expiration_date,
        'partner_id': partner.id,
    })

    return referral_coupon


def get_customer_from_mobile(kwargs_mobile):
    cleaned_mobile = kwargs_mobile.lstrip('+')
    customer = request.env['res.partner'].sudo().search(
        ['|', ('mobile', '=', cleaned_mobile), ('mobile', '=', f'+{cleaned_mobile}')], limit=1)
    return customer
