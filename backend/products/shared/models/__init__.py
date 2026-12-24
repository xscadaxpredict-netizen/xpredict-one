"""
THE SHARED TABLES (the owner, 2026-12-24): records two or more apps make with their own screens,
and which a company with only one of those apps still needs. What one app alone makes lives in
that app.
"""

from .amc_types import AmcPlanType, AmcPlanTypeClause, AmcPlanTypeDocument
from .banks import BankAccount, BankAccountManager, bank_accounts_at_q
from .customers import (
    ADDRESS_PARTS,
    GSTIN_TREATMENTS,
    Contact,
    Customer,
    CustomerType,
    GstTreatment,
    PaymentTerms,
)
from .files import RecordFile
from .items import (
    ITEM_UNITS,
    ItemType,
    ProductCatalog,
    ProductCatalogManager,
    item_fits,
    items_fitting_q,
)
from .purchase_orders import (
    DeliveryType,
    PurchaseOrder,
    PurchaseOrderHistory,
    PurchaseOrderItem,
    PurchaseOrderStatus,
)
from .sales_orders import (
    LIVE_ORDER_STATUSES,
    ORDER_MOVES,
    WON_ORDER_STATUSES,
    ConfirmedSite,
    QuoteType,
    SalesDocument,
    SalesOrder,
    SalesOrderItem,
    SalesOrderStatus,
    SalesStatusChange,
)
from .tax import TaxMode
from .vendors import (
    TERMS_DAYS,
    PaymentPriority,
    Vendor,
    VendorContact,
    VendorStatus,
    terms_for_days,
)

__all__ = [
    "ADDRESS_PARTS",
    "GSTIN_TREATMENTS",
    "ITEM_UNITS",
    "LIVE_ORDER_STATUSES",
    "ORDER_MOVES",
    "TERMS_DAYS",
    "WON_ORDER_STATUSES",
    "AmcPlanType",
    "AmcPlanTypeClause",
    "AmcPlanTypeDocument",
    "BankAccount",
    "BankAccountManager",
    "ConfirmedSite",
    "Contact",
    "Customer",
    "CustomerType",
    "DeliveryType",
    "GstTreatment",
    "ItemType",
    "PaymentPriority",
    "PaymentTerms",
    "ProductCatalog",
    "ProductCatalogManager",
    "PurchaseOrder",
    "PurchaseOrderHistory",
    "PurchaseOrderItem",
    "PurchaseOrderStatus",
    "QuoteType",
    "RecordFile",
    "SalesDocument",
    "SalesOrder",
    "SalesOrderItem",
    "SalesOrderStatus",
    "SalesStatusChange",
    "TaxMode",
    "Vendor",
    "VendorContact",
    "VendorStatus",
    "bank_accounts_at_q",
    "item_fits",
    "items_fitting_q",
    "terms_for_days",
]
