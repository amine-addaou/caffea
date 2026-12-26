"""SQLAlchemy ORM models registry for Alembic discovery."""

from app.models.audit import AuditLog
from app.models.employees import (
    EmployeeInvitation,
    EmployeeProfile,
    EmployeeRemovalRecord,
    FileMetadata,
)
from app.models.identity import AuthToken, Session, User
from app.models.inventory import (
    Delivery,
    InventoryItem,
    PurchaseOrder,
    PurchaseOrderItem,
    StockMovement,
    Supplier,
    SupplierCatalogueItem,
    SupplierInvoice,
    SupplierMessage,
    SupplierPortalAccess,
)
from app.models.operations import (
    CafeTable,
    Order,
    OrderItem,
    Product,
    ProductCategory,
    QRCode,
    Reservation,
)
from app.models.tenant import (
    Branch,
    MembershipBranch,
    Organization,
    OrganizationMembership,
    Permission,
    Role,
    RolePermission,
)

__all__ = [
    "AuditLog",
    "AuthToken",
    "Branch",
    "CafeTable",
    "Delivery",
    "EmployeeInvitation",
    "EmployeeProfile",
    "EmployeeRemovalRecord",
    "FileMetadata",
    "InventoryItem",
    "MembershipBranch",
    "Order",
    "OrderItem",
    "Organization",
    "OrganizationMembership",
    "Permission",
    "Product",
    "ProductCategory",
    "PurchaseOrder",
    "PurchaseOrderItem",
    "QRCode",
    "Reservation",
    "Role",
    "RolePermission",
    "Session",
    "StockMovement",
    "Supplier",
    "SupplierCatalogueItem",
    "SupplierInvoice",
    "SupplierMessage",
    "SupplierPortalAccess",
    "User",
]
