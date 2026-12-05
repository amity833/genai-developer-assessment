import copy
import json

import app.models as models
from app.extraction import normalizers
from app.utils import read_prompt

# Combine the system prompt with the shared instructions
extractor_text_sys = f"{read_prompt('extraction/system.md')}\n\n{read_prompt('extraction/instruction.md')}"


class Document:
    """Base class for all document types.

    Subclasses declare their output schema in FIELDS (nested dicts, "" leaves),
    point _prompt_file at their prompt, and may map field paths to normalizers.
    """

    document_type = "Unknown"
    FIELDS: dict = {}
    NORMALIZERS: dict = {}
    _prompt_file: str | None = None

    def __init__(self):
        self.data = copy.deepcopy(self.FIELDS)

    @property
    def prompt(self) -> str:
        schema = json.dumps(self.FIELDS, ensure_ascii=False, indent=2)
        return read_prompt(self._prompt_file).replace("{schema}", schema)

    def extract_data(self, pdf_bytes: bytes, ocr_text: str) -> dict:
        return models.generate(pdf_bytes, self.prompt, extractor_text_sys, ocr_text=ocr_text)

    def get_data(self, pdf_bytes: bytes, ocr_text: str) -> None:
        self.data = self.clean_data(self.extract_data(pdf_bytes, ocr_text))

    def clean_data(self, response: dict) -> dict:
        """Force the response into the schema: unknown keys dropped, missing values become ""."""
        return self._clean(self.FIELDS, response, prefix="")

    def _clean(self, schema: dict, values, prefix: str) -> dict:
        values = values if isinstance(values, dict) else {}
        result = {}
        for key, default in schema.items():
            path = f"{prefix}{key}"
            if path in self.NORMALIZERS:
                result[key] = self.NORMALIZERS[path](values.get(key))
            elif isinstance(default, dict):
                result[key] = self._clean(default, values.get(key), f"{path}.")
            else:
                result[key] = normalizers.normalize_text(values.get(key))
        return result

    def to_json(self) -> dict:
        return copy.deepcopy(self.data)
