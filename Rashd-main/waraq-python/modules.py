"""تعريف الأقسام. لإضافة حقل: أضفه هنا وأضف عموده في database.sql.
الحقل: (الاسم، العنوان، النوع[، الخيارات]) والنجمة تعني حقلًا إلزاميًا."""


def M(title, one, icon, fields, cols):
    return dict(title=title, one=one, icon=icon, fields=[F(*f) for f in fields], cols=cols.split())


def F(name, label, kind="text", options=None):
    return dict(name=name, label=label.rstrip("*"), required=label.endswith("*"), kind=kind, options=options)


PROJECT = ("project_id", "المشروع*", "ref", "projects")
SUPPLIER = ("supplier_id", "المورد", "ref", "suppliers")
NOTES = ("notes", "ملاحظات", "area")
MODULES = {
    "projects": M("المشاريع", "مشروع", "🏗", [
        ("name", "اسم المشروع*"), ("client_id", "العميل*", "ref", "clients"), ("location", "الموقع"),
        ("status", "الحالة*", "sel", ["قيد التخطيط", "جارٍ", "متوقف", "مكتمل"]),
        ("contract_value", "قيمة العقد*", "money"), ("budget", "الميزانية التقديرية*", "money"),
        ("progress", "الإنجاز % (يُحسب من المراحل إن وُجدت)", "pct"),
        ("start_date", "تاريخ البدء", "date"), ("end_date", "تاريخ التسليم", "date"), NOTES],
        "name client_id status contract_value progress end_date"),
    "phases": M("مراحل التنفيذ", "مرحلة", "📐", [
        PROJECT, ("name", "اسم المرحلة*"), ("progress", "الإنجاز %*", "pct"),
        ("due_date", "موعد الانتهاء", "date"), NOTES], "name project_id progress due_date"),
    "clients": M("العملاء", "عميل", "👤", [
        ("name", "الاسم*"), ("phone", "الهاتف"), ("email", "البريد"), ("address", "العنوان"), NOTES],
        "name phone email address"),
    "staff": M("المهندسون والعمال", "موظف", "👷", [
        ("name", "الاسم*"), ("role", "الصفة*", "sel", ["مهندس", "مشرف", "عامل"]), ("phone", "الهاتف"),
        ("daily_wage", "الأجر اليومي", "money"), ("project_id", "المشروع الحالي", "ref", "projects"), NOTES],
        "name role phone daily_wage project_id"),
    "suppliers": M("الموردون", "مورد", "🚚", [
        ("name", "الاسم*"), ("phone", "الهاتف"), ("category", "مجال التوريد"), NOTES], "name phone category"),
    "materials": M("المواد والمعدات", "صنف", "🧱", [
        ("name", "الصنف*"), ("kind", "النوع*", "sel", ["مادة", "معدة"]), ("quantity", "الكمية*", "money"),
        ("unit", "الوحدة*"), SUPPLIER, ("project_id", "المشروع", "ref", "projects"), NOTES],
        "name kind quantity unit project_id"),
    "purchases": M("المشتريات", "عملية شراء", "🛒", [
        PROJECT, SUPPLIER, ("name", "البيان*"), ("amount", "المبلغ الإجمالي*", "money"),
        ("date", "التاريخ*", "date"), NOTES], "name project_id supplier_id amount date"),
    "expenses": M("المصاريف", "مصروف", "💸", [
        PROJECT, ("name", "البيان*"), ("category", "البند*", "sel", ["أجور", "نقل", "معدات", "رسوم", "أخرى"]),
        ("amount", "المبلغ*", "money"), ("date", "التاريخ*", "date"), NOTES],
        "name project_id category amount date"),
    "payments": M("الدفعات والمستحقات", "دفعة", "💰", [
        PROJECT, ("direction", "الاتجاه*", "sel", ["وارد من العميل", "صادر للمورد"]), SUPPLIER,
        ("amount", "المبلغ*", "money"), ("status", "الحالة*", "sel", ["مستحقة", "مدفوعة"]),
        ("date", "تاريخ الدفع أو الاستحقاق*", "date"), NOTES], "project_id direction amount status date"),
    "contracts": M("العقود", "عقد", "📜", [
        PROJECT, ("name", "عنوان العقد*"), ("party", "الطرف الثاني*"), ("amount", "القيمة*", "money"),
        ("date", "تاريخ التوقيع*", "date"), NOTES], "name party project_id amount date"),
    "logs": M("اليوميات", "يومية", "📝", [
        PROJECT, ("date", "التاريخ*", "date"), ("name", "الأعمال المنفذة*"), ("workers", "عدد العمال", "int"), NOTES],
        "date project_id name workers"),
    "quotes": M("عروض الأسعار", "عرض سعر", "🧾", [
        PROJECT, ("name", "المتعهد*"), ("amount", "قيمة العرض*", "money"),
        ("status", "الحالة*", "sel", ["قيد الانتظار", "مقبول", "مرفوض"]), NOTES],
        "project_id name amount status"),
    "offers": M("مواد وأسعار الموردين", "مادة معروضة", "🏷", [
        ("supplier_id", "المورد*", "ref", "suppliers"), ("name", "المادة*"), ("price", "سعر الوحدة*", "money"),
        ("unit", "الوحدة*"), NOTES], "name supplier_id price unit"),
    "purchase_orders": M("طلبات الشراء", "طلب شراء", "📦", [
        ("supplier_id", "المورد*", "ref", "suppliers"), PROJECT, ("name", "المطلوب*"), ("quantity", "الكمية*", "money"),
        ("date", "تاريخ الطلب*", "date"), ("status", "الحالة*", "sel", ["جديد", "مقبول", "مرفوض", "تم التسليم"]), NOTES],
        "name supplier_id project_id quantity status date"),
    "documents": M("المستندات والصور", "مستند", "🗂", [
        PROJECT, ("name", "عنوان المستند*"), ("file", "الملف (صورة، PDF، Word، Excel، DWG) حتى 10MB*", "file"), NOTES],
        "name project_id file"),
}
