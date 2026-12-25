"""Persian -> English UI translation for the web app.

Pages are rendered in Persian (the primary factory UI); when the user
switches to English, known UI strings are replaced and direction flips
to LTR. User-entered data (part names, descriptions) is left untouched.
"""

from __future__ import annotations

FA_TO_EN = {
    "کیفیت‌پرو": "KeyfiatPro",
    "داشبورد تضمین و کنترل کیفیت": "Industrial QA/QC Dashboard",
    "داشبورد": "Dashboard",
    "ثبت بازرسی": "Inspection Entry",
    "عدم انطباق‌ها (NCR)": "Nonconformances (NCR)",
    "توانایی فرآیند": "Process Capability",
    "کالیبراسیون": "Calibration",
    "ممیزی‌ها": "Audits",
    "مدیریت کاربران": "User Management",
    "خروج": "Log out",
    "ورود به": "Sign in to",
    "ورود": "Sign in",
    "نام کاربری": "Username",
    "رمز عبور": "Password",
    "نام کاربری یا رمز عبور نادرست است.": "Incorrect username or password.",
    "دسترسی ندارید": "Access denied",
    "نقش شما اجازه‌ی این کار را نمی‌دهد.":
        "Your role does not allow this action.",
    "پیدا نشد": "Not found",
    "صفحه پیدا نشد.": "Page not found.",
    "ثبت رکورد بازرسی": "Record an inspection",
    "رکورد بازرسی ثبت شد.": "Inspection record saved.",
    "تاریخ": "Date", "خط تولید": "Production line", "نام قطعه": "Part name",
    "شیفت": "Shift", "اپراتور": "Operator",
    "تعداد بازرسی‌شده": "Inspected", "تعداد معیوب": "Defective",
    "نوع عیب": "Defect type", "ثبت": "Save",
    "تزریق پلاستیک": "Injection Molding", "رنگ‌کاری": "Paint Shop",
    "قالب‌گیری بادی": "Blow Molding", "مونتاژ": "Assembly",
    "کسری تزریق": "Short Shot", "فرورفتگی": "Sink Mark",
    "ذره‌ی گردوغبار": "Dust Inclusion", "پلیسه‌ی اضافی": "Flash Excess",
    "آسیب خار": "Clip Damage", "پوست‌پرتقالی": "Orange Peel",
    "خراش": "Scratch",
    "مطلوب": "OK", "هشدار": "Warning", "بحرانی": "Critical",
    "باز": "Open", "در بررسی": "Under review",
    "اقدام اصلاحی در جریان": "CAPA in progress",
    "راستی‌آزمایی": "Verification", "بسته‌شده": "Closed",
    "جزئی": "Minor", "عمده": "Major", "بحرانی ": "Critical ",
    "ثبت عدم انطباق جدید": "New nonconformance",
    "تعداد درگیر": "Quantity affected", "شدت": "Severity",
    "مسئول": "Owner", "سررسید": "Due date", "توضیح": "Description",
    "ثبت NCR": "Create NCR", "شماره": "Number", "خط": "Line",
    "قطعه": "Part", "عیب": "Defect", "وضعیت": "Status",
    "هنوز عدم انطباقی ثبت نشده است.": "No nonconformances yet.",
    "سررسید گذشته": "Overdue",
    "مدیر سیستم": "System admin", "کارشناس کیفیت": "Quality engineer",
    "بازرس": "Inspector", "مشاهده‌گر": "Viewer",
    "کاربر جدید": "New user", "نقش": "Role", "فعال": "Active",
    "غیرفعال": "Inactive", "غیرفعال‌کردن": "Deactivate",
    "فعال‌کردن": "Activate", "ثبت نقش": "Set role",
    "رمز جدید": "New password", "تغییر رمز": "Reset password",
    "بازنشانی رمز": "Reset password", "ساختن کاربر": "Create user",
    "توانایی فرآیند (Cp/Cpk)": "Process Capability (Cp/Cpk)",
    "مشخصه": "Characteristic", "واحد": "Unit", "حد بالا": "Upper limit",
    "حد پایین": "Lower limit", "هدف": "Target",
    "تعریف مشخصه": "Define characteristic",
    "ثبت اندازه‌گیری‌ها": "Save measurements",
    "کالیبراسیون تجهیزات اندازه‌گیری": "Measuring Equipment Calibration",
    "تجهیز جدید": "New instrument", "کد تجهیز": "Instrument code",
    "نام تجهیز": "Instrument name", "محل استقرار": "Location",
    "دوره‌ی کالیبراسیون (ماه)": "Calibration interval (months)",
    "تاریخ آخرین کالیبراسیون": "Last calibration date",
    "ثبت تجهیز": "Add instrument", "ثبت کالیبراسیون": "Record calibration",
    "قبول": "Pass", "مردود": "Fail", "تنظیم و قبول": "Adjusted & pass",
    "برنامه‌ریزی ممیزی": "Plan audit", "عنوان ممیزی": "Audit title",
    "استاندارد": "Standard", "حوزه / فرآیند": "Area / process",
    "ممیز": "Auditor", "تاریخ برنامه": "Planned date",
    "افزودن یافته": "Add finding", "بند استاندارد": "Clause",
    "یافته": "Finding", "سررسید اقدام": "Action due date",
    "برنامه‌ریزی‌شده": "Planned", "در جریان": "In progress",
    "انجام‌شده": "Completed", "بستن": "Close",
    "خطا": "Error",
}


def translate_html(html_text, lang):
    if lang != "en":
        return html_text
    out = html_text
    for fa, en in sorted(FA_TO_EN.items(), key=lambda kv: -len(kv[0])):
        out = out.replace(fa, en)
    out = out.replace('lang="fa" dir="rtl"', 'lang="en" dir="ltr"')
    out = out.replace("text-align:right", "text-align:left")
    out = out.replace("margin-left:18px", "margin-right:18px")
    return out
