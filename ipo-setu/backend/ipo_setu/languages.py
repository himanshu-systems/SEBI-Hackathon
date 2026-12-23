"""Which language a state reads its newspapers in.

An SME issuer must announce its draft in English, in Hindi and in the regional language at its
registered office (Reg 247(2)), so the address decides the third language.
"""
from __future__ import annotations

import re

_BY_STATE = {
    "andhra pradesh": "Telugu", "arunachal pradesh": "", "assam": "Assamese", "bihar": "Hindi", "chandigarh": "Hindi",
    "chhattisgarh": "Hindi", "dadra and nagar haveli and daman and diu": "Gujarati", "delhi": "Hindi", "goa": "Konkani",
    "gujarat": "Gujarati", "haryana": "Hindi", "himachal pradesh": "Hindi", "jammu and kashmir": "Urdu", "jharkhand": "Hindi",
    "karnataka": "Kannada", "kerala": "Malayalam", "ladakh": "", "lakshadweep": "Malayalam", "madhya pradesh": "Hindi",
    "maharashtra": "Marathi", "manipur": "Meitei", "meghalaya": "", "mizoram": "Mizo", "nagaland": "", "odisha": "Odia",
    "puducherry": "Tamil", "punjab": "Punjabi", "rajasthan": "Hindi", "sikkim": "Nepali", "tamil nadu": "Tamil",
    "telangana": "Telugu", "tripura": "Bengali", "uttar pradesh": "Hindi", "uttarakhand": "Hindi", "west bengal": "Bengali",
}
_OLD = {"orissa": "odisha", "pondicherry": "puducherry", "new delhi": "delhi", "nct of delhi": "delhi", "uttaranchal": "uttarakhand",
        "tamilnadu": "tamil nadu", "daman and diu": "dadra and nagar haveli and daman and diu", "j and k": "jammu and kashmir"}
CODES = {"Telugu": "te", "Assamese": "as", "Hindi": "hi", "Gujarati": "gu", "Urdu": "ur", "Kannada": "kn", "Malayalam": "ml",
         "Marathi": "mr", "Odia": "or", "Tamil": "ta", "Punjabi": "pa", "Bengali": "bn", "English": "en"}


def regional_language(state: str | None) -> str:
    """The state's newspaper language, or "" where there is no single one."""
    s = re.sub(r"\s+", " ", (state or "").strip().lower().replace("&", "and"))
    return _BY_STATE.get(_OLD.get(s, s), "")
