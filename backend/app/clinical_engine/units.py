"""Unit canonicalisation.

Raw unit strings from reports are mapped to canonical unit tokens. A unit is only converted
when the analyte catalog lists a validated factor for that analyte (see ``catalog.py``).
"""

from __future__ import annotations

import re

# canonical token -> display form
DISPLAY = {
    "g/dL": "g/dL",
    "g/L": "g/L",
    "mg/dL": "mg/dL",
    "mmol/L": "mmol/L",
    "umol/L": "µmol/L",
    "U/L": "U/L",
    "ukat/L": "µkat/L",
    "uIU/mL": "µIU/mL",
    "mIU/L": "mIU/L",
    "ng/dL": "ng/dL",
    "pg/mL": "pg/mL",
    "pmol/L": "pmol/L",
    "nmol/L": "nmol/L",
    "ug/dL": "µg/dL",
    "10^3/uL": "×10³/µL",
    "10^6/uL": "×10⁶/µL",
    "10^9/L": "×10⁹/L",
    "10^12/L": "×10¹²/L",
    "/uL": "/µL",
    "lakh/uL": "lakh/µL",
    "fL": "fL",
    "pg": "pg",
    "%": "%",
    "L/L": "L/L",
    "mm/h": "mm/hr",
    "mL/min/1.73m2": "mL/min/1.73m²",
    "mmol/mol": "mmol/mol",
    "ratio": "ratio",
    "mEq/L": "mEq/L",
}

