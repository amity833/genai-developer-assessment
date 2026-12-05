"""Document registry. To support a new form, add a class under documents/ and register it here."""


def process_document(pdf_bytes: bytes, ocr_text: str, document_type: str = "NationalInsurance283"):
    # Imported here to avoid a cycle: base.py imports app.extraction.normalizers.
    from app.extraction.documents import NationalInsurance283

    registry = {NationalInsurance283.document_type: NationalInsurance283}
    if document_type not in registry:
        raise ValueError(f"Unknown document type: {document_type}")
    document = registry[document_type]()
    document.get_data(pdf_bytes, ocr_text)
    return document
