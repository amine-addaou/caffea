"""SQLAlchemy ORM models registry for Alembic discovery."""

from app.models.audit import AuditLog
from app.models.employees import (
    EmployeeInvitation,
    EmployeeProfile,
    EmployeeRemovalRecord,
    FileMetadata,
)
from app.models.identity import AuthToken, Session, User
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
    "EmployeeInvitation",
    "EmployeeProfile",
    "EmployeeRemovalRecord",
    "FileMetadata",
    "MembershipBranch",
    "Order",
    "OrderItem",
    "Organization",
    "OrganizationMembership",
    "Permission",
    "Product",
    "ProductCategory",
    "QRCode",
    "Reservation",
    "Role",
    "RolePermission",
    "Session",
    "User",
]