# normalised raw string -> canonical token
_SYNONYMS: dict[str, str] = {
    "g/dl": "g/dL",
    "gm/dl": "g/dL",
    "gms/dl": "g/dL",
    "g%": "g/dL",
    "gm%": "g/dL",
    "gms%": "g/dL",
    "g/l": "g/L",
    "gm/l": "g/L",
    "mg/dl": "mg/dL",
    "mg%": "mg/dL",
    "mgs/dl": "mg/dL",
    "mg/100ml": "mg/dL",
    "mmol/l": "mmol/L",
    "mmol/litre": "mmol/L",
    "mmol/liter": "mmol/L",
    "umol/l": "umol/L",
    "micromol/l": "umol/L",
    "mcmol/l": "umol/L",
    "u/l": "U/L",
    "iu/l": "U/L",
    "units/l": "U/L",
    "u/litre": "U/L",
    "iu/litre": "U/L",
    "u/liter": "U/L",
    "ukat/l": "ukat/L",
    # NOTE: "mIU/mL" is deliberately absent: it is 1000x "µIU/mL" and must not be merged.
    "uiu/ml": "uIU/mL",
    "ulu/ml": "uIU/mL",
    "μiu/ml": "uIU/mL",
    "uu/ml": "uIU/mL",
    "microiu/ml": "uIU/mL",
    "miu/l": "mIU/L",
    "mu/l": "mIU/L",
    "ng/dl": "ng/dL",
    "pg/ml": "pg/mL",
    "pmol/l": "pmol/L",
    "nmol/l": "nmol/L",
    "ug/dl": "ug/dL",
    "mcg/dl": "ug/dL",
    "10^3/ul": "10^3/uL",
    "x10^3/ul": "10^3/uL",
    "10^3/cumm": "10^3/uL",
    "x10^3/cumm": "10^3/uL",
    "10^3/mm3": "10^3/uL",
    "k/ul": "10^3/uL",
    "thou/ul": "10^3/uL",
    "thou/cumm": "10^3/uL",
    "thou/mm3": "10^3/uL",
    "x10e3/ul": "10^3/uL",
    "10e3/ul": "10^3/uL",
    "10*3/ul": "10^3/uL",
    "x10*3/ul": "10^3/uL",
    "thousand/cumm": "10^3/uL",
    "thousand/ul": "10^3/uL",
    "10^9/l": "10^9/L",
    "x10^9/l": "10^9/L",
    "10*9/l": "10^9/L",
    "x10e9/l": "10^9/L",
    "10^6/ul": "10^6/uL",
    "x10^6/ul": "10^6/uL",
    "million/cumm": "10^6/uL",
    "millions/cumm": "10^6/uL",
    "mill/cumm": "10^6/uL",
    "million/ul": "10^6/uL",
    "mil/ul": "10^6/uL",
    "m/ul": "10^6/uL",
    "10^6/cumm": "10^6/uL",
    "x10^6/cumm": "10^6/uL",
    "10^6/mm3": "10^6/uL",
    "x10e6/ul": "10^6/uL",
    "10*6/ul": "10^6/uL",
    "10^12/l": "10^12/L",
    "x10^12/l": "10^12/L",
    "10*12/l": "10^12/L",
    "/cumm": "/uL",
    "cells/cumm": "/uL",
    "/cmm": "/uL",
    "/mm3": "/uL",
    "/ul": "/uL",
    "cells/ul": "/uL",
    "cumm": "/uL",
    "/c.mm": "/uL",
    "/cu.mm": "/uL",
    "per cumm": "/uL",
    "cells/mm3": "/uL",
    "lakh/cumm": "lakh/uL",
    "lakhs/cumm": "lakh/uL",
    "lac/cumm": "lakh/uL",
    "lacs/cumm": "lakh/uL",
    "lakh/ul": "lakh/uL",
    "lakhs/ul": "lakh/uL",
    "lakh/mm3": "lakh/uL",
    "fl": "fL",
    "femtolitre": "fL",
    "cu.micron": "fL",
    "cumicron": "fL",
    "u3": "fL",
    "cu micron": "fL",
    "pg": "pg",
    "picogram": "pg",
    "pgms": "pg",
    "%": "%",
    "percent": "%",
    "l/l": "L/L",
    "mm/hr": "mm/h",
    "mm/h": "mm/h",
    "mm/1sthr": "mm/h",
    "mm/1st hr": "mm/h",
    "mm/1hr": "mm/h",
    "mm in 1st hr": "mm/h",
    "mm/hour": "mm/h",
    "mm at 1 hr": "mm/h",
    "mm/1st hour": "mm/h",
    "ml/min/1.73m2": "mL/min/1.73m2",
    "ml/min/1.73m^2": "mL/min/1.73m2",
    "ml/min/1.73sqm": "mL/min/1.73m2",
    "ml/min/1.73 m2": "mL/min/1.73m2",
    "ml/min": "mL/min/1.73m2",
    "mmol/mol": "mmol/mol",
    "ratio": "ratio",
    "meq/l": "mEq/L",
}
_SUPERSCRIPTS = str.maketrans({"³": "3", "⁶": "6", "⁹": "9", "²": "2", "¹": "1", "⁰": "0", "⁻": "-"})


def normalise_unit_string(raw: str | None) -> str:
    if not raw:
        return ""
    s = raw.strip().translate(_SUPERSCRIPTS)
    s = s.replace("µ", "u").replace("μ", "u").replace("×", "x").replace("–", "-")
    s = s.lower()
    s = re.sub(r"\s*/\s*", "/", s)
    s = re.sub(r"\s+", " ", s)
    s = s.replace("cu mm", "cumm").replace("cu.mm", "cumm").replace("c.mm", "cumm")
    s = s.replace("x 10", "x10").replace("10 ^", "10^").replace("^ ", "^")
    s = s.strip(" .,:;")
    return s


def canonical_unit(raw: str | None) -> str | None:
    """Return the canonical token for a raw unit string, or None if unknown."""
    s = normalise_unit_string(raw)
    if not s:
        return None
    if s in _SYNONYMS:
        return _SYNONYMS[s]
    compact = s.replace(" ", "")
    if compact in _SYNONYMS:
        return _SYNONYMS[compact]
    return None


def display_unit(token: str | None) -> str:
    if not token:
        return ""
    return DISPLAY.get(token, token)


def looks_like_unit(raw: str) -> bool:
    return canonical_unit(raw) is not None
