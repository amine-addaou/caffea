"""Application guidance maintained by the server, independent of browser page content."""

import re

from app.schemas.phase8 import AILocale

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

_LATIN_DARIJA = re.compile(
    r"\b(?:ch?nahia|chnahiya|chnahi|chnou|chno|wach|kifach|ymknli|ymkenli|nl[9q]a|had)\b"
)
_STOCK = re.compile(r"\b(?:stock|inventory|inventaire|st[oou]+k|المخزون|الستوك)\b")
_WHERE = re.compile(r"\b(?:where|find|open|access|où|trouver|fin|فين|أين|اين)\b")
_OVERVIEW = re.compile(
    r"\b(?:explain this page|what is this page|expliquez? cette page|"
    r"(?:ch?nahia|chnahiya|chnahi|chnou|chno)\s+had\s+(?:la\s+)?page|"
    r"شرح ليا هاد الصفحة|اشرح هذه الصفحة)\b"
)

_STOCK_DIRECTIONS: dict[AILocale, str] = {
    "en": "In the workspace menu, open Stock & Suppliers. Your inventory is in the Stock tab.",
    "fr": "Dans le menu, ouvre Stocks et fournisseurs, puis l'onglet Stock.",
    "ar": "من قائمة مساحة العمل، افتح المخزون والموردين ثم تبويب المخزون.",
    "ary": "Sir l-menu dyal l-workspace, 7ell Stock & Suppliers, w ghadi tl9a stock f tab Stock.",
}
_MISSING_ANSWER: dict[AILocale, str] = {
    "en": "The page guide doesn't answer that question. For live figures, choose Café data.",
    "fr": "Le guide ne répond pas à cette question. Pour les chiffres, choisis Données du café.",
    "ar": "لا يتضمن دليل الصفحة إجابة عن هذا السؤال. للأرقام الحالية، اختر بيانات المقهى.",
    "ary": "Dalil dyal la page ma fihch jawab. Ila bghiti l-ar9am, khtar Café data.",
}


def page_help_facts(message: str, page: str, locale: AILocale) -> dict[str, str]:
    question = message.casefold()
    if _LATIN_DARIJA.search(question):
        locale = "ary"
    reference = PAGE_HELP[page]
    facts = {"page_help": reference, "page_help_fallback": _MISSING_ANSWER[locale]}
    if _STOCK.search(question) and _WHERE.search(question):
        facts["page_help_answer"] = _STOCK_DIRECTIONS[locale]
        facts["page_help_target"] = "/inventory"
    elif _OVERVIEW.search(question):
        facts["page_help_fallback"] = reference
        if page == "dashboard" and locale == "ary":
            facts["page_help_answer"] = (
                "Hadi Dashboard dyal l-café. Hna kat-chouf l-bi3, 7alat stock w tanbihat. "
                "Men l-menu t9der tmchi l Stock & Suppliers bach tchouf stock."
            )
    elif page == "inventory" and re.search(r"\b(?:invoice|facture)\b", question):
        facts["page_help_fallback"] = reference
    return facts
