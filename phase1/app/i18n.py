"""All UI text in English and Hebrew. Extracted values are never translated."""
from app.hebrew import HEBREW_KEYS

LANGUAGES = {"en": "English", "he": "עברית"}

TEXT = {
    "en": {
        "title": "National Insurance Work Injury Form Reader",
        "intro": "Turn a scanned **National Insurance Institute** form BL/283 (request for medical treatment for a "
                 "self-employed work injury) into structured JSON. Forms filled in **Hebrew or English** are "
                 "supported. Every result is checked automatically, and doubtful values are flagged for review.",
        "choose": "1. Choose a form", "upload": "Upload a PDF or image", "upload_button": "Choose file",
        "upload_hint": "PDF, JPG or PNG, up to 20 MB", "sample": "Or try a sample",
        "sample_placeholder": "Select a sample", "how": "How it works",
        "how_steps": "1. **OCR** with Azure Document Intelligence\n2. **Extraction** with Azure OpenAI\n"
                     "3. **Zoomed re-read** of phone numbers and signature\n"
                     "4. **Validation** of formats, dates, ID check digit and completeness",
        "privacy": "The document is sent to your Azure services for processing. The app does not save uploaded "
                   "files, and logs hold no extracted values.",
        "start": "Upload a form or pick a sample in the side panel to start.",
        "document": "Document", "results": "Results", "extract": "Extract fields",
        "press": "Press **Extract fields** to process this document.",
        "processing": "Processing the form...", "done": "Done",
        "step_ocr": "Reading the document with Azure Document Intelligence",
        "step_extract": "Extracting the fields with Azure OpenAI",
        "step_zoom": "Re-reading phone numbers and signature from enlarged crops",
        "step_validate": "Validating the result",
        "has_errors": "{errors} error(s) and {warnings} warning(s). Review the flagged fields before using the data.",
        "has_warnings": "No errors, {warnings} warning(s) to check.", "clean": "No validation issues found.",
        "completeness": "Completeness", "completeness_help": "Share of normally required fields that are filled",
        "grounded": "Found in OCR text",
        "grounded_help": "Share of text, number and date values that appear in the OCR output. "
                         "This is not a measure of accuracy.",
        "time": "Processing time", "seconds": "{n} s", "na": "n/a",
        "tab_fields": "📋 Fields", "tab_json": "{ } JSON", "tab_validation": "✅ Validation", "tab_ocr": "🔎 OCR text",
        "click_row": "Select a row (checkbox on its edge) to highlight the field on the document.",
        "selected": "Selected field", "no_location": "The position of this field could not be determined.",
        "field": "Field", "value": "Value", "status": "Status", "note": "Note",
        "severity": "Severity", "message": "Message",
        "ok": "🟢 OK", "empty": "— Empty", "error": "🔴 Error", "warning": "🟠 Check", "missing": "⚪ Missing",
        "hebrew_keys": "Hebrew field names", "download": "Download JSON", "no_issues": "No issues found",
        "full_report": "Full validation report", "whole_document": "Whole document",
        "failed": "Extraction failed. See logs/app.log for details.",
        "bad_file": "This file could not be opened. Please upload a valid PDF or image.",
        "config_error": "The app is not configured: {detail}",
    },
    "he": {
        "title": "קורא טפסי פגיעה בעבודה של המוסד לביטוח לאומי",
        "intro": "המערכת הופכת טופס סרוק **בל/283** של המוסד לביטוח לאומי (בקשה למתן טיפול רפואי לנפגע עבודה "
                 "עצמאי) ל־JSON מובנה. ניתן לעבד טפסים שמולאו **בעברית או באנגלית**. כל תוצאה נבדקת אוטומטית, "
                 "וערכים מפוקפקים מסומנים לבדיקה.",
        "choose": "1. בחירת טופס", "upload": "העלאת קובץ PDF או תמונה", "upload_button": "בחירת קובץ",
        "upload_hint": "PDF, JPG או PNG, עד 20 מ\"ב", "sample": "או נסו קובץ לדוגמה",
        "sample_placeholder": "בחרו דוגמה", "how": "איך זה עובד",
        "how_steps": "1. **זיהוי תווים (OCR)** באמצעות Azure Document Intelligence\n"
                     "2. **חילוץ השדות** באמצעות Azure OpenAI\n3. **קריאה מוגדלת** של מספרי הטלפון והחתימה\n"
                     "4. **אימות** של תבניות, תאריכים, ספרת ביקורת בתעודת הזהות ושלמות הנתונים",
        "privacy": "המסמך נשלח לשירותי Azure שלכם לצורך עיבוד. האפליקציה אינה שומרת קבצים שהועלו, "
                   "והלוגים אינם כוללים ערכים שחולצו.",
        "start": "כדי להתחיל, העלו טופס או בחרו דוגמה בלוח הצד.",
        "document": "המסמך", "results": "תוצאות", "extract": "חילוץ שדות",
        "press": "לחצו על **חילוץ שדות** כדי לעבד את המסמך.",
        "processing": "הטופס בעיבוד...", "done": "הסתיים",
        "step_ocr": "קריאת המסמך באמצעות Azure Document Intelligence",
        "step_extract": "חילוץ השדות באמצעות Azure OpenAI",
        "step_zoom": "קריאה חוזרת של מספרי הטלפון והחתימה מתוך קטעים מוגדלים",
        "step_validate": "אימות התוצאה",
        "has_errors": "שגיאות: {errors}, אזהרות: {warnings}. יש לבדוק את השדות המסומנים לפני השימוש בנתונים.",
        "has_warnings": "אין שגיאות. אזהרות לבדיקה: {warnings}.", "clean": "לא נמצאו בעיות אימות.",
        "completeness": "שלמות", "completeness_help": "שיעור שדות החובה שמולאו",
        "grounded": "נמצא בטקסט ה־OCR",
        "grounded_help": "שיעור ערכי הטקסט, המספרים והתאריכים שמופיעים בפלט ה־OCR. זה אינו מדד לדיוק.",
        "time": "זמן עיבוד", "seconds": "{n} שניות", "na": "לא זמין",
        "tab_fields": "📋 שדות", "tab_json": "{ } JSON", "tab_validation": "✅ אימות", "tab_ocr": "🔎 טקסט OCR",
        "click_row": "בחרו שורה (תיבת הסימון בקצה השורה) כדי להדגיש את השדה על גבי המסמך.",
        "selected": "השדה שנבחר", "no_location": "לא ניתן היה לאתר את מיקום השדה.",
        "field": "שדה", "value": "ערך", "status": "מצב", "note": "הערה",
        "severity": "חומרה", "message": "הודעה",
        "ok": "🟢 תקין", "empty": "— ריק", "error": "🔴 שגיאה", "warning": "🟠 לבדיקה", "missing": "⚪ חסר",
        "hebrew_keys": "שמות שדות בעברית", "download": "הורדת JSON", "no_issues": "לא נמצאו בעיות",
        "full_report": "דוח האימות המלא", "whole_document": "המסמך המלא",
        "failed": "החילוץ נכשל. פרטים בקובץ logs/app.log.",
        "bad_file": "לא ניתן לפתוח את הקובץ. העלו קובץ PDF או תמונה תקינים.",
        "config_error": "האפליקציה אינה מוגדרת: {detail}",
    },
}

