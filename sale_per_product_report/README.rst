

Odoo Sale Per Product Report with Excel Generation
======================
This module provides functionalities to generate a report on product sales within a date range


Credits
-------

Contacts
--------
Further information
===================
**Features**:

It includes:
Report Generation: Creates a report listing product names, quantities sold, revenue, VAT, discounts, and total sales for a specified date range.
Dynamic Product Handling: Handles both primary and variant products(taxable products), displaying sales data for each variant separately.
Excel Export: Generates an Excel report with formatted data for easy analysis.
Filter by start and end date.
Select specific products (optional).
Export report data to an Excel file.

**wizard.py**
This file defines the SalePerProductReportWizard class which handles report generation logic.

Key Points:

Filters sale order lines based on date range, order state, and product type (primary and variants).
Uses SQL queries with dynamic columns to efficiently retrieve and structure the data.
Returns the report data and dynamic column names for further processing.

**report_excel.py**
This file defines the SalePerProductExcel class which generates the Excel report.

Key Points:

Creates an Excel workbook and worksheet.
Defines formatting styles for headers, data, and totals.
Writes header row with product name, quantity, revenue, dynamic product columns (one for each variant), VAT, discount, and total.
Writes data rows for each report record.
Uses formulas to calculate total values for each column.


this module depend on two module :
so will add this in __mainfest__.py file
::
    'depends': ['sale_management', 'report_xlsx'],
**Usage**:

In Odoo, navigate to the desired menu option for accessing the report wizard.
Set the start and end date for the report period.
Optionally, select specific products to filter the results.
The report will display the sales data in a tabular format.
Click the "Export" to download the report as an Excel file.