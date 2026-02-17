

Odoo API Module for E-commerce and Payment Integration
======================
This module provides functionalities for creating sale orders,invoice, listing products, and processing payments in Odoo through a secure API.

Configuration
=============
Save the provided code snippets into two separate Python files within your Odoo addons directory:
odoo_api.py (contains OdooApi class)
api_key_required.py (contains api_key_required decorator)
Install the requests library (pip install requests).
Configure your Odoo instance:
Create API keys for authorized users in Odoo.
Set up product categories, taxes, and payment methods (Cash for now, adjust for others).
Restart your Odoo server.

Authentication
-------
The API utilizes an API key for authorization.

Credits
-------

Contacts
--------
Further information
===================
**Features**:

Create Sale Order: Creates a sale order with product information, customer details, and taxes.
Payment Processing: Creates a payment record linked to the sale order based on the chosen payment method (currently supports generic Cash payment, comment out for other payment methods).
Automatic Invoice Creation: Creates an invoice for the sale order after confirmation.
List Products: Retrieves a list of available products with details like name, quantity, price, and tax.

**Installation**:

Save the provided code snippets for the following classes into separate Python files within your Odoo addons directory:

Endpoints
===================

/create_sale_order (POST): Creates a sale order. Requires product data, customer information, and an API key in the authorization header. Returns a JSON response with details of the created sale order and invoice.
::
    curl --location 'https://your-odoo-instance.com/create_sale_order' \
    --header 'Authorization: 41ad71595f63676ccd27805bbcd1cc2cf1b214b9' \
    --header 'Content-Type: application/json' \
    --header 'Cookie: session_id=3cdaf486d7d2315f2f9bbedc82c5199be5e32a22' \
    --data-raw '{
        "params": {
            "product_ids": [
                {
                    "id": 69,
                    "reference": "",
                    "price_exclude_vat": 1261.4,
                    "vat_type": "percentage",
                    "vat_value": 0,
                    "vat_calc": 0,
                    "price_include_vat": 1261.4
                },
                {
                    "id": 93,
                    "quantity": 1,
                    "reference": "tamara_700",
                    "price_exclude_vat": 120,
                    "vat_type": "percentage",
                    "vat_value": 15,
                    "vat_calc": 18,
                    "price_include_vat": 138
                },
                {
                    "id": 94,
                    "quantity": 1,
                    "reference": "premium_700",
                    "price_exclude_vat": 207.48,
                    "vat_type": "percentage",
                    "vat_value": 15,
                    "vat_calc": 31.12,
                    "price_include_vat": 238.6
                },
                {
                    "id": 95,
                    "quantity": 1,
                    "reference": "discount_007",
                    "price_exclude_vat": -207.48,
                    "vat_type": "percentage",
                    "vat_value": 15,
                    "vat_calc": 31.12,
                    "price_include_vat": 238.6
                },
                {
                    "id": 92,
                    "quantity": 1,
                    "reference": "Delivery_007",
                    "price_exclude_vat": 45,
                    "vat_type": "percentage",
                    "vat_value": 15,
                    "vat_calc": 6.75,
                    "price_include_vat": 51.75
                }
            ],
            "partner_info": {
                "partner_name": "Sara",
                "mobile": "96312341",
                "email": "sarah@sanaa.com",
                "city": "Jeddah"
            },
            "total_exclude_vat": 1426.4,
            "total_include_vat": 1451.15,
            "total_vat": 24.75
        }
    }'

/list-products (POST): Retrieves a list of products. Requires an API key in the authorization header. Returns a JSON response containing product details.
::
        curl --location 'https://your-odoo-instance.com/list-products' \
    --header 'Authorization: 41ad71595f63676ccd27805bbcd1cc2cf1b214b9' \
    --header 'Content-Type: application/json' \
    --header 'Cookie: session_id=3cdaf486d7d2315f2f9bbedc82c5199be5e32a22' \
    --data '{    "params":{"product_id":null}
    }'
the response will be like :
::
    {
    "jsonrpc": "2.0",
    "id": null,
    "result": [
        {
            "id": "92",
            "name": "Standard delivery",
            "qty_available": "0.0",
            "virtual_available": "0.0",
            "internal_reference": "Delivery_007",
            "dose": false,
            "usage": false,
            "unit_pack": false,
            "unit_name": false,
            "dosage_month": false,
            "brand_name": "Delivery_007",
            "is_default_dose": false,
            "unit_price": 0.0,
            "tax": "15%",
            "premium_cost": 0.0,
            "total_price": 0.0,
            "description": false,
            "actual_dose": false,
            "category": "Deliveries",
            "category_id": 15,
            "image_url": false,
            "is_primary": false,
            "purchase_ok": false,
            "sale_ok": false,
            "price_without_tax": "0.0",
            "price_with_tax": "0.0"
        },
        {
            "id": "88",
            "name": "Tips",
            "qty_available": "0.0",
            "virtual_available": "0.0",
            "internal_reference": "TIPS",
            "dose": false,
            "usage": false,
            "unit_pack": false,
            "unit_name": false,
            "dosage_month": false,
            "brand_name": "TIPS",
            "is_default_dose": false,
            "unit_price": 0.0,
            "tax": "15%",
            "premium_cost": 0.0,
            "total_price": 0.0,
            "description": false,
            "actual_dose": false,
            "category": "All",
            "category_id": 1,
            "image_url": false,
            "is_primary": true,
            "purchase_ok": true,
            "sale_ok": true,
            "price_without_tax": "1.0",
            "price_with_tax": "1.0"
        }]
**Usage**:

Obtain an API key from your Odoo administrator.
Use the API with tools like Postman or integrate it into your e-commerce platform.