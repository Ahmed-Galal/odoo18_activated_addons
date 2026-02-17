# -*- coding: utf-8 -*-
import json
from odoo import fields, api, http, _
from odoo.http import request, Response

from .functions import *
from .functions import _prepare_picking_data, _validate_discount, _apply_wallet_discount, _validate_total_and_tax, \
    _create_mo_from_vendor_location

_logger = logging.getLogger(__name__)


class OdooApi(http.Controller):
    @http.route('/create_sale_order', methods=["POST"], type="json", auth="none", csrf=False)
    @api_key_required
    def create_sale_order(self, **kwargs):
        _logger.info(f"Received payload for create_sale_order: {json.dumps(kwargs)}")
        product_data = []
        partner_info = kwargs.get("partner_info", {})
        partner_name = partner_info.get("partner_name")
        partner_mobile = partner_info.get("mobile")
        partner_email = partner_info.get("email")
        partner_city = partner_info.get("city")
        sale_order_id = kwargs.get("sale_order_id")
        payment_status = kwargs.get("payment_status")
        payment_id = kwargs.get("payment_id")
        coupon_code = kwargs.get("coupon_code")
        total_vat = kwargs.get("total_vat")
        default_warehouse_id = kwargs.get("warehouse_id")  # Renamed from warehouse_id to default_warehouse_id
        deducted_wallet = kwargs.get("deducted_wallet")  # Amount to be used from wallet
        order_lines = kwargs.get("product_ids", [])

        # Validate the default warehouse ID if provided
        default_warehouse = None
        if default_warehouse_id:
            default_warehouse = request.env['stock.warehouse'].sudo().browse(default_warehouse_id)
            if not default_warehouse.exists():
                return {'status_code': 400, 'message': 'Invalid warehouse ID'}

        # Retrieve or create the customer in Odoo
        try:
            customer_in_odoo = get_customer_from_mobile(partner_mobile)
            trimmed_partner_name = partner_name.strip()

            if customer_in_odoo:
                if customer_in_odoo.name.strip() != trimmed_partner_name:
                    customer_in_odoo.write({'name': trimmed_partner_name})
        except Exception as e:
            _logger.error(f"An error occurred: {e}")
            return {'status_code': 400}

        if not customer_in_odoo:
            try:
                customer_in_odoo = request.env['res.partner'].sudo().create(
                    {'name': partner_name, 'mobile': partner_mobile, 'email': partner_email, 'city': partner_city,
                     'country_id': 192})
            except Exception as e:
                _logger.error(f"An error occurred: {e}")
                return {'status_code': 400}

        # Validate total and tax
        total_exclude_vat = kwargs.get("total_exclude_vat")
        total_include_vat = kwargs.get("total_include_vat")
        validation_result = _validate_total_and_tax(order_lines, total_exclude_vat, total_include_vat, total_vat,
                                                    deducted_wallet)
        if validation_result:
            return validation_result  # Return the error message if validation fails

        # Handle coupon code and loyalty card logic
        discount_program_type_id = None
        if coupon_code:
            for code in coupon_code:
                loyalty_card = request.env['loyalty.card'].sudo().search([('code', '=', code)], limit=1)
                discount_program_type_id = loyalty_card.program_id.id
                if loyalty_card:
                    # Call the separate function to handle the loyalty card logic
                    response = process_loyalty_card(loyalty_card, customer_in_odoo, kwargs.get("product_ids", []))
                    if response['status_code'] != 200:
                        return response  # Return the error message from the function if any

        # Process wallet deduction if present
        if deducted_wallet:
            try:
                if deducted_wallet.get('wallet_amount'):
                    wallet_lines = _apply_wallet_discount(deducted_wallet, customer_in_odoo,
                                                          kwargs.get("product_ids", []), total_vat)
                    product_data.extend(wallet_lines)
            except Exception as e:
                _logger.error(f"Wallet deduction failed: {e}")

        # Check if any product line is from a vendor stock warehouse
        has_vendor_warehouse = False
        for line in order_lines:
            # Use warehouse from product line if provided, else default
            line_warehouse_id = line.get("warehouse_id")
            if not line_warehouse_id:
                # Skip service or lines without warehouse
                continue
            warehouse = request.env['stock.warehouse'].sudo().browse(line_warehouse_id)
            if warehouse.exists() and warehouse.is_vendor_stock:
                has_vendor_warehouse = True
                break

        # Attempt to assign a wallet only if no vendor warehouse used
        try:
            if not has_vendor_warehouse and kwargs.get('total_include_vat') > 200:
                assign_wallet_to_customer(customer_in_odoo)
        except Exception as e:
            _logger.error(f"Failed to assign wallet: {e}")

        # Check if sale_order_id is present and payment_status is 'paid'
        if sale_order_id and payment_status == 'paid':
            sale_order = request.env['sale.order'].sudo().browse(sale_order_id)
            if not sale_order:
                return {'status_code': 400, 'message': 'Sale order not found'}

            invoice = sale_order._create_invoices({'move_type': 'out_invoice'})
            if invoice:
                try:
                    invoice.action_post()
                    invoice.action_register_payment()
                except:
                    return {'status_code': 400, 'message': 'Failed to post and register payment for invoice'}

                # Register the payment as before
                payment = self.register_payment(invoice, sale_order.partner_id)
                return {'status_code': 200, 'message': 'Payment registered successfully', 'payment_id': payment.id}

        shipping_company_ids = []
        dropship_route = request.env['stock.route'].sudo().search([('name', '=', 'Dropship dawaa')], limit=1)

        # If no sale_order_id or payment_status is not 'paid', proceed with sale order creation
        for product_dict in order_lines:
            product_id = int(product_dict.get("id"))
            quantity = product_dict.get("quantity", 1)
            price_unit = product_dict.get("price_exclude_vat")
            vat_value = product_dict.get("vat_value")
            coupon_id = product_dict.get("coupon_id")
            discount_group = product_dict.get("discount_group")
            is_shipping_item = product_dict.get("is_shipping_item")
            line_warehouse_id = product_dict.get("warehouse_id",
                                                 default_warehouse_id)  # Get line-specific warehouse or use default
            is_dropshipping = product_dict.get('is_dropshipping')

            if not partner_mobile:
                return {'status_code': 400, 'message': 'Mobile is required'}

            if total_vat == 0:
                tax_id = None
            elif vat_value == 0:
                tax_id = None
            else:
                try:
                    tax_ids = request.env['account.tax'].sudo().search(
                        [('type_tax_use', '=', 'sale'), ('amount', '=', vat_value * 100)])
                except Exception as e:
                    _logger.error(f"An error occurred: {e}")
                    return {'status_code': 400}
                if tax_ids:
                    tax_id = tax_ids[0].id
                else:
                    tax_id = None

            # Validate discount object if present
            if discount_group:
                validation_result = _validate_discount(discount_group, product_dict, order_lines)
                if validation_result:
                    return validation_result  # Return the error message if validation fails

            # Prepare line values
            line_values = {
                'product_id': product_id,
                'product_uom_qty': quantity,
                'price_unit': price_unit,
                'coupon_id': coupon_id,
                'tax_id': [(6, 0, [tax_id])] if tax_id else False,
                'discount_program_type_id': discount_program_type_id if coupon_id else None,
            }

            # If line has specific warehouse, add it to the line
            if line_warehouse_id:
                line_values['product_warehouse_id'] = line_warehouse_id

            if is_shipping_item:
                shipping_company = request.env['shipping.company'].sudo().search([('product_id', '=', product_id)],
                                                                                 limit=1)
                if shipping_company:
                    shipping_company_ids.append(shipping_company.id)
            # Detect or assign route
            if is_dropshipping:
                if dropship_route:
                    line_values['route_id']=dropship_route.id if dropship_route else None
            product_data.append((0, 0, line_values))

        sale_order_vals = {
            'partner_id': customer_in_odoo.id,
            'order_line': product_data,
            'warehouse_id': default_warehouse.id if default_warehouse_id else 1,  # Default warehouse for the order
            "order_seq_id": kwargs.get('order_seq_id') if kwargs.get('order_seq_id') else None,
            "gateway_payment_id": kwargs.get('gateway_payment_id') if kwargs.get('gateway_payment_id') else None,
            "payment_id": payment_id if payment_id else None,
            "shipping_company_ids": [(6, 0, shipping_company_ids)]
        }

        # Create the sale order
        try:
            sale_order = request.env['sale.order'].sudo().create(sale_order_vals)
        except Exception as e:
            _logger.error(f"An error occurred: {e}")
            return {'status_code': 400}

        try:
            sale_order.action_confirm()
        except Exception as e:
            _logger.error(f"An error occurred confirm : {e}")
            return {'status_code': 400}

        # Handle manufacturing products
        if contains_manufacturing_product(sale_order):
            process_manufacturing_order(sale_order)
        # Handle manufacturing products for dropshipping
        if any(product_dict.get("is_dropshipping") for product_dict in order_lines):
            try:
                created_mos = _create_mo_from_vendor_location(sale_order, dropship_route)
                if created_mos:
                    _logger.info(f"Created {len(created_mos)} manufacturing orders for SO {sale_order.name}")
            except Exception as e:
                _logger.error(f"Error creating manufacturing orders: {str(e)}")
        # Validate delivery - modified to handle multiple warehouses
        validate_delivery(sale_order)

        current_datetime = datetime.now()
        invoice_line_ids = product_data

        # Create the invoice
        try:
            invoices = sale_order._create_invoices({'move_type': 'out_invoice',
                                                    'partner_id': customer_in_odoo.id,
                                                    'invoice_line_ids': invoice_line_ids,
                                                    'invoice_date': current_datetime.date(), })
        except Exception as e:
            _logger.error(f"An error occurred in create invoice: {e}")
            return {'status_code': 400}

        invoice = invoices
        if invoice:
            try:
                invoice.action_post()
                invoice.action_register_payment()
            except Exception as e:
                _logger.error(f"An error occurred: {e}")
                return {'status_code': 400}

            # Get picking information using the separate function
            picking_data = _prepare_picking_data(sale_order)

            # Register the payment
            # Check the invoice total
            if invoice.amount_total > 0:
                payment = self.register_payment(invoice, customer_in_odoo)
                return {'status_code': 200, 'message': 'Order created and payment registered successfully',
                        'sale_order_id': sale_order.id, 'payment_id': payment.id, 'pickings': picking_data}
            else:
                # Skip payment for zero total
                _logger.info("Invoice total is zero; no payment registered, but workflow completed.")

                return {
                    'status_code': 200,
                    'message': 'Order created, but payment not registered as invoice total is zero',
                    'sale_order_id': sale_order.id,
                    'payment_id': None,  # Explicitly set payment_id to null
                    'pickings': picking_data
                }

    def register_payment(self, invoice, partner):
        # Check for specific products in invoice lines to determine the journal
        tamara_product_exists = any(line.product_id.name == "Tamara" for line in invoice.invoice_line_ids)
        tabby_product_exists = any(line.product_id.name == "Tabby" for line in invoice.invoice_line_ids)
        zid_product_exists = any(line.product_id.name == "Zid" for line in invoice.invoice_line_ids)
        moyasar_product_exists = any(line.product_id.name == "Moyassar" for line in invoice.invoice_line_ids)

        if tamara_product_exists:
            journal = request.env['account.journal'].sudo().search([('name', '=', 'Tamara')])
        elif tabby_product_exists:
            journal = request.env['account.journal'].sudo().search([('name', '=', 'Tabby')])
        elif zid_product_exists:
            journal = request.env['account.journal'].sudo().search([('name', '=', 'Zid')])
        elif moyasar_product_exists:
            journal = request.env['account.journal'].sudo().search([('name', '=', 'Moyasar')])
        else:
            journal = request.env['account.journal'].sudo().search([('name', '=', 'Cash')])

        try:
            payment = request.env['account.payment'].sudo().create({
                "payment_type": "inbound",
                "partner_type": "customer",
                "company_id": 1,
                "partner_id": partner.id,
                "country_code": "SA",
                "currency_id": 150,
                "journal_id": journal.id,
                'amount': invoice.amount_total,
                "create_date": datetime.today(),
            })
        except Exception as e:
            _logger.error(f"An error occurred: {e}")
            return {'status_code': 400}

        payment.action_post()

        receivable_line = payment.line_ids.filtered('credit')
        if receivable_line:
            invoice.js_assign_outstanding_line(receivable_line.id)

        return payment

    @http.route('/list-products', methods=["POST"], type="json", auth="none", csrf=False)
    @api_key_required
    def list_products(self, **kwargs):
        # Read Product from table product.product
        user_id = request.uid
        user_obj = request.env['res.users'].sudo().browse(user_id)

        products_obj = request.env['product.product'].sudo()
        domain = []
        product_id = kwargs.get("product_id")
        if product_id:
            domain.append(('id', '=', product_id))
        read_products = products_obj.with_user(user_obj).search(domain)
        products_list = []
        for pr in read_products:
            value_dict = {}
            value_dict["id"] = str(pr.id)
            value_dict["name_en"] = pr.name
            value_dict["description_en"] = pr.description
            value_dict["dose_en"] = pr.dose
            value_dict["image"] = pr.image_url
            value_dict["brand_name_en"] = pr.brand_name
            value_dict["is_default_dose"] = pr.is_default_dose
            value_dict["quantity"] = str(pr.virtual_available)
            value_dict["is_available_for_sale"] = bool(pr.virtual_available and pr.virtual_available > 0)
            value_dict["internal_reference"] = pr.default_code
            value_dict["unit_pack_en"] = pr.unit_pack
            value_dict["unit_name_en"] = pr.unit_name
            value_dict["discount_group_ids"] = pr.discount_group_ids.ids

            value_dict["usage_en"] = pr.usage
            tax_rate_str = pr.taxes_id[0].display_name[:-1] if pr.taxes_id and pr.taxes_id[0].display_name.endswith(
                '%') else 0.0
            value_dict["tax"] = float(tax_rate_str) / 100 if pr.taxes_id else 0.0
            value_dict["actual_dose"] = pr.actual_dose

            # Check for price fields based on your Odoo configuration
            if hasattr(pr, 'lst_price'):  # Assuming standard list price exists
                price_without_tax = pr.lst_price
            elif hasattr(pr, 'standard_price'):  # Check for cost price as a fallback
                price_without_tax = pr.standard_price
            else:
                price_without_tax = 0.0  # Handle cases where no price field is found

            if len(pr.taxes_id) > 1:
                tax_record = pr.taxes_id[0]  # Assuming a single tax for simplicity
                price_with_tax = price_without_tax * (1 + tax_record.amount / 100)
            else:
                price_with_tax = price_without_tax

            value_dict["price_without_tax"] = str(price_without_tax)
            value_dict["price_with_tax"] = str(price_with_tax)
            # Determine if the product is manufactured based on BOM
            boms = request.env['mrp.bom'].sudo().search([('product_tmpl_id', '=', pr.product_tmpl_id.id)])
            value_dict["is_manufactured"] = bool(boms)
            # Check if the product is manufactured and get the minimum quantity from BoM
            if boms:
                # Iterate through all materials in the BoM and compute the minimum on-hand and forecasted quantities
                min_virtual_available = float('inf')

                for bom in boms:
                    for line in bom.bom_line_ids:
                        material = line.product_id
                        min_virtual_available = min(min_virtual_available, material.virtual_available)

                value_dict[
                    "quantity"] = min_virtual_available  # Minimum forecasted quantity of BoM materials
            # Fetch warehouse-wise virtual stock
            warehouses_stock = []
            warehouses = request.env['stock.warehouse'].sudo().search([])  # Get all warehouses

            for warehouse in warehouses:
                if not warehouse.exists():
                    continue  # Skip deleted/inaccessible warehouses
                warehouse_id = warehouse.id
                warehouse_name = warehouse.name

                # Check if the product is manufactured and has a BoM
                if boms:
                    min_qty_available = float('inf')
                    min_virtual_available = float('inf')

                    for bom in boms:
                        for line in bom.bom_line_ids:
                            material = line.product_id

                            # Get per-warehouse stock for the material
                            material_qty_available = material.with_context(
                                warehouse=warehouse.id).qty_available
                            material_virtual_available = material.with_context(
                                warehouse=warehouse.id).virtual_available

                            # Find the minimum among all materials
                            min_qty_available = min(min_qty_available, material_qty_available)
                            min_virtual_available = min(min_virtual_available, material_virtual_available)

                    # If there were no components, set to zero
                    if min_qty_available == float('inf'):
                        min_qty_available = 0
                    if min_virtual_available == float('inf'):
                        min_virtual_available = 0

                else:
                    # Get direct virtual available for non-manufactured products
                    min_qty_available = pr.with_context(warehouse=warehouse.id).qty_available
                    min_virtual_available = pr.with_context(warehouse=warehouse.id).virtual_available

                warehouses_stock.append({
                    "warehouse_id": warehouse_id,
                    "warehouse_name": warehouse_name,
                    "qty_available": min_qty_available,  # BoM-based min stock
                    "virtual_available": min_virtual_available  # BoM-based min forecasted stock
                })
            # Identify Vendor Location (Assuming single company setup)
            vendor_locations = request.env['stock.location'].sudo().search([
                ('usage', '=', 'supplier')
            ])

            # ... inside your for-loop for each product ...
            for vendor_location in vendor_locations:
                if vendor_location:
                    if boms:
                        min_qty_available_vendor = float('inf')
                        min_virtual_available_vendor = float('inf')

                        for bom in boms:
                            for line in bom.bom_line_ids:
                                material = line.product_id

                                # Get vendor location stock
                                qty_available = request.env['stock.quant'].sudo()._get_available_quantity(
                                    material, vendor_location
                                )
                                virtual_available = material.with_context(location=vendor_location.id).virtual_available

                                min_qty_available_vendor = min(min_qty_available_vendor, qty_available)
                                min_virtual_available_vendor = min(min_virtual_available_vendor, virtual_available)

                        if min_qty_available_vendor == float('inf'):
                            min_qty_available_vendor = 0
                        if min_virtual_available_vendor == float('inf'):
                            min_virtual_available_vendor = 0
                    else:
                        min_qty_available_vendor = request.env['stock.quant'].sudo()._get_available_quantity(
                            pr, vendor_location
                        )
                        min_virtual_available_vendor = pr.with_context(location=vendor_location.id).virtual_available

                    # Append vendor location stock data
                    warehouses_stock.append({
                        "warehouse_id": vendor_location.id,
                        "warehouse_name": vendor_location.display_name,
                        "qty_available": min_qty_available_vendor,
                        "virtual_available": min_virtual_available_vendor
                    })

            value_dict["warehouses_stock"] = warehouses_stock  # Add per-warehouse stock details
            products_list.append(value_dict)

        return products_list

    @http.route('/update_delivery_info', type='json', auth='none', methods=['POST'], csrf=False)
    @api_key_required
    def update_delivery_info(self, **kwargs):
        # Extract the payload
        _logger.info(f"Received payload for update_delivery_info: {json.dumps(kwargs)}")

        # Get the params list from the payload
        params_list = kwargs.get('updates')

        if not params_list:
            return {'status_code': 400, 'message': 'No params provided in payload'}

        results = []

        for params in params_list:
            # Get the values from each params object
            awb = params.get('AWB')
            sales_order_id = params.get('sales_order_id')
            picking_id = params.get('picking_id')
            delivery_address = params.get('delivery_address')
            receive_date = params.get('receive_date')
            city = params.get('city')
            shipping_id = params.get('shipping_id')
            shipping_seq_id = params.get('shipping_seq_id')
            shipping_status = params.get('shipping_status')
            picking_at = params.get('picking_at')

            # Parse the receive_date string to a datetime object
            local_receive_date = None
            try:
                if receive_date:
                    local_receive_date = datetime.strptime(receive_date, '%Y-%m-%d %H:%M:%S')
            except Exception as e:
                results.append({
                    'status_code': 400,
                    'message': f'Error parsing date: {str(e)}',
                    'reference': sales_order_id or picking_id
                })
                continue

            # Find the picking either by picking_id or sales_order_id
            try:
                if picking_id:
                    picking = request.env['stock.picking'].sudo().browse(picking_id)
                    if not picking.exists():
                        results.append({
                            'status_code': 404,
                            'message': 'Picking not found',
                            'picking_id': picking_id
                        })
                        continue
                elif sales_order_id:
                    sale_order = request.env['sale.order'].sudo().browse(sales_order_id)
                    if not sale_order.exists():
                        results.append({
                            'status_code': 404,
                            'message': 'Sales order not found',
                            'sales_order_id': sales_order_id
                        })
                        continue

                    # Find the related stock picking (delivery order) that is NOT returned
                    picking = request.env['stock.picking'].sudo().search([
                        ('sale_id', '=', sale_order.id),
                        ('has_return', '=', False),
                        ('picking_type_id.code', '=', "outgoing")
                    ], limit=1)

                    if not picking:
                        results.append({
                            'status_code': 404,
                            'message': 'Delivery order not found for sales order',
                            'sales_order_id': sales_order_id
                        })
                        continue
                else:
                    results.append({
                        'status_code': 400,
                        'message': 'Either picking_id or sales_order_id must be provided'
                    })
                    continue

                # Update the delivery order with the provided info
                update_values = {}
                if awb is not None:
                    update_values['awb_number'] = awb
                if delivery_address is not None:
                    update_values['delivery_address'] = delivery_address
                if city is not None:
                    update_values['city'] = city
                if shipping_id is not None:
                    update_values['shipping_id'] = shipping_id
                if local_receive_date is not None:
                    update_values['receive_date'] = local_receive_date
                if shipping_seq_id is not None:
                    update_values['shipping_seq_id'] = shipping_seq_id
                if shipping_status is not None:
                    update_values['shipping_status'] = shipping_status
                if picking_at is not None:
                    update_values['delivery_date_smsa'] = picking_at

                # Update only if there are values to update
                if update_values:
                    picking.sudo().write(update_values)
                    results.append({
                        'status': 'success',
                        'message': 'Delivery information updated successfully',
                        'picking_id': picking.id,
                        'sales_order_id': picking.sale_id.id if picking.sale_id else None
                    })
                else:
                    results.append({
                        'status': 'success',
                        'message': 'No updates needed - empty update values',
                        'picking_id': picking.id,
                        'sales_order_id': picking.sale_id.id if picking.sale_id else None
                    })

            except Exception as e:
                _logger.error(f"An error occurred: {e}")
                results.append({
                    'status_code': 500,
                    'message': f'An error occurred while processing: {str(e)}',
                    'reference': sales_order_id or picking_id
                })

        return {
            'status_code': 200,
            'results': results
        }

    @http.route('/get_product_quantities', methods=["POST"], type="json", auth="none", csrf=False)
    @api_key_required
    def get_product_quantities(self, **kwargs):
        product_ids = kwargs.get('product_ids')  # Accept a list of product IDs
        warehouse_id = kwargs.get('warehouse_id')

        if not product_ids:
            return {'status_code': 400, 'message': 'product_ids are required'}

        Warehouse = request.env['stock.warehouse'].sudo()
        StockLocation = request.env['stock.location'].sudo()

        if warehouse_id:
            warehouses = Warehouse.browse(warehouse_id)
            if not warehouses.exists():
                return {'status_code': 404, 'message': 'Warehouse not found'}
        else:
            warehouses = Warehouse.search([])

        try:
            results = []
            # Get all vendor locations
            vendor_locations = StockLocation.search([('usage', '=', 'supplier')])

            for product_id in product_ids:
                product = request.env['product.product'].sudo().browse(product_id)
                if not product.exists():
                    results.append({
                        'product_id': product_id,
                        'status_code': 404,
                        'message': 'Product not found'
                    })
                    continue

                product_data = {
                    'product_id': product_id,
                    'product_name': product.name,
                    'warehouses_stock': []
                }

            # Regular warehouses stock
                for warehouse in warehouses:
                    context = {'warehouse': warehouse.id}
                    boms = request.env['mrp.bom'].sudo().search([
                        ('product_tmpl_id', '=', product.product_tmpl_id.id)
                ])

                    if boms:
                        min_qty_available = float('inf')
                        min_virtual_available = float('inf')
                        can_produce = True

                        for bom in boms:
                            for line in bom.bom_line_ids:
                                material = line.product_id
                                material_qty_available = material.with_context(context).qty_available
                                material_virtual_available = material.with_context(context).virtual_available

                                if material_virtual_available < line.product_qty:
                                    can_produce = False
                                    break

                                min_qty_available = min(min_qty_available, material_qty_available)
                                min_virtual_available = min(min_virtual_available, material_virtual_available)

                            if not can_produce:
                                break

                        if not can_produce:
                            min_qty_available = 0
                            min_virtual_available = 0

                        qty_available = min_qty_available
                        virtual_available = min_virtual_available
                    else:
                        qty_available = product.with_context(context).qty_available
                        virtual_available = product.with_context(context).virtual_available

                    product_data['warehouses_stock'].append({
                        'warehouse_id': warehouse.id,
                        'warehouse_name': warehouse.name,
                        'qty_available': qty_available,
                        'virtual_available': virtual_available
                    })

                # Vendor locations stock
                for vendor_loc in vendor_locations:
                    boms = request.env['mrp.bom'].sudo().search([
                        ('product_tmpl_id', '=', product.product_tmpl_id.id)
                    ])
                    if boms:
                        min_qty_available = float('inf')
                        min_virtual_available = float('inf')
                        can_produce = True

                        for bom in boms:
                            for line in bom.bom_line_ids:
                                material = line.product_id
                                material_qty = request.env['stock.quant']._get_available_quantity(
                                    material, vendor_loc
                                )
                                material_virtual = material.with_context(location=vendor_loc.id).virtual_available

                                if material_virtual < line.product_qty:
                                    can_produce = False
                                    break

                                min_qty_available = min(min_qty_available, material_qty)
                                min_virtual_available = min(min_virtual_available, material_virtual)

                            if not can_produce:
                                break

                        if not can_produce:
                            min_qty_available = 0
                            min_virtual_available = 0

                        qty_available = min_qty_available
                        virtual_available = min_virtual_available
                    else:
                        qty_available = request.env['stock.quant']._get_available_quantity(product, vendor_loc)
                        virtual_available = product.with_context(location=vendor_loc.id).virtual_available

                    product_data['warehouses_stock'].append({
                        'warehouse_id': vendor_loc.id,
                        'warehouse_name': vendor_loc.display_name,
                        'qty_available': qty_available,
                        'virtual_available': virtual_available
                    })

                results.append(product_data)

            return {
                'status_code': 200,
                'results': results
            }

        except Exception as e:
            _logger.error(f"Error in fetching product quantities: {e}")
            return {'status_code': 500, 'message': 'An error occurred while processing the request'}

    @http.route('/get_warehouses', methods=["POST"], type="json", auth="none", csrf=False)
    @api_key_required
    def get_warehouses(self, **kwargs):
        try:
            # Fetch all warehouses
            warehouses = request.env['stock.warehouse'].sudo().search([])

            # Prepare the result data
            warehouse_data = [{
                'warehouse_id': warehouse.id,
                'name': warehouse.name,
                'code': warehouse.code,
            } for warehouse in warehouses]

            return {
                'status_code': 200,
                'warehouses': warehouse_data
            }

        except Exception as e:
            _logger.error(f"Error in fetching warehouses: {e}")
            return {'status_code': 500, 'message': 'An error occurred while fetching warehouses'}

    @http.route('/get_boms', type='json', auth='none', methods=['POST'])
    @api_key_required
    def get_boms(self, **kwargs):
        try:
            # Extract product IDs from the payload
            product_ids = kwargs.get('product_ids', [])
            if not product_ids:
                return {'error': 'Product IDs not provided.'}

            # Fetch BOMs for the given product IDs
            products = request.env['product.product'].sudo().search([('id', 'in', product_ids)])
            product_tmpl_ids = products.mapped('product_tmpl_id').ids
            boms = request.env['mrp.bom'].sudo().search([('product_tmpl_id', 'in', product_tmpl_ids)])
            bom_data = []
            for bom in boms:
                # Use product_id if specified; otherwise, fallback to product_tmpl_id
                bom_product_id = bom.product_tmpl_id.product_variant_id.id
                bom_product_name = bom.product_tmpl_id.name

                bom_data.append({
                    'product_id': bom_product_id,
                    'product_name': bom_product_name,
                    'components': [
                        {
                            'component_id': line.product_id.id,
                            'component_name': line.product_id.name,
                            'quantity': line.product_qty,
                        }
                        for line in bom.bom_line_ids
                    ]
                })

            return bom_data
        except Exception as e:
            return {'error': str(e)}
