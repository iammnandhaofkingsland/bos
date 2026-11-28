"""The offline understanding engine on the hackathon brief's own sentences and their Indian-language cousins."""
import pytest

from app.nlu.rules import parse

CASES = [
    ("Ramesh took 10 kg rice and 5 litres oil on credit.", "en", "sale", "Ramesh", ["10 kg Rice", "5 l Cooking Oil"], None, "credit"),
    ("Sold 100 bags of UltraTech cement to Ramesh Builders on credit for forty-two thousand rupees.", "en", "sale", "Ramesh Builders", ["100 bag UltraTech cement"], 42000, "credit"),
    ("Sharma Stores ordered 20 Coke crates and 10 biscuit cartons.", "en", "order", "Sharma Stores", ["20 crate Coca-Cola", "10 carton Biscuits"], None, None),
    ("Completed 500 shirts for the export order.", "en", "production", None, ["500 Shirts"], None, None),
    ("Ramesh ko 20 cement bags becha, amount twenty thousand.", "hi", "sale", "Ramesh", ["20 bag Cement"], 20000, None),
    ("Ramesh ne 500 rupaye diye", "hi", "payment_in", "Ramesh", [], 500, "cash"),
    ("Suresh paid 2000 by UPI", "en", "payment_in", "Suresh", [], 2000, "upi"),
    ("Paid 3500 electricity bill", "en", "expense", None, [], 3500, "cash"),
    ("Bought 50 kg sugar from Gupta Traders for 2000 on credit", "en", "purchase", "Gupta Traders", ["50 kg Sugar"], 2000, "credit"),
    ("Gupta Traders ko 5000 diye", "hi", "payment_out", "Gupta Traders", [], 5000, "cash"),
    ("Paid Gupta Traders 5000", "en", "payment_out", "Gupta Traders", [], 5000, "cash"),
    ("Sold 3 strips Dolo 650 to Apollo Pharmacy on credit", "en", "sale", "Apollo Pharmacy", ["3 strip Dolo 650"], None, "credit"),
    ("रमेश को 20 बोरी सीमेंट उधार दिया", "hi", "sale", "Ramesh", ["20 bag Cement"], None, "credit"),
    ("रमेश ने 500 रुपये दिए", "hi", "payment_in", "Ramesh", [], 500, "cash"),
    ("ರಮೇಶ್‌ಗೆ 10 ಕೆಜಿ ಅಕ್ಕಿ ಸಾಲ", "kn", "sale", "Ramesh", ["10 kg Rice"], None, "credit"),
    ("ரமேஷுக்கு 5 கிலோ சர்க்கரை கடன்", "ta", "sale", "Ramesh", ["5 kg Sugar"], None, "credit"),
    ("రమేష్‌కి 10 కిలో బియ్యం అప్పు", "te", "sale", "Ramesh", ["10 kg Rice"], None, "credit"),
    ("രമേശിന് 2 ലിറ്റർ എണ്ണ കടം", "ml", "sale", "Ramesh", ["2 l Cooking Oil"], None, "credit"),
    ("রমেশকে 5 কেজি চাল বাকিতে", "bn", "sale", "Ramesh", ["5 kg Rice"], None, "credit"),
    ("रमेशला 10 किलो साखर उधारी दिली", "mr", "sale", "Ramesh", ["10 kg Sugar"], None, "credit"),
    ("Ramesh ko 2 kilo tel aur 5 kilo chawal udhaar", "hi", "sale", "Ramesh", ["2 kg Cooking Oil", "5 kg Rice"], None, "credit"),
    ("5 kg onion damaged", "en", "stock_adjust", None, ["5 kg Onion"], None, None),
    ("Ramesh took 2 kg sugar worth 90, paid 50", "en", "sale", "Ramesh", ["2 kg Sugar"], 90, "credit"),
]


@pytest.mark.parametrize("text,lang,typ,party,items,amount,mode", CASES)
def test_rules_engine(text, lang, typ, party, items, amount, mode):
    a = parse(text, lang).actions[0]
    got = [f"{i.qty:g} {i.unit + ' ' if i.unit else ''}{i.name}" for i in a.items]
    assert (a.type, a.party, got, a.amount) == (typ, party, items, amount)
    if mode:
        assert a.payment_mode == mode


def test_shipment():
    a = parse("Truck KA01AB1234 completed delivery in Hyderabad.").actions[0]
    assert (a.type, a.vehicle, a.location, a.status) == ("shipment", "KA01AB1234", "Hyderabad", "delivered")


@pytest.mark.parametrize("text,metric,subject", [("How much does Ramesh owe?", "party_balance", "Ramesh"),
                                                 ("Ramesh ka kitna baaki hai?", "party_balance", "Ramesh"),
                                                 ("Aaj kitna sale hua?", "sales_today", None), ("What's low on stock?", "low_stock", None),
                                                 ("Kitna chawal bacha hai?", "stock_level", "Rice"), ("Who owes me the most?", "outstanding", None),
                                                 ("Which medicines are expiring soon?", "expiring", None)])
def test_questions(text, metric, subject):
    a = parse(text).actions[0]
    assert (a.type, a.metric, a.subject) == ("query", metric, subject)


def test_catalogue_aware_service_sale():
    a = parse("AC service for Mehta Residence, 1200 rupees, paid by UPI", "en", "services", {"ac service": "AC Service"}).actions[0]
    assert (a.type, a.items[0].name, a.amount, a.payment_mode) == ("sale", "AC Service", 1200, "upi")