ENGLISH_LABELS = {
    "lastName": "Last name", "firstName": "First name", "idNumber": "ID number", "gender": "Gender",
    "dateOfBirth": "Date of birth", "street": "Street", "houseNumber": "House number", "entrance": "Entrance",
    "apartment": "Apartment", "city": "City", "postalCode": "Postal code", "poBox": "P.O. box",
    "landlinePhone": "Landline phone", "mobilePhone": "Mobile phone", "jobType": "Job type",
    "dateOfInjury": "Date of injury", "timeOfInjury": "Time of injury", "accidentLocation": "Accident location",
    "accidentAddress": "Accident address", "accidentDescription": "Accident description",
    "injuredBodyPart": "Injured body part", "signature": "Signature", "formFillingDate": "Form filling date",
    "formReceiptDateAtClinic": "Form receipt date at clinic", "healthFundMember": "Health fund member",
    "natureOfAccident": "Nature of accident", "medicalDiagnoses": "Medical diagnoses",
}

ISSUES = {
    "en": {
        "id_length": "Israeli ID must have 9 digits, got {got}", "check_digit": "Check digit does not match",
        "mobile_format": "Expected 10 digits starting with 05",
        "landline_format": "Not a valid Israeli landline number",
        "postal_format": "Israeli postal codes have 7 digits (5 in the old format)", "time_format": "Expected HH:MM",
        "date_invalid": "Not a complete, valid date", "date_future": "Date is in the future",
        "date_order": "Is earlier than: {earlier}", "not_in_ocr": "Value not found in the OCR text - verify manually",
        "not_form": "This does not look like a National Insurance form", "missing_field": "Expected field is empty",
    },
    "he": {
        "id_length": "מספר זהות חייב להכיל 9 ספרות, נמצאו {got}", "check_digit": "ספרת הביקורת אינה תואמת",
        "mobile_format": "נדרשות 10 ספרות המתחילות ב־05", "landline_format": "מספר טלפון קווי לא תקין",
        "postal_format": "מיקוד ישראלי מכיל 7 ספרות (5 בתבנית הישנה)", "time_format": "נדרשת תבנית HH:MM",
        "date_invalid": "תאריך חסר או לא תקין", "date_future": "התאריך נמצא בעתיד",
        "date_order": "מוקדם מהשדה: {earlier}", "not_in_ocr": "הערך לא נמצא בטקסט ה־OCR - יש לבדוק ידנית",
        "not_form": "המסמך אינו נראה כמו טופס של המוסד לביטוח לאומי", "missing_field": "שדה נדרש ריק",
    },
}

INPUT_ERRORS = {
    "en": {
        "unsupported_type": "Unsupported file type '{suffix}'.", "empty_file": "The file is empty.",
        "too_large": "The file is larger than {limit} MB.", "password": "The PDF is password protected.",
        "blank": "The document is blank.", "too_many_pages": "The document has {pages} pages; the limit is {limit}.",
    },
    "he": {
        "unsupported_type": "סוג הקובץ '{suffix}' אינו נתמך.", "empty_file": "הקובץ ריק.",
        "too_large": "הקובץ גדול מ־{limit} מ\"ב.", "password": "קובץ ה־PDF מוגן בסיסמה.",
        "blank": "המסמך ריק.", "too_many_pages": "במסמך {pages} עמודים; המגבלה היא {limit}.",
    },
}


def field_label(field: str, lang: str) -> str:
    if field == "document":
        return TEXT[lang]["whole_document"]
    key = field.split(".")[-1]
    return (HEBREW_KEYS if lang == "he" else ENGLISH_LABELS).get(key, field)


def issue_message(issue: dict, lang: str) -> str:
    template = ISSUES[lang].get(issue.get("code"))
    if not template:
        return issue.get("message", "")
    params = dict(issue.get("params", {}))
    if "earlier" in params:
        params["earlier"] = field_label(params["earlier"], lang)
    return template.format(**params)
