"""
THE RECORDS SEVERAL APPS SHARE (the owner, 2026-12-24): customers, vendors, items, our bank
accounts, sales orders, purchase orders, AMC types.

A TABLE IS HERE when two or more apps have their own screen that makes it, and a company with
only one of those apps still needs it. What one app alone makes lives in that app; when another
app needs it done, it asks (Accounts' bill has Inventory bring the goods in).

Each subject has one file in `models/`, `services/` (every write) and `selectors/` (every read).
Each app has its OWN views over them, never another app's.
"""
