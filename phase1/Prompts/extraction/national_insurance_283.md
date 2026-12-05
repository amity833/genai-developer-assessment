## Document: BL/283 - request for medical treatment for a self-employed work injury
(בקשה למתן טיפול רפואי לנפגע עבודה - עצמאי)

## Reading the form
- Dates and numbers are often written one digit per box. Concatenate the digits and drop the box separators.
- Under each date box the captions read, from left to right: יום (day), חודש (month), שנה (year). So the 8 digits read left to right are DDMMYYYY.
- The two boxes at the top of the page are different dates: "תאריך מילוי הטופס" (form filling date) and "תאריך קבלת הטופס בקופה" (date the health fund received the form). Match each by its caption.
- Address columns are laid out right to left: רחוב / תא דואר, מס' בית, כניסה, דירה, יישוב, מיקוד. An empty column stays "". Do not shift neighbouring values into it.
- Each phone row has a pre-printed "0" mark. A phone row with no handwritten or typed digits is "".

## Reading checkboxes, names and the signature
- Checkboxes: the OCR reference ends with a list of ticked checkboxes paired with their labels by position. That list is authoritative: an option that is not in it is not ticked.
- Names: the columns run right to left: שם משפחה (rightmost), שם פרטי (middle), ת.ז. (left). The OCR may move a name far away from its caption. lastName is whatever is written in the rightmost column.

## Fields
- lastName: שם משפחה
- firstName: שם פרטי
- idNumber: ת.ז. including the check digit (ס"ב). Return every digit that was filled in, even if there are more or fewer than 9.
- gender: מין - the ticked box. "זכר" / "נקבה" on a Hebrew form, "Male" / "Female" on an English form.
- dateOfBirth {day, month, year}: תאריך לידה
- address.street: רחוב
- address.houseNumber: מס' בית
- address.entrance: כניסה
- address.apartment: דירה
- address.city: יישוב
- address.postalCode: מיקוד
- address.poBox: תא דואר. Fill only if the entry is explicitly a P.O. box; the column is shared with the street.
- landlinePhone: טלפון קווי
- mobilePhone: טלפון נייד
- jobType: סוג העבודה - what is written after "כאשר עבדתי ב"
- dateOfInjury {day, month, year}: תאריך הפגיעה
- timeOfInjury: שעת הפגיעה, written after "בשעה"
- accidentLocation: מקום התאונה - the label of the ticked box (במפעל / ת. דרכים בעבודה / ת. דרכים בדרך לעבודה/מהעבודה / תאונה בדרך ללא רכב / אחר). For "אחר" return the free text written next to it, if any.
- accidentAddress: כתובת מקום התאונה
- accidentDescription: נסיבות הפגיעה / תאור התאונה, the full text
- injuredBodyPart: האיבר שנפגע
- signature: the signing line is the blank line to the LEFT of the printed "✗" next to the word "חתימה". The "✗" itself is printed on every blank form and is never a signature. Look only at that line: if it has no writing on it, return "". If it has writing that reads as text, return that text; if it has an illegible scribble, return "חתום" ("Signed" on an English form). The "שם המבקש" (applicant name) line is not a signature.
- formFillingDate {day, month, year}: תאריך מילוי הטופס
- formReceiptDateAtClinic {day, month, year}: תאריך קבלת הטופס בקופה
- medicalInstitutionFields.healthFundMember: section 5 only. The ticked health fund (כללית / מאוחדת / מכבי / לאומית). If "הנפגע אינו חבר בקופת חולים" is ticked, return that sentence. If no fund is ticked, return "", also when only "הנפגע חבר בקופת חולים" is ticked: never choose a fund that is not ticked. The addressee line at the top of the page is not this field.
- medicalInstitutionFields.natureOfAccident: מהות התאונה, only if filled in by the medical institution
- medicalInstitutionFields.medicalDiagnoses: אבחנות רפואיות, only if filled in by the medical institution

## JSON structure
{schema}
