"""What the documents say: only what the company said, in sentences that read well."""
from ipo_setu.docgen import dap

ASHA = {"name": "Asha Rao", "kind": "individual", "qualifications": ["B.Com."], "priorAssociations": ["Example Steel"], "experienceYears": 12,
        "experienceDomain": "finance", "responsibilities": "finance and accounts"}


def test_a_promoter_is_called_by_name_when_nobody_said_he_or_she():
    text = dap._compose_bio(ASHA, None)
    assert text == ("Asha Rao is one of our Promoters. Asha Rao holds B.Com. Prior to joining our Company, Asha Rao was associated with Example Steel. "
                    "Asha Rao has over 12 years of experience in finance. Asha Rao is responsible for finance and accounts.")
    assert "Prior to joining our Company, she was associated with Example Steel. She has over 12 years" in dap._compose_bio(ASHA | {"pronoun": "She"}, None)
