"""How a question is read: its figures, what it says has to be done, and the small words around it, in every language."""
import json
from pathlib import Path

import pytest

from ipo_setu.figures import figures, in_digits, unsupported
from ipo_setu.knowledge import query as Q
from ipo_setu.knowledge.law import library as law

NUMBERS = json.loads((Path(__file__).resolve().parents[1] / "data" / "number_words.json").read_text(encoding="utf-8"))["words"]
PER_CENT = {"hi": "प्रतिशत", "mr": "टक्के", "gu": "ટકા", "bn": "শতাংশ", "ta": "சதவீதம்", "te": "శాతం", "kn": "ಪ್ರತಿಶತ", "ml": "ശതമാനം", "pa": "ਪ੍ਰਤੀਸ਼ਤ", "or": "ପ୍ରତିଶତ",
            "hi-Latn": "percent"}
law_library = pytest.mark.xdist_group("law")


def read(question):
    return Q.parse(question, law().sounds, law().known, law().near, law().written)


# ------------------------------------------------------------------ number words

@pytest.mark.parametrize("language", NUMBERS)
def test_every_number_word_of_a_language_is_read(language):
    assert len(NUMBERS[language]) > 20
    for value, words in NUMBERS[language].items():
        for word in words:
            hindi = "yeh %s hai" if language == "hi-Latn" else "%s"           # "das" and "teen" are numbers only among Hindi words
            got = figures(hindi % f"{word} {PER_CENT[language]}")
            if value == "0.5+":
                three = (NUMBERS[language] if "3" in NUMBERS[language] else NUMBERS["hi"])["3"][0]      # Marathi writes it like Hindi
                got = figures(hindi % f"{word} {three} {PER_CENT[language]}")
                assert [float(f.value) for f in got] == [3.5], (word, got)
            else:
                assert [float(f.value) for f in got] == [float(value.strip("x"))], (word, got)
                assert got[0].unit == "%", (word, got)


@pytest.mark.parametrize("text,values", [
    ("दो सौ पच्चीस शेयर", [225]), ("दस हजार पाँच सौ रुपये", [10500]), ("साढ़े तीन सौ लोग", [350]), ("डेढ़ करोड़", [1.5]), ("ढाई साल", [2.5]),
    ("ఇరవై ఐదు శాతం", [25]), ("saadhe teen crore ka karza", [3.5]), ("dedh saal", [1.5]), ("pandrah percent", [15]), ("do sau log", [200]),
    ("दो तीन लोग", [2, 3]), ("do teen saal", [2, 3]), ("दस बारह दिन", [10, 12]), ("पाँच सात साल", [5, 7])])
def test_number_words_are_added_up_only_when_they_are_one_number(text, values):
    assert [float(f.value) for f in figures(text)] == values


@pytest.mark.parametrize("text", ["ಶೇಕಡಾ ಹದಿನೈದು", "शेकडा पंधरा", "শতকরা পনেরো", "ଶତକଡ଼ା ପନ୍ଦର"])
def test_per_cent_can_stand_before_the_number_word(text):
    assert [(float(f.value), f.unit) for f in figures(text)] == [(15, "%")]


@pytest.mark.parametrize("text", [
    "We do log every call", "Teen shares his views", "The Das family holds shares.", "Mr. Das is a director", "teen patti", "Do we need a registrar?", "kya hum kar sakte hain", "char dham yatra ke bare me",
    "Bees and flies", "sath me kaam karna", "Do teenagers invest?", "ek company ke bare mein"])
def test_names_and_other_words_are_no_numbers(text):
    assert figures(text) == []


@pytest.mark.parametrize("said,source,wrong", [
    ("Yeh seema pandrah percent hai.", "shall not exceed twenty five per cent.", True), ("Yeh seema pandrah percent hai.", "shall not exceed fifteen per cent.", False),
    ("Lock-in dedh saal ka hai.", "for a period of three years", True), ("Lock-in teen saal ka hai.", "for a period of three years", False),
    ("यह सीमा ढाई करोड़ रुपये है।", "ten crore rupees", True), ("यह सीमा दस करोड़ रुपये है।", "ten crore rupees", False),
    ("यह सीमा साढ़े तीन करोड़ रुपये है।", "three crore rupees", True), ("Kam se kam do sau allottees.", "two hundred allottees", False),
    ("Kam se kam do sau allottees.", "one hundred allottees", True)])
