"""Vocabulary that lets BOS understand how Indian businesses actually talk.

* UNITS: every way people say a unit -> canonical unit
* GOODS: canonical item -> aliases across 8 languages (romanised + native script),
  plus a per-language display name used in spoken replies
* MODES: payment mode words
"""
from __future__ import annotations

UNITS: dict[str, str] = {
    # weight
    "kg": "kg", "kgs": "kg", "kilo": "kg", "kilos": "kg", "kilogram": "kg", "kilograms": "kg", "kilogramme": "kg",
    "किलो": "kg", "ಕೆಜಿ": "kg", "கிலோ": "kg", "కిలో": "kg", "കിലോ": "kg", "কেজি": "kg", "ಕಿಲೋ": "kg",
    "g": "g", "gm": "g", "gms": "g", "gram": "g", "grams": "g", "ग्राम": "g",
    "quintal": "quintal", "quintals": "quintal", "kwintal": "quintal", "क्विंटल": "quintal",
    "ton": "ton", "tons": "ton", "tonne": "ton", "tonnes": "ton", "टन": "ton",
    # volume
    "l": "l", "ltr": "l", "ltrs": "l", "litre": "l", "litres": "l", "liter": "l", "liters": "l", "lit": "l",
    "लीटर": "l", "ಲೀಟರ್": "l", "லிட்டர்": "l", "లీటర్": "l", "ലിറ്റർ": "l", "লিটার": "l",
    "ml": "ml", "millilitre": "ml",
    # count
    "bag": "bag", "bags": "bag", "bori": "bag", "boriya": "bag", "boriyan": "bag", "बोरी": "bag", "बैग": "bag",
    "sack": "bag", "sacks": "bag", "ಚೀಲ": "bag", "மூட்டை": "bag", "బస్తా": "bag", "bastha": "bag",
    "crate": "crate", "crates": "crate", "peti": "crate", "पेटी": "crate", "tray": "crate",
    "carton": "carton", "cartons": "carton", "case": "carton", "cases": "carton",
    "box": "box", "boxes": "box", "dabba": "box", "dabbe": "box", "डिब्बा": "box", "डिब्बे": "box",
    "packet": "packet", "packets": "packet", "pkt": "packet", "pkts": "packet", "pack": "packet", "packs": "packet", "पैकेट": "packet",
    "bottle": "bottle", "bottles": "bottle", "botal": "bottle", "बोतल": "bottle",
    "piece": "pcs", "pieces": "pcs", "pc": "pcs", "pcs": "pcs", "nag": "pcs", "नग": "pcs", "पीस": "pcs", "units": "pcs", "unit": "pcs",
    "dozen": "dozen", "dozens": "dozen", "darjan": "dozen", "दर्जन": "dozen",
    "strip": "strip", "strips": "strip", "स्ट्रिप": "strip",
    "meter": "m", "meters": "m", "metre": "m", "metres": "m", "mtr": "m", "mtrs": "m", "मीटर": "m",
    "roll": "roll", "rolls": "roll", "bundle": "bundle", "bundles": "bundle", "bale": "bale", "bales": "bale",
    "trip": "trip", "trips": "trip", "load": "load", "loads": "load", "truck": "load",
    "brass": "brass", "cft": "cft", "m": "m",
    # the same units in the six other scripts
    "ಪೆಟ್ಟಿ": "crate", "ಪೆಟ್ಟಿಗೆ": "crate", "பெட்டி": "crate", "பெட்டிகள்": "crate", "పెట్టె": "crate", "పెట్టెలు": "crate",
    "പെട്ടി": "crate", "पेट्या": "crate", "क्रेट": "crate", "ক্রেট": "crate", "পেটি": "crate",
    "पोती": "bag", "पोत्या": "bag", "ചാക്ക്": "bag", "বস্তা": "bag", "బస్తాలు": "bag", "ಚೀಲಗಳು": "bag", "மூட்டைகள்": "bag",
    "ಮೀಟರ್": "m", "மீட்டர்": "m", "మీటర్": "m", "మీటర్లు": "m", "മീറ്റർ": "m", "मीटर्स": "m", "মিটার": "m",
    "ಸ್ಟ್ರಿಪ್": "strip", "ஸ்ட்ரிப்": "strip", "స్ట్రిప్": "strip", "స్ట్రిప్పులు": "strip", "സ്ട്രിപ്പ്": "strip", "स्ट्रिप्स": "strip", "স্ট্রিপ": "strip",
    "ಕಾರ್ಟನ್": "carton", "கார்ட்டன்": "carton", "కార్టన్": "carton", "കാർട്ടൺ": "carton", "कार्टन": "carton", "কার্টন": "carton",
}

