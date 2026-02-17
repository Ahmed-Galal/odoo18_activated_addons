# -*- coding: utf-8 -*-
import requests
import logging
import json

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

from odoo.http import request

_logger = logging.getLogger(__name__)

cities = [('Khamis Mushait', 'Khamis Mushait'), ('Riyadh', 'Riyadh'), ('Taif', 'Taif'), ('Al Qatif', 'Al Qatif'),
          ('Samtah', 'Samtah'), ('Buraydah', 'Buraydah'), ('Jazan', 'Jazan'), ('Al Jubail', 'Al Jubail'),
          ('Al Jubail', 'Al Jubail'), ('Riyadh', 'Riyadh'), ('Abha', 'Abha'), ('Al Bahah', 'Al Bahah'),
          ('Jeddah', 'Jeddah'), ('Arar', 'Arar'), ('Sakakah', 'Sakakah'), ('Turbah', 'Turbah'), ('Dammam', 'Dammam'),
          ('Yanbu', 'Yanbu'), ('Buraydah', 'Buraydah'), ('Duba', 'Duba'), ('Al-Kharj', 'Al-Kharj'),
          ('Shabrir', 'Shabrir'), ('Al Dulaymiyah', 'Al Dulaymiyah'), ('Alhada', 'Alhada'), ('Qilwah', 'Qilwah'),
          ('Taif', 'Taif'), ('Sakakah', 'Sakakah'), ('Al Ahsa', 'Al Ahsa'), ('Unaizah', 'Unaizah'),
          ('Jeddah', 'Jeddah'), ('Al Edabi', 'Al Edabi'), ('Turaif', 'Turaif'), ('Halaba', 'Halaba'),
          ('Makkah', 'Makkah'), ('Sabya', 'Sabya'), ('Tabuk', 'Tabuk'), ('Tanumah', 'Tanumah'),
          ('Al Qasab', 'Al Qasab'), ('Uglat Asugour', 'Uglat Asugour'), ("Al Majma'ah", "Al Majma'ah"),
          ('Hafar Al Batin', 'Hafar Al Batin'), ('Al Khobar', 'Al Khobar'), ('Wadi ad-Dawasir', 'Wadi ad-Dawasir'),
          ('Najran', 'Najran'), ('Hail', 'Hail'), ('Makkah', 'Makkah'), ('Ras Tanura', 'Ras Tanura'),
          ('Dumat al-Jandal', 'Dumat al-Jandal'), ('Al Hofuf', 'Al Hofuf'), ('Tabuk', 'Tabuk'),
          ('Ayn Ibn Fuhayd', 'Ayn Ibn Fuhayd'), ('Ar Rass', 'Ar Rass'), ('Al Qurayyat', 'Al Qurayyat'),
          ('Saihat', 'Saihat'), ('Abu Arish', 'Abu Arish'), ('Al Bahah', 'Al Bahah'), ('Ahad Rafidah', 'Ahad Rafidah'),
          ('Al Lith', 'Al Lith'), ('Khafji', 'Khafji'), ('Farasan Island', 'Farasan Island'),
          ('Al Makhwah', 'Al Makhwah'), ('Najran', 'Najran'), ('Al Namas', 'Al Namas'), ('Jazan', 'Jazan'),
          ('Al Duwadimi', 'Al Duwadimi'), ('Muhayil', 'Muhayil'), ('Madinah', 'Madinah'), ('Safwa', 'Safwa'),
          ('Madinah', 'Madinah'), ('NEOM Community 1', 'NEOM Community 1'), ('Mahalah', 'Mahalah'), ('Arar', 'Arar'),
          ('Al-Kharj', 'Al-Kharj'), ('Al Qunfudhah', 'Al Qunfudhah'), ('Dammam', 'Dammam'), ('Bisha', 'Bisha'),
          ('Khamis Mushait', 'Khamis Mushait'), ('Howtat Bani Tamim', 'Howtat Bani Tamim'), ('Fayfa', 'Fayfa'),
          ('Sharorah', 'Sharorah'), ('AlUla', 'AlUla'), ('Riyadh', 'Riyadh'), ('Jeddah', 'Jeddah'),
          ('Al Ahsa', 'Al Ahsa')]


