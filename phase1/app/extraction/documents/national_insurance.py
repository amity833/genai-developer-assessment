from app.extraction import normalizers
from app.extraction.base import Document


def _date() -> dict:
    return {"day": "", "month": "", "year": ""}


class NationalInsurance283(Document):
    """BL/283: request for medical treatment for a self-employed work injury."""

    document_type = "NationalInsurance283"
    _prompt_file = "extraction/national_insurance_283.md"

    FIELDS = {
        "lastName": "",
        "firstName": "",
        "idNumber": "",
        "gender": "",
        "dateOfBirth": _date(),
        "address": {
            "street": "", "houseNumber": "", "entrance": "", "apartment": "",
            "city": "", "postalCode": "", "poBox": "",
        },
        "landlinePhone": "",
        "mobilePhone": "",
        "jobType": "",
        "dateOfInjury": _date(),
        "timeOfInjury": "",
        "accidentLocation": "",
        "accidentAddress": "",
        "accidentDescription": "",
        "injuredBodyPart": "",
        "signature": "",
        "formFillingDate": _date(),
        "formReceiptDateAtClinic": _date(),
        "medicalInstitutionFields": {
            "healthFundMember": "", "natureOfAccident": "", "medicalDiagnoses": "",
        },
    }

    NORMALIZERS = {
        "idNumber": normalizers.normalize_id,
        "landlinePhone": normalizers.normalize_phone,
        "mobilePhone": normalizers.normalize_phone,
        "timeOfInjury": normalizers.normalize_time,
        "medicalInstitutionFields.healthFundMember": normalizers.normalize_health_fund,
        "dateOfBirth": normalizers.normalize_date,
        "dateOfInjury": normalizers.normalize_date,
        "formFillingDate": normalizers.normalize_date,
        "formReceiptDateAtClinic": normalizers.normalize_date,
    }