def test_party_matching_ignores_generic_business_words():
    from app.agents.resolve import _score
    assert _score("Prakash Constructions", "Sri Sai Constructions", []) < 76       # different firm: new party
    assert _score("Sai Constructions", "Sri Sai Constructions", []) >= 88
    assert _score("Sharma", "Sharma Distributors", []) >= 88
    assert 76 <= _score("Constructions", "Sri Sai Constructions", []) < 88          # ask which one


def test_kannada_dative_credit_and_verb_order():
    from app.nlu.rules import parse
    a = parse("ರಮೇಶ್‌ಗೆ 5 ಕೆಜಿ ಅಕ್ಕಿ ಸಾಲಕ್ಕೆ ಕೊಟ್ಟೆ", "kn", "kirana").actions[0]
    assert (a.type, a.party, a.items[0].name, a.payment_mode) == ("sale", "Ramesh", "Rice", "credit")


def test_native_script_questions():
    from app.nlu.rules import parse
    cases = [("ಎಷ್ಟು ಸ್ಟಾಕ್ ಕಡಿಮೆ ಇದೆ?", "kn", "low_stock"), ("இன்று எவ்வளவு லாபம்?", "ta", "profit_today"),
             ("ఈ రోజు అమ్మకాలు ఎంత?", "te", "sales_today"), ("আজ কত বিক্রি হলো?", "bn", "sales_today"),
             ("आज किती नफा झाला?", "mr", "profit_today"), ("ರಮೇಶ್ ಎಷ್ಟು ಬಾಕಿ ಕೊಡಬೇಕು?", "kn", "party_balance")]
    for text, lang, metric in cases:
        a = parse(text, lang, "kirana").actions[0]
        assert (a.type, a.metric) == ("query", metric), text


def test_factory_output_with_done_and_named_order():
    from app.nlu.rules import parse
    a = parse("Domestic order 200 trousers done today", "en", "manufacturing").actions[0]
    assert (a.type, a.reference, a.items[0].qty) == ("production", "Domestic order", 200)


def test_earn_is_a_sales_question():
    from app.nlu.rules import parse
    a = parse("How much did I earn today?", "en", "services").actions[0]
    assert (a.type, a.metric) == ("query", "sales_today")


def test_firm_names_containing_product_words_stay_whole():
    from app.nlu.rules import parse
    a = parse("Bought 100 bags cement from Karnataka Cement Agencies on credit", "en", "construction").actions[0]
    assert (a.type, a.party) == ("purchase", "Karnataka Cement Agencies")


def test_devanagari_names_are_written_the_everyday_way():
    from app.nlu.translit import name_to_latin
    assert name_to_latin("राजू") == "Raju" and name_to_latin("रमेश कुमार") == "Ramesh Kumar"


import pytest  # noqa: E402

_MATRIX = [
    ("kn", "ರಮೇಶ್ 500 ರೂಪಾಯಿ ಕೊಟ್ಟರು", "payment_in"), ("ta", "ரமேஷ் 500 ரூபாய் கொடுத்தார்", "payment_in"),
    ("te", "రమేష్ 500 రూపాయలు ఇచ్చాడు", "payment_in"), ("ml", "രമേശ് 500 രൂപ തന്നു", "payment_in"),
    ("mr", "रमेशने 500 रुपये दिले", "payment_in"), ("bn", "রমেশ 500 টাকা দিল", "payment_in"),
    ("ml", "രമേശിന് 5 കിലോ അരി കടമായി കൊടുത്തു", "sale"), ("mr", "रमेशला 5 किलो तांदूळ उधार दिले", "sale"),
    ("bn", "রমেশকে 5 কেজি চাল বাকিতে দিলাম", "sale"),
    ("kn", "ಕರೆಂಟ್ ಬಿಲ್ 1850 ಕಟ್ಟಿದೆ", "expense"), ("ta", "மின்சார கட்டணம் 1850 செலுத்தினேன்", "expense"),
    ("te", "కరెంట్ బిల్లు 1850 కట్టాను", "expense"), ("ml", "കറന്റ് ബിൽ 1850 അടച്ചു", "expense"),
    ("mr", "वीज बिल 1850 भरले", "expense"), ("bn", "বিদ্যুৎ বিল 1850 দিলাম", "expense"),
    ("kn", "ಅಂಗಡಿ ಬಾಡಿಗೆ 15000 ಕಟ್ಟಿದೆ", "expense"), ("te", "జీతం 12000 చెల్లించాను", "expense"),
]


@pytest.mark.parametrize("lang,text,kind", _MATRIX)
def test_every_script_payments_credit_sales_and_expenses(lang, text, kind):
    from app.nlu.rules import parse
    a = parse(text, lang, "kirana").actions[0]
    assert a.type == kind, text
    if kind == "payment_in":
        assert a.party == "Ramesh" and a.amount == 500
    if kind == "sale":
        assert (a.party, a.items[0].name, a.payment_mode) == ("Ramesh", "Rice", "credit")


def test_tamil_names_starting_with_s():
    from app.nlu.rules import parse
    assert parse("சுரேஷ் 500 ரூபாய் UPI மூலம் கொடுத்தார்", "ta", "kirana").actions[0].party == "Suresh"
