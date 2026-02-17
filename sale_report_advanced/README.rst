

Odoo Sale Report Advanced(profit product) with /pdf View and Excel Export
======================
This module provides functionalities for generating a comprehensive sales report with product details

Credits
-------

Contacts
--------
Further information
===================
**Features**:

Report Generation: Creates a report encompassing product names, total quantities sold, costs, prices, and profit margins within a specified date range.
Filtering: Allows filtering by date range and company (optional).
Excel Export: Generates an Excel report for further analysis and sharing.
pdf Export: Generates an pdf report for further analysis and sharing.
Report View: Provides a user-friendly HTML template for previewing the report before printing.

**Installation**:

Save the provided code snippets for the following classes into separate Python files within your Odoo addons directory:

**sale_report_advance.py** in wizard directory
This file defines the SaleReportAdvance class which handles report generation logic and data retrieval.

**sale_report_advance.py** in report directory
This file defines the SalePerProductExcel class, responsible for generating the Excel report.

**sale_profit_templates.xml** in report directory
This file defines the HTML template for displaying the report data before printing as pdf or excel.

**Usage**:

Filter by start and end date (optional).
Optionally filter by company.
View detailed breakdown of sales per product (quantity, cost, price, profit) in an HTML report.
Export report data to an Excel file.
Export report data to an pdf file.

**How it works**:

The SaleReportAdvance class retrieves and prepares the report data.
The report action in the wizard calls the HTML template with the retrieved data.
The template iterates through each product in the data and displays its details in a table.
The user can review the report before exporting it to Excel for further analysis or printing.