class ProductTemplate(models.Model):
    _inherit = 'product.template'  # Mark as inheritance

    # Add your custom fields here with the appropriate Odoo field types
    dose = fields.Text(string=_("Dose"))
    usage = fields.Text(string=_("Usage"))
    description = fields.Text(string=_("Description"))
    unit_pack = fields.Text(string=_("Unit Pack"))
    unit_price = fields.Float(string="Unit Price")
    unit_name = fields.Text(string=_("Unit Name"))
    premium_cost = fields.Float(string="Premium Cost")
    dosage_month = fields.Text(string=_("Dosage Month"))
    total_price = fields.Float(string="Total Price")
    brand_name = fields.Text(string=_("Brand Name"))
    is_default_dose = fields.Boolean(string="Is Default Dose", default=False)
    actual_dose = fields.Char(string="Actual Dose", size=256)  # Use Char for varchar
    image_url = fields.Text(string="Image url")
    discount_group_ids = fields.Many2many(
        'discount.group',  # Related model
        string='Discount Groups',  # Field label
        readonly=True  # Make the field read-only
    )


class PlatformChannel(models.Model):
    _name = 'discount.platform.channel'
    _description = 'Platform Channel'

    name = fields.Char(required=True)
    code = fields.Selection([
        ('WEB', 'Website Checkout'),
        ('MOBILE_APP', 'Mobile App'),
    ], required=True)


class DiscountGroupCondition(models.Model):
    _name = 'discount.group.product.condition'
    _description = 'Discount Group Product Condition that is used for user segmentation. ie User has to buy x product y times to be eligible for the bundle'

    discount_group_id = fields.Many2one('discount.group')
    product_id = fields.Many2one('product.product', required=True)

    product_count_min = fields.Integer(
        string='Minimum Product Count',
        default=1,
        help='The minimum number of products for the customer to have to be eligible for this bundle.',
        required=True
    )

    product_count_max = fields.Integer(
        string='Maximum Product Count',
        default=1000,
        help='The maximum number of products for the customer to have to be eligible for this bundle.',
        required=True
    )

    @api.constrains('product_count_min', 'product_count_max')
    def _check_product_counts(self):
        for record in self:
            if record.product_count_min < 1:
                raise ValidationError(_('Minimum Product Count must be greater than or equal to 1.'))
            if record.product_count_max > 10000:
                raise ValidationError(_('Maximum Product Count must not exceed 10000.'))
            if record.product_count_min > record.product_count_max:
                raise ValidationError(
                    _('Maximum Product Count must be greater than or equal to Minimum Product Count.'))


