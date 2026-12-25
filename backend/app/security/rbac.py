"""Granular permission catalog and default 9-role templates for AI CAFE INTELLIGENCE."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PermissionDef:
    code: str
    category: str
    description: str


PERMISSION_CATALOG: tuple[PermissionDef, ...] = (
    PermissionDef("org.read", "organization", "View organization profile and enabled modules"),
    PermissionDef(
        "org.settings.manage", "organization", "Update organization settings & onboarding"
    ),
    PermissionDef("billing.manage", "organization", "Manage subscription and billing settings"),
    PermissionDef("branches.read", "branches", "View branches within permitted scope"),
    PermissionDef("branches.manage", "branches", "Create and update branches"),
    PermissionDef("roles.read", "rbac", "Inspect organization roles and permissions"),
    PermissionDef("roles.manage", "rbac", "Customize role permissions within privilege ceiling"),
    PermissionDef("employees.read", "employees", "View employee profiles"),
    PermissionDef("employees.create", "employees", "Create employee profiles"),
    PermissionDef("employees.update", "employees", "Update employee profiles and schedules"),
    PermissionDef("employees.invite", "employees", "Send employee platform invitations"),
    PermissionDef("employees.suspend", "employees", "Suspend or reactivate employee access"),
    PermissionDef("employees.terminate", "employees", "Terminate employment status"),
    PermissionDef("employees.remove", "employees", "Remove employee with mandatory justification"),
    PermissionDef(
        "employees.removal_audit.read",
        "employees",
        "View confidential employee removal justification records",
    ),
    PermissionDef("products.read", "operations", "View product catalogue and menus"),
    PermissionDef("products.manage", "operations", "Create and update products and categories"),
    PermissionDef("menus.manage", "operations", "Configure and publish digital menus"),
    PermissionDef("orders.read", "operations", "View orders"),
    PermissionDef("orders.create", "operations", "Create orders"),
    PermissionDef("orders.update", "operations", "Update order fulfillment status"),
    PermissionDef("orders.refund", "operations", "Void or refund orders"),
    PermissionDef("tables.manage", "operations", "Manage floor plan and table statuses"),
    PermissionDef("reservations.manage", "operations", "Manage customer reservations and waitlist"),
    PermissionDef("inventory.read", "inventory", "View stock quantities and movements"),
    PermissionDef(
        "inventory.update", "inventory", "Record stock adjustments, transfers, and waste"
    ),
    PermissionDef("suppliers.manage", "procurement", "Manage suppliers and supplier catalogues"),
    PermissionDef("po.create", "procurement", "Draft purchase requests and purchase orders"),
    PermissionDef("po.approve", "procurement", "Approve financial purchase orders"),
    PermissionDef("workforce.manage", "workforce", "Manage shifts, tasks, and handovers"),
    PermissionDef("equipment.manage", "equipment", "Manage equipment registry and maintenance"),
    PermissionDef("reports.operational.read", "analytics", "View operational dashboards & reports"),
    PermissionDef("reports.financial.read", "analytics", "View financial summaries and margins"),
    PermissionDef("ai.assistant.use", "ai", "Use permission-scoped AI Owner Assistant"),
    PermissionDef("automation.manage", "automation", "Configure workflows and approve executions"),
    PermissionDef("vision.manage", "vision", "Configure optional edge vision module"),
    PermissionDef("audit_logs.read", "security", "Inspect organization security audit logs"),
)

ALL_PERMISSION_CODES: frozenset[str] = frozenset(p.code for p in PERMISSION_CATALOG)

ROLE_TEMPLATES: dict[str, dict[str, object]] = {
    "owner": {
        "name": "Owner",
        "description": "Full administrative authority across organization, branches, and billing.",
        "permissions": tuple(p.code for p in PERMISSION_CATALOG),
    },
    "general_manager": {
        "name": "General Manager",
        "description": "Oversees operations, staff, inventory, and multi-branch performance.",
        "permissions": (
            "org.read",
            "branches.read",
            "branches.manage",
            "roles.read",
            "employees.read",
            "employees.create",
            "employees.update",
            "employees.invite",
            "employees.suspend",
            "products.read",
            "products.manage",
            "menus.manage",
            "orders.read",
            "orders.create",
            "orders.update",
            "orders.refund",
            "tables.manage",
            "reservations.manage",
            "inventory.read",
            "inventory.update",
            "suppliers.manage",
            "po.create",
            "workforce.manage",
            "equipment.manage",
            "reports.operational.read",
            "ai.assistant.use",
        ),
    },
    "branch_manager": {
        "name": "Branch Manager",
        "description": "Manages daily operations, shifts, and stock for assigned branch(es).",
        "permissions": (
            "org.read",
            "branches.read",
            "employees.read",
            "employees.update",
            "products.read",
            "products.manage",
            "menus.manage",
            "orders.read",
            "orders.create",
            "orders.update",
            "tables.manage",
            "reservations.manage",
            "inventory.read",
            "inventory.update",
            "po.create",
            "workforce.manage",
            "equipment.manage",
            "reports.operational.read",
            "ai.assistant.use",
        ),
    },
    "accountant": {
        "name": "Accountant",
        "description": "Accesses financial reports, invoices, margins, and financial audit logs.",
        "permissions": (
            "org.read",
            "branches.read",
            "orders.read",
            "inventory.read",
            "reports.operational.read",
            "reports.financial.read",
            "ai.assistant.use",
            "audit_logs.read",
        ),
    },
    "inventory_manager": {
        "name": "Inventory Manager",
        "description": "Controls stock, waste tracking, suppliers, and purchase order drafts.",
        "permissions": (
            "org.read",
            "branches.read",
            "products.read",
            "inventory.read",
            "inventory.update",
            "suppliers.manage",
            "po.create",
            "equipment.manage",
            "reports.operational.read",
            "ai.assistant.use",
        ),
    },
    "cashier": {
        "name": "Cashier",
        "description": "Handles counter orders, table status updates, and reservations.",
        "permissions": (
            "org.read",
            "branches.read",
            "products.read",
            "orders.read",
            "orders.create",
            "orders.update",
            "tables.manage",
            "reservations.manage",
        ),
    },
    "barista": {
        "name": "Barista",
        "description": "Views incoming orders, updates preparation status, and checks stock.",
        "permissions": (
            "org.read",
            "branches.read",
            "products.read",
            "orders.read",
            "orders.update",
            "inventory.read",
        ),
    },
    "employee": {
        "name": "Employee",
        "description": "Basic staff member access to assigned tasks and schedule.",
        "permissions": (
            "org.read",
            "branches.read",
            "products.read",
        ),
    },
    "auditor": {
        "name": "Read-Only Auditor",
        "description": "Inspects operational, financial, and security audit records read-only.",
        "permissions": (
            "org.read",
            "branches.read",
            "roles.read",
            "employees.read",
            "products.read",
            "orders.read",
            "inventory.read",
            "reports.operational.read",
            "reports.financial.read",
            "audit_logs.read",
        ),
    },
}
