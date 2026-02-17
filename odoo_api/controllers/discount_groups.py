# -*- coding: utf-8 -*-
import logging
from collections import defaultdict

from odoo import fields, http
from odoo.http import request

from .controllers import api_key_required
from .functions import get_customer_from_mobile

_logger = logging.getLogger(__name__)


class OdooApi(http.Controller):
    @http.route('/get-customer-segment-data', methods=["POST"], type="json", auth="none", csrf=False)
    @api_key_required
    def get_customer_segment_data(self, **kwargs):
        customer_mobile = kwargs.get('customer_mobile')
        customer = get_customer_from_mobile(customer_mobile)
        if not customer.exists():
            return {'orders_count': 0, 'previous_product_count': {}}

        user_previous_product_count_map = defaultdict(int)
        user_orders = http.request.env['sale.order'].search([
            ('partner_id', '=', customer.id),
            ('state', '=', 'sale'),
            ('refund_status', '!=', 'fully_refunded'),
        ])

        for order in user_orders:
            for line in order.order_line:
                product_id = line.product_id.id
                user_previous_product_count_map[product_id] += line.product_uom_qty

        return {
            'orders_count': len(user_orders),
            'previous_product_count': user_previous_product_count_map
        }

    @http.route('/discount-groups', type='json', auth='none', methods=['POST'])
    @api_key_required
    def get_discount_groups(self, **kwargs):
        """
        API endpoint to fetch a list of discount groups.
        Supports pagination, filtering, and sorting.
        """
        try:
            # Get all active languages
            languages = request.env['res.lang'].get_installed()
            lang_codes = [lang[0] for lang in languages]

            # Parse query parameters
            discount_type = kwargs.get('discount_type')
            sort_by = kwargs.get('sort_by', 'order_num')

            # Prepare the domain for filtering
            domain = []
            if discount_type:
                domain.append(('discount_type', '=', discount_type))

            # Fetch discount groups from the database
            discount_groups = request.env['discount.group'].search(
                domain, order=sort_by
            )

            # Prepare the response data
            response_data = []
            for group in discount_groups:
                # Get translations for each language
                name_translations = {
                    lang: group.with_context(lang=lang).name
                    for lang in lang_codes
                }

                description_translations = {
                    lang: group.with_context(lang=lang).description
                    for lang in lang_codes
                }
                product_details = []
                for product_line in group.product_lines:
                    product_details.append({
                        'id': product_line.product_id.id,
                        'name': product_line.product_id.name,
                        'is_active': product_line.is_active
                    })
                # Base conditions
                conditions = [
                    {
                        'type': 'platform_channel',
                        'operator': 'in',
                        'value': [i.code for i in group.platform_channel_ids],
                        'field_name': 'platform_channel',
                        'product_id': None
                    },
                    {
                        'type': 'priority_behavior',
                        'operator': '=',
                        'value': group.is_exclusive,
                        'field_name': 'is_exclusive',
                        'product_id': None
                    },
                    {
                        'type': 'max_allocations',
                        'operator': '<=',
                        'value': group.max_allocations,
                        'field_name': 'max_allocations',
                        'product_id': None
                    }
                ]
                if group.owner_product_ids:
                    conditions.append({
                        'type': 'product_based',
                        'operator': 'in',
                        'value': [product.id for product in group.owner_product_ids],
                        'field_name': 'owner_products',
                        'product_id': None
                    })

                # Handle segmentation conditions based on segment_type
                if group.segment_type == 'product_count' and group.user_segment_product_ids:
                    for product_condition in group.user_segment_product_ids:
                        conditions.append({
                            'type': 'customer_segmentation',
                            'operator': 'between',
                            'value': [product_condition.product_count_min,
                                      product_condition.product_count_max],
                            'field_name': 'product_count',
                            'product_id': product_condition.product_id.id,
                        })
                elif group.segment_type == 'order_count':
                    conditions.append({
                        'type': 'customer_segmentation',
                        'operator': 'between',
                        'value': [group.order_count_min, group.order_count_max],
                        'field_name': 'order_count',
                        'product_id': None
                    })
                elif group.segment_type == 'city':
                    conditions.append({
                        'type': 'customer_segmentation',
                        'operator': '=',
                        'value': group.city_name,
                        'field_name': 'city',
                        'product_id': None
                    })
                else:  # 'all' or default
                    conditions.append({
                        'type': 'customer_segmentation',
                        'operator': '=',
                        'value': 'all',
                        'field_name': 'customer_segmentation',
                        'product_id': None
                    })

                response_data.append({
                    'id': group.id,
                    'name': name_translations,
                    'description': description_translations,
                    'promotion_type': group.promotion_type,
                    'product_ids': product_details,
                    'discount_value': group.discount_value,
                    'discount_type': group.discount_type,
                    'apply_on': [i.code for i in group.platform_channel_ids],
                    'can_use_in_dropship': group.can_use_in_dropship,
                    'owner_product_ids': [product.id for product in group.owner_product_ids],
                    'order_num': group.order_num,
                    'active_from': group.active_from,
                    'active_to': group.active_to,
                    'is_active': group.is_active,
                    'is_exclusive': group.is_exclusive,
                    'max_allocations': group.max_allocations,
                    'segment_type': group.segment_type,
                    'conditions': conditions
                })

            return response_data
        except Exception as e:
            _logger.error("Error fetching discount groups: %s", str(e))
            return {
                'error': 'Failed to fetch discount groups',
                'details': str(e)
            }