# Canonical good -> (aliases, display names by language). Aliases are matched case-insensitively.
GOODS: dict[str, dict] = {
    "Rice": {"aliases": ["rice", "chawal", "chaawal", "chaval", "चावल", "akki", "ಅಕ್ಕಿ", "arisi", "அரிசி", "biyyam", "బియ్యం", "ari", "അരി", "tandul", "तांदूळ", "chal", "চাল"],
             "display": {"hi": "चावल", "kn": "ಅಕ್ಕಿ", "ta": "அரிசி", "te": "బియ్యం", "ml": "അരി", "mr": "तांदूळ", "bn": "চাল"}},
    "Sugar": {"aliases": ["sugar", "cheeni", "chini", "shakkar", "चीनी", "शक्कर", "sakkare", "ಸಕ್ಕರೆ", "sarkarai", "சர்க்கரை", "chakkera", "చక్కెర", "panjasara", "പഞ്ചസാര", "sakhar", "साखर", "চিনি"],
              "display": {"hi": "चीनी", "kn": "ಸಕ್ಕರೆ", "ta": "சர்க்கரை", "te": "చక్కెర", "ml": "പഞ്ചസാര", "mr": "साखर", "bn": "চিনি"}},
    "Cooking Oil": {"aliases": ["oil", "cooking oil", "tel", "तेल", "enne", "ಎಣ್ಣೆ", "ennai", "எண்ணெய்", "nune", "నూనె", "enna", "എണ്ണ", "তেল", "refined oil", "sunflower oil"],
                    "display": {"hi": "तेल", "kn": "ಎಣ್ಣೆ", "ta": "எண்ணெய்", "te": "నూనె", "ml": "എണ്ണ", "mr": "तेल", "bn": "তেল"}},
    "Wheat Atta": {"aliases": ["atta", "aata", "wheat flour", "flour", "आटा", "godhi hittu", "ಗೋಧಿ ಹಿಟ್ಟು", "gothumai maavu", "கோதுமை மாவு", "godhuma pindi", "గోధుమ పిండి", "gothambu podi", "ഗോതമ്പ് പൊടി", "kanik", "कणिक", "pith", "আটা"],
                   "display": {"hi": "आटा", "kn": "ಗೋಧಿ ಹಿಟ್ಟು", "ta": "கோதுமை மாவு", "te": "గోధుమ పిండి", "ml": "ഗോതമ്പ് പൊടി", "mr": "कणिक", "bn": "আটা"}},
    "Toor Dal": {"aliases": ["dal", "daal", "toor dal", "toor", "arhar", "दाल", "अरहर", "bele", "ಬೇಳೆ", "togari bele", "paruppu", "பருப்பு", "pappu", "పప్పు", "parippu", "പരിപ്പ്", "डाळ", "ডাল", "tur dal"],
                 "display": {"hi": "दाल", "kn": "ಬೇಳೆ", "ta": "பருப்பு", "te": "పప్పు", "ml": "പരിപ്പ്", "mr": "डाळ", "bn": "ডাল"}},
    "Salt": {"aliases": ["salt", "namak", "नमक", "uppu", "ಉಪ್ಪು", "உப்பு", "ఉప్పు", "ഉപ്പ്", "meeth", "मीठ", "nun", "লবণ"],
             "display": {"hi": "नमक", "kn": "ಉಪ್ಪು", "ta": "உப்பு", "te": "ఉప్పు", "ml": "ഉപ്പ്", "mr": "मीठ", "bn": "লবণ"}},
    "Milk": {"aliases": ["milk", "doodh", "dudh", "दूध", "haalu", "ಹಾಲು", "paal", "பால்", "paalu", "పాలు", "പാൽ", "দুধ"],
             "display": {"hi": "दूध", "kn": "ಹಾಲು", "ta": "பால்", "te": "పాలు", "ml": "പാൽ", "mr": "दूध", "bn": "দুধ"}},
    "Tea Powder": {"aliases": ["tea", "tea powder", "chai", "chai patti", "chaay", "चाय", "चायपत्ती", "chaha", "चहा", "চা", "tea leaves"],
                   "display": {"hi": "चायपत्ती", "mr": "चहा पावडर", "bn": "চা পাতা"}},
    "Eggs": {"aliases": ["egg", "eggs", "anda", "ande", "अंडा", "अंडे", "motte", "ಮೊಟ್ಟೆ", "muttai", "முட்டை", "guddu", "గుడ్డు", "mutta", "മുട്ട", "andi", "अंडी", "dim", "ডিম"],
             "display": {"hi": "अंडे", "kn": "ಮೊಟ್ಟೆ", "ta": "முட்டை", "te": "గుడ్లు", "ml": "മുട്ട", "mr": "अंडी", "bn": "ডিম"}},
    "Onion": {"aliases": ["onion", "onions", "pyaaz", "pyaj", "pyaz", "प्याज", "eerulli", "ಈರುಳ್ಳಿ", "vengayam", "வெங்காயம்", "ullipaya", "ఉల్లిపాయ", "ulli", "ഉള്ളി", "kanda", "कांदा", "peyaj", "পেঁয়াজ"],
              "display": {"hi": "प्याज", "kn": "ಈರುಳ್ಳಿ", "ta": "வெங்காயம்", "te": "ఉల్లిపాయ", "ml": "ഉള്ളി", "mr": "कांदा", "bn": "পেঁয়াজ"}},
    "Potato": {"aliases": ["potato", "potatoes", "aloo", "alu", "आलू", "alugadde", "ಆಲೂಗಡ್ಡೆ", "urulaikizhangu", "உருளைக்கிழங்கு", "bangaladumpa", "బంగాళదుంప", "urulakizhangu", "ഉരുളക്കിഴങ്ങ്", "batata", "बटाटा", "আলু"],
               "display": {"hi": "आलू", "kn": "ಆಲೂಗಡ್ಡೆ", "ta": "உருளைக்கிழங்கு", "te": "బంగాళదుంప", "ml": "ഉരുളക്കിഴങ്ങ്", "mr": "बटाटा", "bn": "আলু"}},
    "Soap": {"aliases": ["soap", "sabun", "साबुन", "sopu", "ಸೋಪು", "சோப்பு", "సబ్బు", "സോപ്പ്", "साबण", "সাবান"],
             "display": {"hi": "साबुन", "mr": "साबण", "bn": "সাবান"}},
    "Biscuits": {"aliases": ["ಬಿಸ್ಕತ್ತು", "ಬಿಸ್ಕೆಟ್", "பிஸ்கட்", "బిస్కెట్", "బిస్కెట్లు", "ബിസ്കറ്റ്", "बिस्किट", "बिस्किटे", "বিস্কুট", "biscuit", "biscuits", "biskut", "बिस्कुट", "parle g", "parle-g", "marie"], "display": {"hi": "बिस्कुट", "kn": "ಬಿಸ್ಕತ್ತು", "ta": "பிஸ்கட்", "te": "బిస్కెట్లు", "ml": "ബിസ്കറ്റ്", "mr": "बिस्किटे", "bn": "বিস্কুট"}},
    "Cement": {"aliases": ["सिमेंट", "cement", "siment", "सीमेंट", "ಸಿಮೆಂಟ್", "சிமெண்ட்", "సిమెంట్", "സിമന്റ്", "সিমেন্ট", "ultratech", "ultra tech", "acc", "ambuja", "ramco", "dalmia", "shree cement", "opc", "ppc"],
               "display": {"hi": "सीमेंट", "kn": "ಸಿಮೆಂಟ್", "ta": "சிமெண்ட்", "te": "సిమెంట్", "ml": "സിമന്റ്", "mr": "सिमेंट", "bn": "সিমেন্ট"}},
    "TMT Steel Bar": {"aliases": ["steel", "tmt", "tmt bar", "tmt bars", "saria", "sariya", "सरिया", "rod", "rods", "steel rod", "kambi", "ಕಂಬಿ", "கம்பி", "కడ్డీ"], "display": {"hi": "सरिया"}},
    "River Sand": {"aliases": ["sand", "ret", "reti", "रेत", "ಮರಳು", "maral", "மணல்", "isuka", "ఇసుక", "manal", "മണൽ", "vaalu", "वाळू", "বালি", "m sand", "msand"], "display": {"hi": "रेत", "ta": "மணல்", "kn": "ಮರಳು"}},
    "Bricks": {"aliases": ["brick", "bricks", "eent", "eet", "ईंट", "itta", "ಇಟ್ಟಿಗೆ", "sengal", "செங்கல்", "itukalu", "ఇటుకలు", "ishtika", "ഇഷ്ടിക", "vit", "वीट", "ইট"], "display": {"hi": "ईंट"}},
    "Coca-Cola": {"aliases": ["कोक", "ಕೋಕ್", "கோக்", "కోక్", "കോക്ക്", "কোক", "कोल्ड ड्रिंक", "coke", "coca cola", "coca-cola", "cola", "cold drink", "thums up", "pepsi", "sprite"], "display": {"hi": "कोक", "kn": "ಕೋಕ್", "ta": "கோக்", "te": "కోక్", "ml": "കോക്ക്", "mr": "कोक", "bn": "কোক"}},
    "Shirts": {"aliases": ["ഷർട്ട്", "শার্ট", "చొక్కాలు", "சட்டைகள்", "ಶರ್ಟ್‌ಗಳು", "shirt", "shirts", "kameez", "कमीज", "शर्ट", "ಶರ್ಟ್", "சட்டை", "చొక్కా"], "display": {"hi": "शर्ट", "kn": "ಶರ್ಟ್", "ta": "சட்டை", "te": "చొక్కాలు", "ml": "ഷർട്ട്", "mr": "शर्ट", "bn": "শার্ট"}},
    "Cotton Fabric": {"aliases": ["ಬಟ್ಟೆ", "துணி", "బట్ట", "బట్టలు", "തുണി", "कापड", "কাপড়", "কাপড", "fabric", "cloth", "kapda", "kapada", "कपड़ा", "cotton", "cotton fabric", "than", "थान"], "display": {"hi": "कपड़ा", "kn": "ಬಟ್ಟೆ", "ta": "துணி", "te": "బట్ట", "ml": "തുണി", "mr": "कापड", "bn": "কাপড়"}},
    "Sarees": {"aliases": ["साड्या", "चीरलु", "సారీ", "చీరలు", "சேலைகள்", "ಸೀರೆಗಳು", "saree", "sarees", "sari", "saris", "साड़ी", "ಸೀರೆ", "சேலை", "చీర", "സാരി", "शाडी", "শাড়ি"], "display": {"hi": "साड़ी", "kn": "ಸೀರೆ", "ta": "சேலை", "te": "చీరలు", "ml": "സാരി", "mr": "साड्या", "bn": "শাড়ি"}},
    "Paracetamol 500": {"aliases": ["paracetamol", "paracetamol 500", "crocin", "calpol", "pcm"], "display": {}},
    "Dolo 650": {"aliases": ["डोलो", "ಡೋಲೊ", "ಡೋಲೋ", "டோலோ", "డోలో", "ഡോളോ", "ডোলো", "dolo", "dolo 650", "paracetamol 650"], "display": {"hi": "डोलो 650", "kn": "ಡೋಲೊ 650", "ta": "டோலோ 650", "te": "డోలో 650", "ml": "ഡോളോ 650", "mr": "डोलो 650", "bn": "ডোলো 650"}},
    "Cough Syrup": {"aliases": ["cough syrup", "syrup", "benadryl", "khansi ki dawai"], "display": {"hi": "खांसी की दवा"}},
    "Amoxicillin 500": {"aliases": ["amoxicillin", "amoxicillin 500", "amox", "mox", "mox 500"], "display": {}},
    "Notebook": {"aliases": ["notebook", "notebooks", "note book", "copy", "ನೋಟ್‌ಬುಕ್", "ನೋಟ್ಬುಕ್", "நோட்டு", "நோட்டுப்புத்தகம்", "నోట్‌బుక్", "నోట్‌బుక్‌లు", "నోట్బుక్", "നോട്ട്ബുക്ക്", "वही", "वह्या", "कॉपी", "খাতা"], "display": {"hi": "कॉपी", "kn": "ನೋಟ್\u200cಬುಕ್", "ta": "நோட்டுப்புத்தகம்", "te": "నోట్\u200cబుక్", "ml": "നോട്ട്ബുക്ക്", "mr": "वही", "bn": "খাতা"}},
    "Ball Pen": {"aliases": ["pen", "pens", "ball pen", "ಪೆನ್", "ಪೆನ್ನು", "பேனா", "పెన్ను", "పెన్నులు", "പേന", "पेन", "পেন", "কলম"], "display": {"hi": "पेन", "kn": "ಪೆನ್", "ta": "பேனா", "te": "పెన్ను", "ml": "പേന", "mr": "पेन", "bn": "পেন"}},
    "School Bag": {"aliases": ["school bag", "ಬ್ಯಾಗ್", "பேக்", "బ్యాగ్", "బ్యాగులు", "ബാഗ്", "बॅग", "ব্যাগ"], "display": {"hi": "स्कूल बैग", "kn": "ಸ್ಕೂಲ್ ಬ್ಯಾಗ್", "ta": "ஸ்கூல் பேக்", "te": "స్కూల్ బ్యాగ్", "ml": "സ്കൂൾ ബാഗ്", "mr": "स्कूल बॅग", "bn": "স্কুল ব্যাগ"}},
    "Water Bottle": {"aliases": ["water bottle", "ವಾಟರ್ ಬಾಟಲ್", "தண்ணீர் பாட்டில்", "వాటర్ బాటిల్", "വാട്ടർ ബോട്ടിൽ", "पाण्याची बाटली", "জলের বোতল"], "display": {}},
    "Diesel": {"aliases": ["diesel", "डीजल"], "display": {"hi": "डीज़ल", "kn": "ಡೀಸೆಲ್", "ta": "டீசல்", "te": "డీజిల్", "ml": "ഡീസൽ", "mr": "डिझेल", "bn": "ডিজেল"}},
}

