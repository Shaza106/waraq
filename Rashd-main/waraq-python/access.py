"""الأدوار والصلاحيات. تعدَّل صلاحيات كل دور الافتراضية من DEFAULTS."""
from modules import MODULES

ROLES = {"owner": "مالك الشركة", "manager": "مدير المشروع", "accountant": "المحاسب", "employee": "الموظف",
         "contractor": "المتعهد", "client": "العميل", "supplier": "المورد"}
ACTIONS = {"view": "عرض", "add": "إضافة", "edit": "تعديل", "delete": "حذف"}
EXTERNAL = ("contractor", "client", "supplier")
FULL = " ".join(ACTIONS)


def grant(modules, actions=FULL):
    return {f"{m}.{a}" for m in modules.split() for a in actions.split()}


ALL = grant(" ".join(MODULES)) | {"reports.view"}
DEFAULTS = {
    "owner": ALL,
    "manager": grant("projects phases logs documents staff materials purchases purchase_orders")
    | grant("quotes", "view edit") | grant("clients suppliers offers", "view"),
    "accountant": grant("payments expenses contracts") | grant("projects clients suppliers purchases", "view")
    | {"reports.view"},
    "employee": set(),
    "contractor": grant("quotes") | grant("projects phases logs documents", "view"),
    "client": grant("projects") | grant("quotes", "view edit") | grant("documents", "view add")
    | grant("phases logs payments contracts", "view"),
    "supplier": grant("offers") | grant("purchase_orders", "view edit"),
}


def permissions(role, custom):
    """custom=None يعني صلاحيات الدور. الأدوار الخارجية لا تتجاوز حد دورها."""
    if role == "owner" or custom is None:
        return DEFAULTS[role]
    return set(custom.split()) & (DEFAULTS[role] if role in EXTERNAL else ALL)


def scope(user, key):
    """شرط SQL يحصر الدور الخارجي في سجلاته فقط."""
    role = user["role"]
    if role not in EXTERNAL:
        return "1=1", ()
    if role == "supplier":
        return ("supplier_id=%s", (user["supplier_id"],)) if key in ("offers", "purchase_orders") else ("1=0", ())
    if role == "client":
        mine, args = "SELECT id FROM projects WHERE client_id=%s", (user["client_id"],)
        if key == "projects":
            return "client_id=%s", args
        if key == "clients":
            return "id=%s", args
        if key == "payments":
            return f"project_id IN ({mine}) AND direction='وارد من العميل'", args
        if key in ("phases", "logs", "documents", "contracts", "quotes"):
            return f"project_id IN ({mine})", args
        return "1=0", ()
    won, args = "SELECT project_id FROM quotes WHERE contractor_id=%s AND status='مقبول'", (user["id"],)
    if key == "projects":
        return f"(status='قيد التخطيط' OR id IN ({won}))", args
    if key == "quotes":
        return "contractor_id=%s", args
    if key in ("phases", "logs", "documents"):
        return f"project_id IN ({won})", args
    return "1=0", ()


# حقول لا يراها الدور إطلاقًا.
HIDDEN = {("contractor", "projects"): {"client_id", "contract_value", "budget"},
          ("client", "projects"): {"budget"}}
# حقول يراها ولا يغيّرها.
LOCKED = {("contractor", "quotes"): {"name", "status"},
          ("client", "projects"): {"client_id", "status", "contract_value", "progress"},
          ("supplier", "offers"): {"supplier_id"}}
# الحقول الوحيدة التي يغيّرها عند التعديل.
ONLY = {("client", "quotes"): {"status"}, ("supplier", "purchase_orders"): {"status"}}
