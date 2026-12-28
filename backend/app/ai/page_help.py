"""Application guidance maintained by the server, independent of browser page content."""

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
    "Explain the current application page using only the supplied page_help reference. "
    "Answer in the requested language. If the reference does not cover the question, say so. "
    "Never claim to see form values, inspect an uploaded file, or execute an action. "
    "Direct the user to Café data mode for live business questions."
)
