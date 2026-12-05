A first extraction pass returned no value for the fields listed below. Look again, only for these fields.

Missing fields (dot notation means a nested key):
{fields}

Rules:
- Return a flat JSON object whose keys are exactly the field names listed above.
- If a field really is empty or unreadable on the form, return "" for it. Do not guess.