MODE_WORDS: dict[str, list[str]] = {
    "credit": ["credit", "on credit", "udhaar", "udhar", "udhari", "उधार", "उधारी", "baaki", "baki", "khata", "khaate", "account",
               "ಸಾಲ", "saala", "ಸಾಲದಲ್ಲಿ", "ಸಾಲಕ್ಕೆ", "saalakke", "ಸಾಲವಾಗಿ", "கடனுக்கு", "అప్పుకు", "കടത്തിൽ", "ধারে", "கடன்", "கடனில்", "kadan", "అప్పు", "అప్పుగా", "appu", "കടം", "കടമായി", "kadam", "বাকি", "বাকিতে", "baakite", "बाकी", "उधारीवर", "udhari"],
    "cash": ["cash", "nakad", "nagad", "naqad", "नकद", "नगद", "रोख", "rokh", "ನಗದು", "ரொக்கம்", "నగదు", "പണം", "নগদ"],
    "upi": ["upi", "gpay", "google pay", "phonepe", "phone pe", "paytm", "bhim", "online", "qr", "scan"],
    "bank": ["bank", "neft", "rtgs", "imps", "cheque", "check", "transfer", "बैंक", "चेक"],
}

MODE_LABEL = {
    "en": {"cash": "cash", "upi": "UPI", "credit": "credit", "bank": "bank"},
    "hi": {"cash": "नकद", "upi": "UPI", "credit": "उधार", "bank": "बैंक"},
    "kn": {"cash": "ನಗದು", "upi": "UPI", "credit": "ಸಾಲ", "bank": "ಬ್ಯಾಂಕ್"},
    "ta": {"cash": "ரொக்கம்", "upi": "UPI", "credit": "கடன்", "bank": "வங்கி"},
    "te": {"cash": "నగదు", "upi": "UPI", "credit": "అప్పు", "bank": "బ్యాంక్"},
    "ml": {"cash": "പണം", "upi": "UPI", "credit": "കടം", "bank": "ബാങ്ക്"},
    "mr": {"cash": "रोख", "upi": "UPI", "credit": "उधार", "bank": "बँक"},
    "bn": {"cash": "নগদ", "upi": "UPI", "credit": "বাকি", "bank": "ব্যাংক"},
}

