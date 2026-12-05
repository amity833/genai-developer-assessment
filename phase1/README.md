# Part 1: Field extraction from National Insurance form BL/283

Upload a PDF or image of the form, filled in Hebrew or English, and get the fields as JSON with a validation report.

## Setup

Python 3.10 or newer.

```bash
cd phase1
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # fill in the Azure endpoints and keys
```

## Run

```bash
streamlit run ui.py                                       # web UI, run from phase1/
python -m app.pipeline ../phase1_data --output outputs    # batch, from the command line
python scripts/compare_extraction.py                      # field accuracy against golden_set/
pytest                                                    # offline tests, no Azure calls

# English test form (fictional data, typed onto the blank form)
python scripts/make_english_form.py
python -m app.pipeline test_forms/283_english.pdf --output outputs
python scripts/compare_extraction.py --golden test_forms/golden
```

The UI is available in English or Hebrew (switch at the top). It shows the document next to the results, with a field table that flags problems; selecting a row highlights that field on the document and shows it enlarged. It also offers the JSON (English or Hebrew keys) for download, the validation report and the OCR text. The samples can be picked from the sidebar.

## How it works

1. **Input** - images are converted to PDF (EXIF rotation applied); blank pages are removed.
2. **OCR** - Azure Document Intelligence `prebuilt-layout`, markdown output, with the high-resolution add-on. If a page is tilted by 1 degree or more (including sideways or upside down), it is turned upright using the reported page angle and read again, at the cost of a second OCR call. Ticked checkboxes are paired with their labels by position and appended to the OCR text, because the flattened text of a right-to-left row puts ticks next to the wrong option.
3. **Extraction** - GPT-4o through the native Azure OpenAI SDK receives the OCR text as a textual anchor together with the page images, which carry layout, checkboxes and signatures. JSON mode, temperature 0.
4. **Cropped re-read** - phone digit boxes and the signing line are located from OCR label positions and read again from 400 dpi crops. A crop reading never replaces a well-formed phone number with a malformed one. The signature is empty unless a pixel check finds ink on the signing line, so neither the printed "X" nor a slightly tilted printed line is read as a signature. `croppedReadings` in the validation report shows both readings.
5. **Cleanup** - the response is forced into the output schema; missing values become `""`; dates, phones, ID, time and the health fund box are normalized deterministically.
6. **Validation** - see below. Each issue carries the extracted value, `""` if empty.

## Validation of accuracy and completeness

| Check | What it does |
|---|---|
| Second pass | Critical fields that came back empty are read again. Existing values are never overwritten. |
| Completeness | Share of expected fields that are filled, and the list of missing ones. Fields normally left empty are not counted. |
| Format rules | ID length and check digit, phone formats, postal code, time. |
| Date rules | Complete and real dates, none in the future, logical order (birth, injury, filling, receipt). |
| OCR grounding | Extracted text, numbers and dates must appear in the OCR output; otherwise they are flagged for manual review. |
| Golden set | `scripts/compare_extraction.py` measures field accuracy against hand-labelled values for the three samples. |

The checks report problems and never change extracted values. Some samples contain data that is flagged correctly, such as a 10-digit ID or a receipt date earlier than the injury.

## Results on the samples

Run on 5 December 2026 with GPT-4o, one run each:

| Input | Field accuracy |
|---|---|
| Three samples and the English test form | 108 of 108 |
| Image-only copies of the same four files (200 dpi, no text layer) | 108 of 108 |
| Eight generated photo variants of page 1 of sample 1: JPG, tilted by 1, 3 and -6 degrees, shrunk and tilted on a dark background, rotated by 90, 180 and 270 degrees | 27 of 27 each |

The prompts, OCR processing, crop positions and tilt handling were tuned on these same files and variants, so these figures are not an estimate for unseen documents. Expect lower accuracy on handwriting, real photos with perspective distortion or uneven light, or other layouts. Model output can differ between runs.

## Labelling conventions

- Checkbox fields hold the label of the ticked box.
- `signature` holds the signature text, or `חתום` / `Signed` if illegible, or `""`.
- `healthFundMember` holds the ticked fund in section 5 or the "not a member" sentence, otherwise `""`.
- `idNumber` holds every digit written on the form, without padding or truncation.

## Layout

```
phase1/
  ui.py                      Streamlit UI
  app/
    pipeline.py              orchestration and CLI
    document_ai.py           Azure Document Intelligence
    deskew.py                straightens tilted and rotated pages
    models.py                Azure OpenAI
    validation.py            second pass and checks
    regions.py               cropped re-read of phones and signature
    locate.py, highlight.py  where each field sits on the page
    i18n.py                  English and Hebrew UI text
    config.py                environment and clients
    extraction/
      __init__.py            document registry
      base.py                Document base class
      normalizers.py         deterministic cleanup
      documents/             one class per form type
  Prompts/                   prompts as markdown files
  golden_set/                true values for the samples
  scripts/compare_extraction.py
  tests/
```

To support another form, add a `Document` subclass with its `FIELDS` and prompt file, and register it in `app/extraction/__init__.py`.

## Privacy

Logs record timings, page counts and token usage, not document content or extracted values.