def test_a_figure_written_as_a_word_is_checked_too(said, source, wrong):
    assert bool(unsupported(said, source)) == wrong


@pytest.mark.parametrize("text,digits", [
    ("पंद्रह प्रतिशत या दस करोड़", "15 प्रतिशत या 10 करोड़"), ("kam se kam do sau log", "kam se kam 200 log"), ("डेढ़ करोड़ रुपये", "1.5 करोड़ रुपये"),
    ("Mr. Das ka share", "Mr. Das ka share"), ("20% हिस्सा", "20% हिस्सा")])
def test_a_question_is_put_in_digits(text, digits):
    assert in_digits(text) == digits


# ------------------------------------------------------------------ figures as the law writes them

@pytest.mark.parametrize("figure,words", [
    ("1", "one"), ("15", "fifteen"), ("20", "twenty"), ("25", "twenty five"), ("100", "hundred"), ("120", "one hundred and twenty"), ("200", "two hundred"),
    ("250", "two hundred and fifty"), ("1000", "one thousand"), ("15000", "fifteen thousand"), ("0", ""), ("2027", ""), ("1000000", ""), ("x", "")])
def test_a_number_in_words(figure, words):
    assert Q.spelled(figure) == words


def test_a_figure_is_found_in_words_and_never_inside_another_one():
    texts = {n: f"not less than {Q.spelled(str(n))} per cent. of the issue" for n in (*range(1, 100), 100, 200, 250, 500)}
    for n in texts:
        for m, text in texts.items():
            assert Q.present((str(n),), text) == (n == m), (n, text)
            assert Q.present((str(n),), text.replace("twenty ", "twenty-")) == (n == m), (n, text)


@pytest.mark.parametrize("figure,text,there", [
    ("200", "between two hundred and three hundred allottees", True), ("300", "between two hundred and three hundred allottees", True),
    ("200", "two hundred fifty allottees", False), ("50", "two hundred fifty allottees", False), ("5", "one thousand and five", False), ("5", "five thousand", False),
    ("100", "one hundred per cent", True), ("100", "two hundred", False), ("20", "twenty-five", False), ("20", "twenty", True), ("5", "5 per cent", True)])
def test_a_figure_beside_another_one(figure, text, there):
    assert Q.present((figure,), text) == there


@law_library
@pytest.mark.parametrize("question,ref", [
    ("underwriting 100 percent hona chahiye kya", "Reg 260(1)"), ("does the issue have to be 100% underwritten?", "Reg 260(1)"),
    ("bank finance must be tied up for 75% of the project", "Reg 230(1)(e)"), ("क्या 200 आवंटी जरूरी हैं?", "Reg 268(1)"),
    ("क्या दो सौ आवंटी जरूरी हैं?", "Reg 268(1)"), ("Is it true that general corporate purposes can go up to 20%?", "Reg 230(2)"),
    ("सामान्य कॉर्पोरेट उद्देश्य की अधिकतम सीमा कितनी है?", "Reg 230(2)")])
def test_a_question_with_a_figure_leads_to_its_rule(question, ref):
    first = law().search(question)["lanes"]["law"][0]
    assert ref in (first["ref"], *first["refs"]) or first["ref"].startswith(ref), first["ref"]


@law_library
@pytest.mark.parametrize("question", ["regulation 999", "what does regulation 777 say", "100 percent", "20%", "एक सौ बीस", "10 crore rupees"])
def test_a_number_alone_is_no_subject(question):
    got = law().search(question)
    assert not got["answerable"] and ("regulation" in question or "A number alone" in got["why"])


@law_library
def test_a_question_without_any_subject_is_not_called_a_number():
    got = law().search("What can we do?")
    assert not got["answerable"] and "number" not in got["why"]


# ------------------------------------------------------------------ what has to be done

