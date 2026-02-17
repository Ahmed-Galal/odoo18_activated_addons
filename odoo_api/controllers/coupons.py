# -*- coding: utf-8 -*-
import json
import os
from datetime import datetime, timedelta
import logging

from .controllers import api_key_required
from .functions import generate_wallet_coupon, get_customer_from_mobile
from odoo import http as cthttp
from odoo import http
from odoo.http import request

from odoo import fields

_logger = logging.getLogger(__name__)


class OdooApi(cthttp.Controller):
    # not used
    @http.route('/active_coupons', methods=["POST"], type="json", auth="none", csrf=False)
    @api_key_required
    def get_active_coupons(self, **kwargs):
        customer = get_customer_from_mobile(kwargs.get('customer_mobile'))
        if not customer.exists():
            return {'error': 'Customer not found'}
        # Calculate the date 1 day from now
        one_day_from_now = (datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d')
        # Initialize search domain for coupon
        coupon_domain = [
            ('partner_id', '=', customer.id),
            ('expiration_date', '>=', one_day_from_now),
            ('points', '>=', '1'),
        ]
        coupons = request.env['loyalty.card'].search(coupon_domain)
        coupon_data = []

        for coupon in coupons:
            discount_value = 0
            if coupon.program_id.program_type == 'referral' and coupon.active_wallet_referrer <= 0:
                continue

            reward = request.env['loyalty.reward'].search([('program_id', '=', coupon.program_id.id)], limit=1)
            reward_rule = request.env['loyalty.rule'].search([('program_id', '=', coupon.program_id.id)], limit=1)

            # Prepare a list of products with their IDs and names
            products = []
            if reward_rule and reward_rule.product_ids:
                for product_rel in reward_rule.product_ids.ids:
                    product = request.env['product.product'].browse(product_rel)
                    products.append({
                        'id': product.id,
                        'name': product.name,
                    })
            if coupon.program_id.program_type == 'referral' and coupon.active_wallet_referrer > 0:
                discount_value = coupon.active_wallet_referrer
            elif reward:
                discount_value = reward.discount
            if reward:
                if reward.discount_mode == 'per_order':
                    discount_type = "FIXED_VALUE"
                elif reward.discount_mode == 'percent':
                    discount_type = "PERCENTAGE"
                else:
                    discount_type = ""
            else:
                discount_type = ""
            coupon_data.append({
                'id': coupon.id,
                'code': coupon.code,
                'expiration_date': coupon.expiration_date,
                'discount_value': discount_value,
                'discount_type': discount_type,
                'program_name': reward.description,
                'products': products,
                'uses_wallet': coupon.program_id.uses_wallet,
            })

        return {'customer_id': customer.id, 'active_coupons': coupon_data}

    @http.route('/check_and_get_active_coupons', methods=["POST"], type="json", auth="none", csrf=False)
    @api_key_required
    def check_and_get_active_coupons(self, **kwargs):
        customer_mobile = kwargs.get('customer_mobile')
        coupon_code = kwargs.get('coupon_code')

        # Search for the customer
        customer = get_customer_from_mobile(customer_mobile)
        get_expired_coupons = kwargs.get('get_expired_coupons')
        one_day_from_now = (datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d')

        # Initialize search domain for coupon
        if get_expired_coupons:
            base_coupon_domain = []
        else:
            base_coupon_domain = [('expiration_date', '>=', one_day_from_now)]

        if coupon_code:
            base_coupon_domain.append(('code', '=', coupon_code))
        # Get all first-order programs
        first_order_programs = request.env['loyalty.program'].sudo().search([('apply_on_first_order_only', '=', True)])
        # Get the referral program
        referral_program = request.env['loyalty.program'].sudo().search([('program_type', '=', 'referral')], limit=1)
        ewallet_program = request.env['loyalty.program'].sudo().search([('program_type', '=', 'ewallet')])

        # Prepare final list for all active coupons
        active_coupon_data = []
        wallet_balance = 0  # Initialize wallet balance
        is_new_customer = False
        if customer:
            # Check if the customer has any orders
            customer_orders = request.env['sale.order'].sudo().search([('partner_id', '=', customer.id)], limit=1)

            # Add referral-specific coupons if customer has no prior orders
            if not customer_orders:
                is_new_customer = True
                # referee
                referral_coupon_domain = base_coupon_domain + [
                    ('program_id', '=', referral_program.id),
                    ('code', '=', coupon_code),
                ]
                referral_coupons = request.env['loyalty.card'].sudo().search(referral_coupon_domain)
                active_coupon_data.extend(self._get_coupon_data(referral_coupons, customer))
                first_order_coupons = request.env['loyalty.card'].sudo().search(base_coupon_domain + [
                    ('program_id', 'in', first_order_programs.ids),
                    ('partner_id', '=', False),  # First-order coupons are not tied to a specific partner
                ])
                active_coupon_data.extend(self._get_coupon_data(first_order_coupons, customer))

            # Add general coupons for customers with previous orders
            general_coupon_domain = base_coupon_domain + [
                ('partner_id', '=', customer.id),
                ('points', '>=', '1'),
                ('program_id', 'not in', [referral_program.id] + ewallet_program.ids)
            ]
            general_coupons = request.env['loyalty.card'].sudo().search(general_coupon_domain)
            active_coupon_data.extend(self._get_coupon_data(general_coupons, customer))
            # Calculate e-wallet balance if any e-wallet coupons exist for the customer
            domain = [
                ('partner_id', '=', customer.id),
                ('program_id', 'in', ewallet_program.ids)
            ]
            if not get_expired_coupons:
                domain.append(('expiration_date', '>=', fields.Date.today()))
                domain.append(('is_used', '=', False))

            ewallet_coupons = request.env['loyalty.card'].sudo().search(domain)
            wallet_balance = sum(coupon.points for coupon in ewallet_coupons)

        else:
            is_new_customer = True
            # If no customer found, only retrieve referral coupons
            if coupon_code:
                referral_coupon_domain = base_coupon_domain + [('program_id', '=', referral_program.id)]
                referral_coupons = request.env['loyalty.card'].sudo().search(referral_coupon_domain)
                active_coupon_data.extend(self._get_coupon_data(referral_coupons, None))
                first_order_coupons = request.env['loyalty.card'].sudo().search(base_coupon_domain + [
                    ('program_id', 'in', first_order_programs.ids),
                    ('partner_id', '=', False),  # First-order coupons are not tied to a specific partner
                ])
                active_coupon_data.extend(self._get_coupon_data(first_order_coupons, customer))
            else:
                first_order_coupons = request.env['loyalty.card'].sudo().search(base_coupon_domain + [
                    ('program_id', 'in', first_order_programs.ids),
                    ('partner_id', '=', False),  # First-order coupons are not tied to a specific partner
                ])
                active_coupon_data.extend(self._get_coupon_data(first_order_coupons, customer))

        response_data = {
            'customer_id': customer.id if customer else None,
            'is_new_customer': is_new_customer,
            'active_coupons': active_coupon_data
        }

        # Include wallet balance if e-wallet coupons are present
        if wallet_balance > 0:
            response_data['wallet'] = wallet_balance

        return response_data

    def _get_coupon_data(self, coupons, customer):
        """Helper function to format coupon data."""
        coupon_data = []
        for coupon in coupons:
            reward = request.env['loyalty.reward'].search([('program_id', '=', coupon.program_id.id)], limit=1)
            reward_rule = request.env['loyalty.rule'].search([('program_id', '=', coupon.program_id.id)], limit=1)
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
                for product in reward_rule.products_to_replace if reward_rule and reward_rule.products_to_replace
            ]
            discount_value = reward.discount if reward else 0  # Fallback to reward discount

            discount_type = "FIXED_VALUE" if reward and reward.discount_mode == (
                'per_order') else "PERCENTAGE" if reward else ""

            coupon_data.append({
                'id': coupon.id,
                'code': coupon.code,
                'expiration_date': coupon.expiration_date,
                'discount_value': discount_value,
                'discount_type': discount_type,
                'program_name': reward.description if reward else "",
                'program_id': coupon.program_id.id,
                'can_use_in_dropship': coupon.program_id.can_use_in_dropship,
                'apply_added_products': apply_added_products,
                'products_to_replace': products_to_replace,
                'required_one_of_products': required_one_of_products,
                'uses_wallet': coupon.program_id.uses_wallet,
                'apply_on_first_order_only': coupon.program_id.apply_on_first_order_only,
                'discount_product_id': reward.discount_line_product_id.id if reward else False,
            })
        return coupon_data

    @http.route('/get_referral_coupon_code', type='json', auth='none', methods=['POST'], csrf=False)
    @api_key_required  # Custom decorator for authentication, if applicable
    def get_referral_coupon(self, **kwargs):
        partner = get_customer_from_mobile(kwargs.get('customer_mobile'))
        if not partner:
            return {'success': False, 'message': 'Customer not found.'}
        # Calculate 1 dayfrom now
        one_day_from_now = (datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d')
        referral_program = request.env['loyalty.program'].sudo().search([('program_type', '=', 'referral')], limit=1)
        # Search for an active referral coupon for the customer
        referral_coupon = request.env['loyalty.card'].sudo().search([
            ('partner_id', '=', partner.id),
            ('program_id', '=', referral_program.id),  # Assuming 'referral' identifies referral program type
            ('expiration_date', '>=', one_day_from_now)  # Ensure coupon is not expired
        ], limit=1)

        if not referral_coupon:
            return {'success': False, 'message': 'No active referral coupon found for this customer.'}

        # Return the coupon code
        return {
            'success': True,
            'coupon_code': referral_coupon.code
        }

    @http.route('/get_customer_wallets', type='json', auth='none', methods=['POST'], csrf=False)
    @api_key_required  # Custom decorator for authentication
    def get_wallets_with_expiry(self, **kwargs):
        partner = get_customer_from_mobile(kwargs.get('customer_mobile'))
        if not partner:
            return {'success': False, 'message': 'Customer not found.'}
        ewallet_program = request.env['loyalty.program'].sudo().search([('program_type', '=', 'ewallet')])

        # Retrieve active wallet entries (coupons) with an expiration date for the customer
        wallet_entries = request.env['loyalty.card'].sudo().search([
            ('partner_id', '=', partner.id),
            ('program_id', 'in', ewallet_program.ids),  # Adjust if your program type differs
            ('expiration_date', '>=', fields.Date.today()),  # Only unexpired wallets
            ('is_used', '=', False)
        ])

        # Prepare response data
        wallets = []
        for wallet in wallet_entries:
            wallets.append({
                'coupon_code': wallet.code,
                'program_id': wallet.program_id.id,
                'can_use_in_dropship': wallet.program_id.can_use_in_dropship,
                'balance': wallet.points,
                'expiration_date': wallet.expiration_date,
            })

        # Check if there are any wallet entries to return
        if not wallets:
            return {'success': False, 'message': 'No active wallet entries found for this customer.'}

        return {
            'success': True,
            'wallets': wallets
        }

    @http.route('/get_wallets_with_refer_code', type='json', auth='none', methods=['POST'], csrf=False)
    @api_key_required
    def get_wallets_with_refer_code(self, **kwargs):
        partner_name = kwargs.get('partner_name')
        get_expired_coupons = kwargs.get('get_expired_coupons')

        partner = get_customer_from_mobile(kwargs.get('customer_mobile'))
        if partner:
            if partner["name"] != partner_name:
                partner.write({'name': partner_name})
        else:
            try:
                partner = request.env['res.partner'].sudo().create(
                    {'name': partner_name, 'mobile': "+" + kwargs.get('customer_mobile').lstrip('+'),
                     'country_id': 192})
            except Exception as e:
                _logger.error(f"An error occurred: {e}")
                return {'status_code': 400}

        # Calculate 1 dayfrom now
        one_day_from_now = (datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d')
        referral_program = request.env['loyalty.program'].sudo().search([('program_type', '=', 'referral')], limit=1)
        # Search for an active referral coupon for the customer
        referral_coupon = request.env['loyalty.card'].sudo().search([
            ('partner_id', '=', partner.id),
            ('program_id', '=', referral_program.id),  # Assuming 'referral' identifies referral program type
            ('expiration_date', '>=', one_day_from_now)  # Ensure coupon is not expired
        ], limit=1)

        if not referral_coupon:
            referral_coupon = generate_wallet_coupon(partner, program_name="referral", expiration_days=90, points=1)

        # Clean the mobile number
        ewallet_program = request.env['loyalty.program'].sudo().search([('program_type', '=', 'ewallet')])
        wallet_domain = [
            ('partner_id', '=', partner.id),
            ('program_id', 'in', ewallet_program.ids)
        ]

        if not get_expired_coupons:
            wallet_domain.append(('expiration_date', '>=', fields.Date.today()))

        wallet_entries = request.env['loyalty.card'].sudo().search(wallet_domain, order='create_date desc')

        wallets = [{
            'is_used': wallet.is_used,
            'created_at': wallet.create_date,
            'coupon_code': wallet.code,
            'source': wallet.program_id.name,
            'amount': wallet.points,
            'expires': wallet.expiration_date,
        } for wallet in wallet_entries]

        wallet_expenditures = request.env['sale.order.discount'].sudo().search([
            ('sale_order_id.partner_id', '=', partner.id),
        ], order='create_date desc')

        expenditures = [
            {
                "amount": exp.discount_amount,
                "percentage": exp.percentage,
                "sale_order_id": wallet_expenditures.sale_order_id.id,
                "created_at": wallet_expenditures.create_date,
            }
            for exp in wallet_expenditures
        ]

        return {
            'success': True,
            'refer_code': referral_coupon.code,
            'wallets': wallets,
            'expenditures': expenditures,
        }

    @http.route('/update_coupon_expiration', type='json', auth='none', methods=['POST'], csrf=False)
    @api_key_required
    def update_coupon_expiration(self, **kwargs):
        coupon_id = kwargs["coupon_id"]
        expiration_date = kwargs["expiration_date"]

        coupon = request.env['loyalty.card'].sudo().search([
            ('id', '=', int(coupon_id))
        ], limit=1)

        if not coupon:
            return {'success': False, 'message': 'Coupon not found for this customer.'}

        try:
            new_date = datetime.strptime(expiration_date, '%Y-%m-%d').date()
            coupon.sudo().write({'expiration_date': new_date})
            return {'success': True, 'message': 'Coupon expiration date updated successfully.'}
        except ValueError:
            return {'success': False, 'message': 'Invalid date format. Use YYYY-MM-DD.'}
        except Exception as e:
            return {'success': False, 'message': f'Error: {str(e)}'}

    @http.route('/get_coupon_programs', type='json', auth='none', methods=['GET'], csrf=False)
    @api_key_required
    def get_coupon_programs(self, **kwargs):
        programs = request.env['loyalty.program'].sudo().search(
            [('active', '=', True), ('program_type', '!=', 'ewallet')])

        result = []
        for program in programs:
            result.append({
                'id': program.id,
                'name': program.name,
            })

        return {
            'success': True,
            'programs': result
        }

    @http.route('/create_new_coupon', type='json', auth='none', methods=['POST'], csrf=False)
    @api_key_required
    def create_new_coupon(self, **kwargs):
        customer_mobile = kwargs.get('customer_mobile')
        expiration_date_str = kwargs["coupon_data"].get('expiration_date')
        program_id = kwargs["coupon_data"].get('program_id')
        partner = get_customer_from_mobile(customer_mobile)
        if not partner:
            return {'success': False, 'message': 'Customer not found.'}

        expiration_date = datetime.strptime(expiration_date_str, '%Y-%m-%d')
        coupon_vals = {
            'expiration_date': expiration_date,
            'program_id': int(program_id),
            'partner_mobile': partner.mobile,
            'points': 1
        }

        try:
            coupon = request.env['loyalty.card'].sudo().create(coupon_vals)
            coupon = self._get_coupon_data([coupon], None)[0]
            return {
                'success': True,
                'message': 'Coupon created successfully.',
                'coupon': coupon
            }

        except Exception as e:
            return {'success': False, 'message': f'An error occurred while creating coupon: {str(e)}'}

    @http.route('/add_mobile_water_challenge_prize', type='json', auth='none', methods=['POST'], csrf=False)
    @api_key_required
    def add_mobile_water_challenge_prize(self, **kwargs):
        partner = get_customer_from_mobile(kwargs.get('customer_mobile'))
        if not partner:
            return {'success': False, 'message': 'Customer not found.'}

        generated_wallet = generate_wallet_coupon(partner, program_name="Mobile Water Challenge Reward",
                                                  expiration_days=90, points=200)

        return {
            'success': True,
            "wallet_code": generated_wallet.code,
            "wallet_value": generated_wallet.points,
        }

    @http.route('/check_loyalty_card_wallet', methods=["POST"], type="json", auth="none", csrf=False)
    @api_key_required  # Custom decorator for authentication
    def check_loyalty_card_wallet(self, **kwargs):
        try:
            # Get the current date and time, and subtract 2 hours to get the reference time
            two_hours_ago = fields.Datetime.now() - timedelta(hours=2)
            # get wallet program
            wallet_program = request.env['loyalty.program'].sudo().search(
                [('program_type', '=', 'ewallet'), ('is_new_customer', '=', False), ('next_order', '=', False)],
                limit=1)

            # Search for records where 'added_to_wallet' is false
            referral_records = request.env['loyalty_card_res_partner_rel'].sudo().search([
                ('added_to_wallet', '=', False)
            ])

            if referral_records:
                for record in referral_records:
                    loyalty_card = record.loyalty_card_id
                    if loyalty_card:
                        # Search for sale orders that used this loyalty card (check both coupon_id and partner_id)
                        sale_orders = request.env['sale.order.line'].sudo().search([
                            ('coupon_id', '=', loyalty_card.id),  # Check coupon ID
                            ('order_partner_id', '=', record.res_partner_id.id)  # Check partner ID
                        ])

                        for sale_order in sale_orders:
                            # Get the related picking (delivery) and its 'receive_date'
                            pickings = sale_order.order_id.picking_ids.filtered(lambda p: p.state == 'done')

                            for picking in pickings:
                                if picking.receive_date and picking.receive_date <= two_hours_ago:
                                    # Retrieve the discount value (you can adapt this logic as needed)
                                    discount_value = sum(
                                        reward.discount for reward in loyalty_card.program_id.reward_ids)
                                    # Create a new loyalty card (wallet entry) for the referee
                                    wallet_entry = request.env['loyalty.card'].sudo().create({
                                        'expiration_date': fields.Date.today() + timedelta(days=60),
                                        'coupon_referral_code': loyalty_card.code,
                                        'points': discount_value,  # Set the discount value
                                        'partner_id': loyalty_card.partner_id.id,
                                        'partner_mobile': loyalty_card.partner_mobile,
                                        'program_id': wallet_program.id,
                                        'is_used': False,  # Default is unused
                                    })
                                    # Add discount value to the 'active_wallet_referrer'
                                    loyalty_card.sudo().write({
                                        'active_wallet_referrer': loyalty_card.active_wallet_referrer + discount_value
                                    })

                                    # Update only the 'added_to_wallet' field, not the primary key
                                    record.sudo().write({
                                        'added_to_wallet': True
                                    })

                                    # Calculate total e-wallet balance for the referrer
                                    ewallet_coupons = request.env['loyalty.card'].sudo().search([
                                        ('partner_id', '=', loyalty_card.partner_id.id),
                                        ('program_id', '=', wallet_program.id),
                                        ('expiration_date', '>=', fields.Date.today()),
                                        ('is_used', '=', False)
                                    ])
                                    wallet_balance = sum(coupon.points for coupon in ewallet_coupons)




            return {'status_code': 200,
                    'message': 'Successfully updated active_wallet_referrer for applicable loyalty cards'}

        except Exception as e:
            _logger.error(f"Error occurred while updating wallet_referrer: {e}")
            return {'status_code': 500, 'message': 'Internal server error'}

    @http.route('/wallet/notify_coupon_expiration', methods=["POST"], type="json", auth="none", csrf=False)
    @api_key_required  # Custom decorator for authentication
    def notify_coupon_expiration(self):
        # Find e-wallet coupons expiring in 3 days
        wallet = request.env['loyalty.program'].sudo().search([
            ('program_type', '=', 'ewallet'),
            ('active', '=', True)
        ])
        expiring_coupons = request.env['loyalty.card'].sudo().search([
            ('program_id', 'in', wallet.ids),  # Check the program type is e-wallet
            ('expiration_date', '=', fields.Date.today() + timedelta(days=3)),  # Expiring in 3 days
            ('is_used', '=', False),  # Ensure the coupon is not used
        ])
        print(fields.Date.today() + timedelta(days=3))

        if not expiring_coupons:
            return {"message": "No coupons expiring in 3 days"}

        # Send notifications
        for coupon in expiring_coupons:
            customer = coupon.partner_id
            pass  # Notification removed

        return {"message": "Notifications sent to customers with expiring coupons"}

    @http.route('/discount-programs', methods=["POST"], type="json", auth="none", csrf=False)
    @api_key_required  # Custom decorator for authentication
    def get_discount_programs(self):
        # Adjust the model name and fields to match your setup
        discount_programs = request.env['loyalty.program'].sudo().search([])
        data = []
        for program in discount_programs:
            data.append({
                "id": program.id,
                "name": program.name,
                "program_type": program.program_type,
                "allow_multiple_coupons": program.program_type == "ewallet"
            })

        return {"programs": data}