class DiscountGroup(models.Model):
    _name = 'discount.group'
    _description = 'Discount Group'

    name = fields.Char(string='Name', required=True, translate=True)
    description = fields.Text(
        string='Description',
        help="Detailed explanation of this discount bundle. Will be visible to customers in promotions.",
        translate=True
    )
    # Add a new field to distinguish between bundle and flash sale types
    promotion_type = fields.Selection(
        selection=[
            ('bundle', 'Bundle Discount'),
            ('flash', 'Flash Sale')
        ],
        string='Promotion Type',
        default='bundle',
        required=True
    )
    product_lines = fields.One2many(
        'discount.group.product',
        'discount_group_id',
        string='Products with Status'
    )

    # Keep original field for compatibility (hidden in views)
    product_ids = fields.Many2many(
        'product.product',
        compute='_compute_product_ids',
        store=True,
        string='Products (Technical)'
    )
    discount_value = fields.Float(string='Discount Value')
    discount_type = fields.Selection([
        ('FIXED_VALUE', 'Fixed Amount'),
        ('PERCENTAGE', 'Percentage')
    ], string='Discount Type', required=True, default='FIXED_VALUE')
    owner_product_ids = fields.Many2many(
        'product.product',
        'discount_group_owner_product_rel',
        'group_id',
        'product_id',
        string='Owner Products'
    )
    order_num = fields.Integer(string='Order Number', help="Defines the priority of the discount group.")
    active_from = fields.Datetime(string='Active From')
    active_to = fields.Datetime(string='Active To')
    is_active = fields.Boolean(
        string='Is Active',
        compute='_compute_is_active',
        store=True,
        help="Automatically calculated based on current time and active dates"
    )
    platform_channel_ids = fields.Many2many(
        'discount.platform.channel',
        string='Apply Discount On',
        help="Select one or more platforms where the discount applies."
    )
    # Add new fields
    discount_rule_id = fields.Many2one(
        'discount.rule',
        string='Discount Rule',
    )

    available_stock = fields.Integer(
        string='Available Stock',
        compute='_compute_available_stock',
        help="Calculated available stock for all bundle items"
    )

    stock_status = fields.Selection([
        ('available', 'Available'),
        ('low_stock', 'Low Stock'),
        ('out_of_stock', 'Out of Stock')
    ], string='Stock Status', compute='_compute_stock_status')

    max_allocations = fields.Integer(
        string='Maximum Allocations',
        help="Maximum number of times this bundle can be purchased (0 for unlimited)"
    )
    is_exclusive = fields.Boolean(string='Is Exclusive', default=True)
    # User Segmentation Configuration
    segment_type = fields.Selection([
        ('order_count', 'By Order Count'),
        ('product_count', 'By Product Count'),
        ('city', 'By City'),
    ], string='Segment Type', default='order_count', required=True)

    order_count_min = fields.Integer(
        string='Minimum Order Count',
        help='The minimum number of orders for the customer to have to be eligible for this bundle. Set to 1 to include returning customers only.',
        default=0
    )

    order_count_max = fields.Integer(
        string='Maximum Order Count',
        help='The Maximum number of orders for the customer to have to be eligible for this bundle. Set to 0 to choose new customers only.',
        default=1000
    )

    user_segment_product_ids = fields.One2many(
        'discount.group.product.condition',
        'discount_group_id',
        string='Products for eligibility',
        help='Products user should have bought to be eligible for this bundle.'
    )

    city_name = fields.Selection(cities, string='City')
    can_use_in_dropship = fields.Boolean(string="can_use_in_dropship", default=False)

    @api.constrains('order_count_min', 'order_count_max', 'segment_type')
    def _check_order_counts(self):
        for record in self:
            if record.segment_type == 'order_count':
                if record.order_count_min < 0:
                    raise ValidationError(_('Minimum Order Count must be greater than or equal to 0.'))
                if record.order_count_max > 10000:
                    raise ValidationError(_('Maximum Order Count must not exceed 10000.'))
                if record.order_count_min > record.order_count_max:
                    raise ValidationError(
                        _('Maximum Order Count must be greater than or equal to Minimum Order Count.'))

    @api.constrains('city_name', 'segment_type')
    def _check_city_name(self):
        for record in self:
            if record.segment_type == 'city' and not record.city_name:
                raise ValidationError(_('City name must be set for City segment.'))

    @api.constrains('active_from', 'active_to')
    def _check_dates(self):
        for group in self:
            if group.active_from and group.active_to and group.active_from > group.active_to:
                raise ValidationError(_("End date cannot be before start date"))

    # Make field readonly in views when promotion_type is flash
    @api.onchange('promotion_type')
    def _onchange_promotion_type(self):
        if self.promotion_type == 'flash':
            self.discount_rule_id = False

    @api.depends('product_lines.product_id')
    def _compute_product_ids(self):
        for group in self:
            group.product_ids = group.product_lines.mapped('product_id')

    def _send_webhook(self, data):
        """Helper function to send webhook data"""
        _logger.info(" Discount Webhook Payload: %s", data)
        publisher_url = self.env['ir.config_parameter'].sudo().get_param('publisher_url')
        WEBHOOK_URL = f"{publisher_url}?endpoint=odoo/discount-groups"
        auth = self.env['ir.config_parameter'].sudo().get_param('update_product_auth')
        headers = {
            'Content-Type': 'application/json',
            'Authorization': auth
        }
        try:
            res = requests.post(WEBHOOK_URL, data=json.dumps(data), headers=headers)
        except requests.exceptions.RequestException as e:
            _logger.error(f"Failed to send webhook: {e}")

    @staticmethod
    def _prepare_webhook_payload(records):
        """Helper function to structure webhook payload including segment conditions"""
        # Get all active languages
        languages = request.env['res.lang'].get_installed()
        lang_codes = [lang[0] for lang in languages]
        payload = []
        for record in records:
            # Get translations for each language
            name_translations = {
                lang: record.with_context(lang=lang).name
                for lang in lang_codes
            }

            description_translations = {
                lang: record.with_context(lang=lang).description
                for lang in lang_codes
            }
            # Get product status mapping from the intermediate model
            product_details = []
            for product_line in record.product_lines:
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
                    'value': [i.code for i in record.platform_channel_ids],
                    'field_name': 'platform_channel',
                    'product_id': None
                },
                {
                    'type': 'priority_behavior',
                    'operator': '=',
                    'value': record.is_exclusive,
                    'field_name': 'is_exclusive',
                    'product_id': None
                },
                {
                    'type': 'max_allocations',
                    'operator': '<=',
                    'value': record.max_allocations,
                    'field_name': 'max_allocations',
                    'product_id': None
                }
            ]
            if record.owner_product_ids:
                conditions.append({
                    'type': 'product_based',
                    'operator': 'in',
                    'value': [product.id for product in record.owner_product_ids],
                    'field_name': 'owner_products',
                    'product_id': None
                })

            # Handle segmentation conditions based on segment_type
            if record.segment_type == 'product_count' and record.user_segment_product_ids:
                for product_condition in record.user_segment_product_ids:
                    conditions.append({
                        'type': 'customer_segmentation',
                        'operator': 'between',
                        'value': [product_condition.product_count_max],
                        'field_name': 'product_count',
                        'product_id': product_condition.product_id.id,
                        'product_code': product_condition.product_id.default_code
                    })
            elif record.segment_type == 'order_count':
                conditions.append({
                    'type': 'customer_segmentation',
                    'operator': 'between',
                    'value': [record.order_count_min, record.order_count_max],
                    'field_name': 'order_count',
                    'product_id': None
                })
            elif record.segment_type == 'city':
                conditions.append({
                    'type': 'customer_segmentation',
                    'operator': '=',
                    'value': record.city_name,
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

            payload.append({
                'id': record.id,
                'name': name_translations,
                'description': description_translations,
                'promotion_type': record.promotion_type,
                'product_ids': product_details,
                'discount_value': record.discount_value,
                'discount_type': record.discount_type,
                'apply_on': [i.code for i in record.platform_channel_ids],
                'can_use_in_dropship': record.can_use_in_dropship,
                'owner_product_ids': [product.id for product in record.owner_product_ids],
                'order_num': record.order_num,
                'active_from': record.active_from.isoformat() if record.active_from else None,
                'active_to': record.active_to.isoformat() if record.active_to else None,
                'is_active': record.is_active,
                'is_exclusive': record.is_exclusive,
                'max_allocations': record.max_allocations,
                'segment_type': record.segment_type,
                'conditions': conditions
            })

        return payload

    def get_active_discounts(self, product_ids=None):
        """Get currently active discounts for given products"""
        domain = [
            ('is_active', '=', True),
            ('product_ids', 'in', product_ids)
        ]
        return self.search(domain, order='order_num')

    def create(self, vals):
        """Override create method to send webhook after creation"""
        records = super(DiscountGroup, self).create(vals)
        payload = self._prepare_webhook_payload(records)
        self._send_webhook(payload)
        return records

    def write(self, vals):
        """
        Override the write method to update the discount_group_ids field
        in the product.template model when product_ids are modified.
        Additionally, send a webhook notification when any field is changed.
        """

        # Call the super method to perform the default write operation
        # Skip webhook if this is a status update

        res = super(DiscountGroup, self).write(vals)
        # Store the original product_ids before the update
        original_product_map = {group.id: set(group.product_ids.ids) for group in self}

        # Send webhook notification BEFORE modifying related records
        payload = self._prepare_webhook_payload(self)
        self._send_webhook(payload)

        # Check if product_ids are being updated
        if 'product_ids' in vals:
            for group in self:
                new_product_ids = set(group.product_ids.ids)  # Current product list after update
                original_product_ids = original_product_map.get(group.id, set())

                # Determine added and removed products
                added_products = new_product_ids - original_product_ids
                removed_products = original_product_ids - new_product_ids

                #  Collect all product templates for added updates
                added_templates = self.env['product.template'].browse(
                    self.env['product.product'].browse(added_products).mapped('product_tmpl_id').ids
                )
                #  Collect affected product templates for removed products
                removed_templates = self.env['product.template'].browse(
                    self.env['product.product'].browse(removed_products).mapped('product_tmpl_id').ids
                )

                #  Add discount group to newly associated products
                for template in added_templates:
                    template.write({'discount_group_ids': [(4, group.id)]})  # Add group

                #  Remove discount group from disassociated products
                for template in removed_templates:
                    template.write({'discount_group_ids': [(3, group.id)]})  # Remove group

        return res

    @api.depends('product_ids', 'discount_rule_id.stock_handling')
    def _compute_available_stock(self):
        for group in self:
            if not group.product_ids:
                group.available_stock = 0
                continue

            # Get only products that track stock (ignore services)
            stock_products = group.product_ids.filtered(
                lambda p: p.type == 'product' and p.detailed_type != 'service'
            )

            if not stock_products:
                # Case 1: Only services in bundle - consider as infinite stock
                group.available_stock = 0
            else:
                # Case 2: Physical products exist - get minimum stock
                try:
                    group.available_stock = min(
                        product.qty_available
                        for product in stock_products
                    )
                except ValueError:
                    # Fallback if unexpected error occurs
                    group.available_stock = 0

    @api.depends('available_stock', 'discount_rule_id')
    def _compute_stock_status(self):
        for group in self:
            if group.available_stock <= 0:
                group.stock_status = 'out_of_stock'
            elif (group.discount_rule_id.stock_handling == 'threshold' and
                  group.available_stock <= group.discount_rule_id.threshold_value):
                group.stock_status = 'low_stock'
            else:
                group.stock_status = 'available'

    @api.depends('active_from', 'active_to', 'stock_status',
                 'discount_rule_id.stock_handling',
                 'discount_rule_id.expiration_criteria',
                 'discount_rule_id.threshold_value')
    def _compute_is_active(self):
        """Determines if discount group should be active based on configured rules"""
        now = fields.Datetime.now()

        for group in self:
            # Helper function for time check
            def is_time_active():
                return (
                        (not group.active_from or group.active_from <= now) and
                        (not group.active_to or group.active_to >= now)
                )

            # Helper function for stock check
            def is_stock_active():
                if not group.discount_rule_id:
                    return True

                rule = group.discount_rule_id
                if rule.stock_handling == 'hard_cutoff':
                    return group.stock_status != 'out_of_stock'
                elif rule.stock_handling == 'threshold':
                    return (group.available_stock or 0) >= (rule.threshold_value or 0)
                return True  # Default for unknown handling

            # Main logic flow
            if not group.discount_rule_id:
                new_status = is_time_active()
                if group.is_active != new_status:
                    group.is_active = new_status
                continue
            else:
                rule = group.discount_rule_id
                if rule.expiration_criteria == 'time_only':
                    new_status = is_time_active()
                elif rule.expiration_criteria == 'stock_only':
                    new_status = is_stock_active()
                elif rule.expiration_criteria == 'both':
                    new_status = is_time_active() and is_stock_active()
                else:
                    new_status = is_time_active()  # Fallback
                if group.is_active != new_status:
                    group.is_active = new_status

    def action_view_rule(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'discount.rule',
            'res_id': self.discount_rule_id.id,
            'views': [(False, 'form')],
            'target': 'current',
        }

    @api.model
    def update_discount_group_status(self):
        """Simplified version without separate cursor"""
        all_groups = self.search([])
        for group in all_groups:
            # Force recompute just this group's status
            group._compute_is_active()
        # Then update all related discount group products
        product_model = self.env['discount.group.product']
        products = product_model.search([])

        # Call compute method for all products (will handle changes internally)
        products._compute_is_active()

        return True


class DiscountGroupProduct(models.Model):
    _name = 'discount.group.product'
    _description = 'Discount Group Product Status'

    product_id = fields.Many2one('product.product', required=True)
    discount_group_id = fields.Many2one('discount.group', required=True)
    is_active = fields.Boolean(compute='_compute_is_active', store=True)
    stock_status = fields.Selection([
        ('available', 'Available'),
        ('low_stock', 'Low Stock'),
        ('out_of_stock', 'Out of Stock')
    ],
        compute='_compute_is_active')
    # Add threshold field that can override the global threshold
    threshold_override = fields.Integer(
        string='Custom Threshold',
        help="Override the global threshold for this specific product (0 to use global threshold)"
    )

    def write(self, vals):
        """
        Override the write method to update the discount_group_product status.
        Additionally, send a webhook notification when any field is changed.

        Args:
            vals (dict): Dictionary of field values to update

        Returns:
            bool: True if the write was successful
        """
        # Call the super method to perform the default write operation
        res = super(DiscountGroupProduct, self).write(vals)

        try:
            # Send webhook notification after modification
            payload = DiscountGroup._prepare_webhook_payload(self.discount_group_id)
            DiscountGroup._send_webhook(self, payload)
        except Exception as e:
            _logger.error("Failed to send webhook notification: %s", str(e))

        return res

    @api.depends('product_id', 'discount_group_id.promotion_type',
                 'discount_group_id.is_active', 'discount_group_id.discount_rule_id',
                 'threshold_override')
    def _compute_is_active(self):
        for record in self:
            if record.discount_group_id.promotion_type == 'flash':
                # Flash sale logic - individual product status with threshold
                qty = record.product_id.qty_available

                # Determine which threshold to use
                threshold = (
                    record.threshold_override
                    if record.threshold_override > 0
                    else record.discount_group_id.discount_rule_id.threshold_value
                    if record.discount_group_id.discount_rule_id
                    else 0
                )

                if qty <= 0:
                    new_active = False
                    new_status = 'out_of_stock'
                elif threshold and qty <= threshold:
                    new_active = False  # Still active but low stock
                    new_status = 'low_stock'
                else:
                    new_active = True
                    new_status = 'available'
            else:
                # Bundle logic - follow group status
                new_active = record.discount_group_id.is_active
                new_status = record.discount_group_id.stock_status
            if record.is_active != new_active:
                record.write({"is_active": new_active})
            if record.stock_status != new_status:
                record.stock_status = new_status