@pytest.mark.parametrize("question", [
    "क्या विज्ञापन देना चाहिए?", "क्या हमें रजिस्ट्रार नियुक्त करना पड़ता है?", "निगरानी एजेंसी कब नियुक्त करनी पड़ती है?", "क्या हमें अंडरराइटिंग करनी होगी?",
    "जाहिरात द्यावी लागते का?", "आम्हाला मॉनिटरिंग एजन्सी नेमायला पाहिजे का?", "અમારે જાહેરાત આપવી પડે?", "મોનિટરિંગ એજન્સી હોવી જોઈએ?", "আমাদের কি বিজ্ঞাপন দিতে হবে?",
    "আন্ডাররাইটিং কি লাগবে?", "நாங்கள் விளம்பரம் கொடுக்க வேண்டுமா?", "మేము ప్రకటన ఇవ్వాలా?", "అండర్‌రైటింగ్ కావాలా?", "ನಾವು ಜಾಹೀರಾತು ನೀಡಬೇಕೇ?", "ഞങ്ങൾ പരസ്യം നൽകണോ?",
    "ਕੀ ਸਾਨੂੰ ਇਸ਼ਤਿਹਾਰ ਦੇਣਾ ਚਾਹੀਦਾ ਹੈ?", "ਕੀ ਅੰਡਰਰਾਈਟਿੰਗ ਕਰਨੀ ਪੈਂਦੀ ਹੈ?", "ଆମକୁ ବିଜ୍ଞାପନ ଦେବାକୁ ପଡ଼ିବ କି?", "kya hume vigyapan dena chahiye", "monitoring agency rakhni padti hai kya", "underwriting karna hoga kya"])
def test_asking_whether_something_must_be_done(question):
    assert read(question).must


@pytest.mark.parametrize("question", [
    "किन अखबारों में विज्ञापन देना चाहिए?", "કયા અખબારોમાં જાહેરાત આપવી પડે?", "কোন কাগজে বিজ্ঞাপন দিতে হবে?", "எந்த செய்தித்தாள்களில் விளம்பரம் கொடுக்க வேண்டும்?", "ఏ పత్రికల్లో ప్రకటన ఇవ్వాలి?",
    "ಯಾವ ಪತ್ರಿಕೆಗಳಲ್ಲಿ ಜಾಹೀರಾತು ನೀಡಬೇಕು?", "ഏത് പത്രങ്ങളിൽ പരസ്യം നൽകണം?", "kaun se akhbar me ad dena chahiye", "कंपनी का राजस्व कितना है?", "हमारे निदेशक कौन हैं?", "पड़ोसी कंपनी का नाम"])
def test_asking_which_or_how_much_is_another_question(question):
    assert not read(question).must


# ------------------------------------------------------------------ small words

@pytest.mark.parametrize("question,barred", [
    ("compliance officer kaun ban sakta hai", False), ("company public kaise banti hai", False), ("kya promoter par ban laga hai", True), ("director par ban hai to kya hoga", True)])
def test_hindi_ban_can_mean_become(question, barred):
    assert ("debarred" in read(question).words) == barred


@pytest.mark.parametrize("question", [
    "Is it true that promoters must keep 20%?", "Can you tell me whether promoters must keep 20%?", "I heard that promoters must keep 20%",
    "Our banker says that promoters must keep 20%", "Please, I would like to know if promoters must keep 20%", "do you know if promoters must keep 20%"])
def test_the_way_a_question_begins_is_not_what_it_is_about(question):
    assert read(question).subject.rstrip("?") == "promoters must keep 20%"


@pytest.mark.parametrize("question", ["True and fair view of the accounts", "Tell the exchange about a delay", "Is it a true and adequate disclosure?", "Do you know"])
def test_a_beginning_that_says_something_is_kept(question):
    assert read(question).subject == question


@pytest.mark.parametrize("question", ["main board par kaise jaye", "koi bhi promoter apne share bech sakta hai", "sirf ek saal ka lock-in hai kya", "zyada paisa kahan jayega"])
def test_hindi_in_latin_letters_is_recognised(question):
    assert read(question).language == "hi-Latn"
