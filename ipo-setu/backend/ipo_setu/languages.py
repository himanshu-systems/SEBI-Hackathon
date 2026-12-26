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


#: The state as it stands in the 7th and 8th character of a CIN. Two where the registrar has used both.
_IN_CIN = {
    "andhra pradesh": "AP", "arunachal pradesh": "AR", "assam": "AS", "bihar": "BR", "chandigarh": "CH", "chhattisgarh": "CT CG",
    "dadra and nagar haveli and daman and diu": "DN DD DH", "delhi": "DL", "goa": "GA", "gujarat": "GJ", "haryana": "HR", "himachal pradesh": "HP",
    "jammu and kashmir": "JK", "jharkhand": "JH", "karnataka": "KA", "kerala": "KL", "madhya pradesh": "MP", "maharashtra": "MH", "manipur": "MN",
    "meghalaya": "ML", "mizoram": "MZ", "nagaland": "NL", "odisha": "OR OD", "puducherry": "PY", "punjab": "PB", "rajasthan": "RJ", "sikkim": "SK",
    "tamil nadu": "TN", "telangana": "TG TS", "tripura": "TR", "uttar pradesh": "UP", "uttarakhand": "UR UK UT", "west bengal": "WB",
}


def _state(name: str | None) -> str:
    s = re.sub(r"\s+", " ", (name or "").strip().lower().replace("&", "and"))
    return _OLD.get(s, s)


def regional_language(state: str | None) -> str:
    """The state's newspaper language, or "" where there is no single one."""
    return _BY_STATE.get(_state(state), "")


def cin_codes(state: str | None) -> list[str]:
    """The letters that stand for this state in a CIN, [] if the state is not known."""
    return _IN_CIN.get(_state(state), "").split()