UNIT_LABEL = {
    "hi": {"kg": "किलो", "l": "लीटर", "bag": "बोरी", "crate": "पेटी", "carton": "कार्टन", "box": "डिब्बे", "packet": "पैकेट", "pcs": "नग", "dozen": "दर्जन", "bottle": "बोतल", "m": "मीटर", "strip": "स्ट्रिप", "ton": "टन", "roll": "रोल", "trip": "ट्रिप", "job": "काम"},
    "mr": {"kg": "किलो", "l": "लिटर", "bag": "पोती", "pcs": "नग", "m": "मीटर", "crate": "पेट्या", "carton": "कार्टन", "box": "डबे", "packet": "पाकिटे", "dozen": "डझन", "bottle": "बाटल्या", "strip": "स्ट्रिप", "ton": "टन", "roll": "रोल", "trip": "ट्रिप", "job": "काम"},
    "kn": {"kg": "ಕೆಜಿ", "l": "ಲೀಟರ್", "bag": "ಚೀಲ", "pcs": "ಸಂಖ್ಯೆ", "crate": "ಪೆಟ್ಟಿಗೆ", "carton": "ಕಾರ್ಟನ್", "box": "ಡಬ್ಬಿ", "packet": "ಪ್ಯಾಕೆಟ್", "dozen": "ಡಜನ್", "bottle": "ಬಾಟಲ್", "m": "ಮೀಟರ್", "strip": "ಸ್ಟ್ರಿಪ್", "ton": "ಟನ್", "roll": "ರೋಲ್", "trip": "ಟ್ರಿಪ್", "job": "ಕೆಲಸ"},
    "ta": {"kg": "கிலோ", "l": "லிட்டர்", "bag": "மூட்டை", "pcs": "எண்ணிக்கை", "crate": "பெட்டி", "carton": "கார்ட்டன்", "box": "டப்பா", "packet": "பாக்கெட்", "dozen": "டஜன்", "bottle": "பாட்டில்", "m": "மீட்டர்", "strip": "ஸ்ட்ரிப்", "ton": "டன்", "roll": "ரோல்", "trip": "பயணம்", "job": "வேலை"},
    "te": {"kg": "కిలో", "l": "లీటర్", "bag": "బస్తా", "pcs": "సంఖ్య", "crate": "పెట్టెలు", "carton": "కార్టన్", "box": "డబ్బా", "packet": "ప్యాకెట్", "dozen": "డజను", "bottle": "సీసా", "m": "మీటర్", "strip": "స్ట్రిప్", "ton": "టన్ను", "roll": "రోల్", "trip": "ట్రిప్", "job": "పని"},
    "ml": {"kg": "കിലോ", "l": "ലിറ്റർ", "bag": "ചാക്ക്", "pcs": "എണ്ണം", "crate": "പെട്ടി", "carton": "കാർട്ടൺ", "box": "പെട്ടി", "packet": "പാക്കറ്റ്", "dozen": "ഡസൻ", "bottle": "കുപ്പി", "m": "മീറ്റർ", "strip": "സ്ട്രിപ്പ്", "ton": "ടൺ", "roll": "റോൾ", "trip": "ട്രിപ്പ്", "job": "ജോലി"},
    "bn": {"kg": "কেজি", "l": "লিটার", "bag": "বস্তা", "pcs": "টি", "crate": "ক্রেট", "carton": "কার্টন", "box": "বাক্স", "packet": "প্যাকেট", "dozen": "ডজন", "bottle": "বোতল", "m": "মিটার", "strip": "স্ট্রিপ", "ton": "টন", "roll": "রোল", "trip": "ট্রিপ", "job": "কাজ"},
}


def build_alias_index() -> dict[str, str]:
    idx: dict[str, str] = {}
    for canonical, data in GOODS.items():
        idx[canonical.lower()] = canonical
        for a in data["aliases"]:
            idx[a.lower()] = canonical
    return idx


ALIAS_INDEX = build_alias_index()


def display_name(canonical: str, lang: str) -> str:
    data = GOODS.get(canonical)
    if data and lang in data.get("display", {}):
        return data["display"][lang]
    return canonical


def unit_label(unit: str | None, lang: str) -> str:
    if not unit:
        return ""
    return UNIT_LABEL.get(lang, {}).get(unit, unit)
