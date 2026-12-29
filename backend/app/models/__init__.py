"""SQLAlchemy ORM models registry for Alembic discovery."""

from app.models.ai import (
    AIConversation,
    AIMessage,
    AIRequestReservation,
    AIToolExecution,
    AIUsageLedger,
)
from app.models.analytics import BusinessReport
from app.models.audit import AuditLog
from app.models.automation import (
    AutomationExecution,
    AutomationWorkflow,
    Notification,
    NotificationPreference,
)
from app.models.billing import BillingEvent, Subscription, SubscriptionEntitlement
from app.models.customers import (
    Customer,
    CustomerFeedback,
    LoyaltyTransaction,
    MarketingCampaign,
)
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
from app.models.vision import (
    CameraDevice,
    VisionAlertReview,
    VisionBridgePairing,
    VisionEvent,
    VisionLiveSignal,
)
from app.models.workforce_equipment import (
    AttendanceRecord,
    EquipmentAsset,
    MaintenanceRecord,
    ShiftHandover,
    WorkforceShift,
    WorkforceTask,
)

__all__ = [
    "AIConversation",
    "AIMessage",
    "AIRequestReservation",
    "AIToolExecution",
    "AIUsageLedger",
    "AttendanceRecord",
    "AuditLog",
    "AuthToken",
    "AutomationExecution",
    "AutomationWorkflow",
    "BillingEvent",
    "Branch",
    "BusinessReport",
    "CafeTable",
    "CameraDevice",
    "Customer",
    "CustomerFeedback",
    "Delivery",
    "EmployeeInvitation",
    "EmployeeProfile",
    "EmployeeRemovalRecord",
    "EquipmentAsset",
    "FileMetadata",
    "InventoryItem",
    "LoyaltyTransaction",
    "MaintenanceRecord",
    "MarketingCampaign",
    "MembershipBranch",
    "Notification",
    "NotificationPreference",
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
    "ShiftHandover",
    "StockMovement",
    "Subscription",
    "SubscriptionEntitlement",
    "Supplier",
    "SupplierCatalogueItem",
    "SupplierInvoice",
    "SupplierMessage",
    "SupplierPortalAccess",
    "User",
    "VisionAlertReview",
    "VisionBridgePairing",
    "VisionEvent",
    "VisionLiveSignal",
    "WorkforceShift",
    "WorkforceTask",
]
