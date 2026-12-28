"""Application guidance maintained by the server, independent of browser page content."""

import re

PAGE_HELP: dict[str, str] = {
    "dashboard": (
        "Dashboard shows café indicators and alerts. Use the workspace navigation to open the "
        "relevant module. Ask café-data questions to inspect current figures with your "
        "permissions."
    ),
    "analytics": (
        "Analytics shows sales and financial reports. Select the reporting period and "
        "available branch filters before reading totals. Financial figures require financial "
        "reporting permission."
    ),
    "inventory": (
        "Inventory contains stock, suppliers and purchase orders. Draft receipt from invoice "
        "accepts a supplier invoice for Gemini extraction. Review the extracted supplier, "
        "items and quantities. Extraction alone does not receive goods. Receiving stock "
        "requires a separate human confirmation. Purchase orders require Owner approval "
        "before reaching suppliers."
    ),
    "operations": (
        "Operations contains café orders, tables and reservations. Review an order or "
        "reservation in its section before changing its status. This chat can explain the "
        "workflow and query supported summaries."
    ),
    "workforce": (
        "Workforce contains shifts, tasks and handovers. Review the corresponding section to "
        "find schedules and open tasks. Workforce summaries require organization read "
        "permission."
    ),
    "employees": (
        "Employees contains staff and access management. Review roles and permissions "
        "carefully before inviting or updating a member. Employee deletion requires the "
        "application's explicit approval workflow."
    ),
    "equipment": (
        "Equipment contains maintenance and incidents. Review an equipment record and its "
        "maintenance history. Ask a café-data question to inspect supported maintenance "
        "summaries."
    ),
    "customers": (
        "Customers contains loyalty, reviews and campaigns. Review customer consent before "
        "preparing campaigns. Review and approve response drafts in the application."
    ),
    "automations": (
        "Automations contains rules, scheduled work and failure recovery. Review a rule's "
        "conditions, schedule and execution history before editing or retrying it."
    ),
    "billing": (
        "Billing shows your plan and subscription usage. Assistant requests are subject to "
        "your plan's quota. Review the current plan and usage before changing your "
        "subscription."
    ),
    "profile": (
        "Profile contains account settings. Review your language and account details in the "
        "relevant settings section."
    ),
    "vision": (
        "Vision contains camera configuration and aggregate observations. Review camera "
        "connectivity and privacy settings in the application. This chat does not view live "
        "video."
    ),
    "supplier-portal": (
        "Supplier portal contains supplier-scoped purchasing information. Use your authorized "
        "supplier account to review the orders and messages available to you."
    ),
    "assistant": (
        "Assistant supports café questions in French, English, Arabic and Darija. Select a "
        "reporting period and optional agent. Replies use permission-scoped read-only tools. "
        "Forecasting requires completed sales history and shows historical planning ranges."
    ),
    "onboarding": (
        "Onboarding guides café setup. Complete the required organization and branch "
        "information shown on the current form."
    ),
}

HELP_INSTRUCTION = (
    "Answer the specific question using only the supplied page_help reference. "
    "Understand Moroccan Darija written in Latin letters and numbers as well as Arabic script. "
    "Use the language of the question when clear, otherwise use the requested locale. "
    "If the reference does not answer the question, say so instead of summarizing the page. "
    "Never claim to see form values, inspect an uploaded file, or execute an action. "
    "Direct the user to Café data mode for live business questions."
)

_STOCK = re.compile(r"\b(?:stock|inventory|inventaire|st[oou]+k|المخزون|الستوك)\b")
_WHERE = re.compile(r"\b(?:where|find|open|access|où|trouver|fin|فين|أين|اين)\b")


def page_help_facts(message: str, page: str) -> dict[str, str]:
    question = message.casefold()
    facts = {"page_help": PAGE_HELP[page]}
    if _STOCK.search(question) and _WHERE.search(question):
        facts["page_help"] += (
            " The workspace menu entry for inventory is Stock & Suppliers. "
            "The Stock tab lists inventory, and the application can display an Inventory link."
        )
        facts["page_help_target"] = "/inventory"
    return facts
