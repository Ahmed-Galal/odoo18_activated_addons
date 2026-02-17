

Trigger stock and product changing(info or add new product)
======================
This module allows you to automatically send webhooks for various inventory and manufacturing events in Odoo.
Configuration
=============
Save the provided code snippets for the following classes into separate Python files within your Odoo addons directory:
TriggerProduction
StockQuant
Product
trigger_stock
Install the requests library using pip install requests.
Restart your Odoo server.


Credits
-------

Contacts
--------
Further information
===================
**Features**:

Manufacturing Order Confirmation: When a manufacturing order is confirmed, a webhook is sent containing details like the manufactured product, operation type ("manufacturing"), and Bill of Materials (BOM) data.
Stock Update: When the inventory quantity of a product is updated, a webhook is triggered with the product name, ID, and new quantity.
Product Creation and Update: Creating a new product sends a webhook, and updating a product sends a webhook with a list of updated fields.
Delivery Validation: Validating a delivery order triggers a webhook containing a list of delivered products.

**Installation**:

Save the provided code snippets for the following classes into separate Python files within your Odoo addons directory:

**1-TriggerProduction**

the response will be like
::
    {
      "product_name": "Mounjaro 10 mg, prefilled pen, 4 pcs",
      "product_id": [
        12
      ],
      "operation": "manufacturing",
      "bom_data": [
        {
          "product_id": 56,
          "product_name": "test",
          "product_qty": 1
        },
        {
          "product_id": 95,
          "product_name": "Simple Pen",
          "product_qty": 1
        }
      ]
    }

**2-StockQuant**

the response will be
::
    {
      "product_name": "Mounjaro 10 mg, prefilled pen, 4 pcs",
      "product_id": 65,
      "quantity": -7
    }

**3-Product**
the response will be like
::
    {
      "product_name": "test",
      "product_id": 89,
      "updated_fields": [
        "taxes_id"
      ]
    }

**4-trigger_stock**
the response will be like
::
    {
      "delivered_receipt_products": [
        {
          "product_id": 69,
          "product_name": "Mounjaro 10 mg, prefilled pen, 4 pcs"
        }
      ]
    }

Install the requests library using pip install requests.
Restart your Odoo server.
Configuration:

Replace the placeholder URL (https://webhook.site/your-actual-webhook-url) in each send_webhook_request method with your actual webhook endpoint.

**Usage**:

The functionalities work automatically based on the Odoo events they are hooked into. No additional manual intervention is needed.