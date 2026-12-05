"""Hebrew key names for the output JSON."""

HEBREW_KEYS = {
    "lastName": "שם משפחה", "firstName": "שם פרטי", "idNumber": "מספר זהות", "gender": "מין",
    "dateOfBirth": "תאריך לידה", "day": "יום", "month": "חודש", "year": "שנה",
    "address": "כתובת", "street": "רחוב", "houseNumber": "מספר בית", "entrance": "כניסה",
    "apartment": "דירה", "city": "ישוב", "postalCode": "מיקוד", "poBox": "תא דואר",
    "landlinePhone": "טלפון קווי", "mobilePhone": "טלפון נייד", "jobType": "סוג העבודה",
    "dateOfInjury": "תאריך הפגיעה", "timeOfInjury": "שעת הפגיעה", "accidentLocation": "מקום התאונה",
    "accidentAddress": "כתובת מקום התאונה", "accidentDescription": "תיאור התאונה",
    "injuredBodyPart": "האיבר שנפגע", "signature": "חתימה", "formFillingDate": "תאריך מילוי הטופס",
    "formReceiptDateAtClinic": "תאריך קבלת הטופס בקופה",
    "medicalInstitutionFields": 'למילוי ע"י המוסד הרפואי', "healthFundMember": "חבר בקופת חולים",
    "natureOfAccident": "מהות התאונה", "medicalDiagnoses": "אבחנות רפואיות",
}


def to_hebrew_keys(data: dict) -> dict:
    return {HEBREW_KEYS.get(k, k): to_hebrew_keys(v) if isinstance(v, dict) else v for k, v in data.items()}
