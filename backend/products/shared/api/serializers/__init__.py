"""
The shared records, as every app's endpoints send and take them.
"""

from .banks import BankAccountReadSerializer, BankAccountWriteSerializer, bank_details
from .common import ReasonSerializer
from .customers import (
    ADDRESS_BLOCK_PARTS,
    AddressBlockSerializer,
    ContactPersonWriteSerializer,
    ContactSerializer,
    CustomerRecordSerializer,
    CustomerSerializer,
    CustomerWriteSerializer,
    validated_gstin,
)
from .items import (
    ItemReadSerializer,
    ItemStatusSerializer,
    ItemWriteSerializer,
    ProductPresetReadSerializer,
)
from .purchase_orders import (
    CancelPurchaseOrderSerializer,
    PurchaseOrderAttachmentSerializer,
    PurchaseOrderHistorySerializer,
    PurchaseOrderItemReadSerializer,
    PurchaseOrderItemWriteSerializer,
    PurchaseOrderReadSerializer,
    PurchaseOrderReceiveLineSerializer,
    PurchaseOrderWriteSerializer,
)
from .vendors import (
    VendorContactSerializer,
    VendorContactWriteSerializer,
    VendorReadSerializer,
    VendorStatusSerializer,
    VendorWriteSerializer,
)

__all__ = [
    "ADDRESS_BLOCK_PARTS",
    "AddressBlockSerializer",
    "BankAccountReadSerializer",
    "BankAccountWriteSerializer",
    "CancelPurchaseOrderSerializer",
    "ContactPersonWriteSerializer",
    "ContactSerializer",
    "CustomerRecordSerializer",
    "CustomerSerializer",
    "CustomerWriteSerializer",
    "ItemReadSerializer",
    "ItemStatusSerializer",
    "ItemWriteSerializer",
    "ProductPresetReadSerializer",
    "PurchaseOrderAttachmentSerializer",
    "PurchaseOrderHistorySerializer",
    "PurchaseOrderItemReadSerializer",
    "PurchaseOrderItemWriteSerializer",
    "PurchaseOrderReadSerializer",
    "PurchaseOrderReceiveLineSerializer",
    "PurchaseOrderWriteSerializer",
    "ReasonSerializer",
    "VendorContactSerializer",
    "VendorContactWriteSerializer",
    "VendorReadSerializer",
    "VendorStatusSerializer",
    "VendorWriteSerializer",
    "bank_details",
    "validated_gstin",
]
