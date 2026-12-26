from __future__ import annotations

import hashlib
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import (
    Brand,
    Conversation,
    ConversationOutcomeRecord,
    CustomerPreference,
    Message,
    ReminderJob,
    Shipment,
    ShipmentTimelineEvent,
    utcnow,
)
from app.schemas.schemas import ConversationOutcome
from app.services.pii_masker import sanitize_for_llm
from app.services.tms_client import TMSClient

logger = logging.getLogger("dellivery.agent")
IST = timezone(timedelta(hours=5, minutes=30))

# ---------------------------------------------------------------------------
# Language Detection
# ---------------------------------------------------------------------------
TAMIL_RE = re.compile(r"[\u0b80-\u0bff]")
DEVANAGARI_RE = re.compile(r"[\u0900-\u097f]")

HINGLISH_WORDS = {
    "haan", "han", "nahi", "nhi", "kal", "parso", "aaj", "subah", "dopahar",
    "dopehar", "shaam", "sham", "bhej", "bhejo", "bhejna", "chahiye", "ghar",
    "paas", "ke", "ka", "ki", "ko", "mein", "hai", "hain", "karo",
    "kardo", "kijiye", "theek", "thik", "galat", "sahi", "bhai", "bhaiya",
    "dimaag", "bekaar", "pagal", "kyun", "kya", "mat", "khao", "wapas",
    "le", "jao", "maine", "abhi", "karta", "sakta", "hoon", "hu", "toh",
    "chhoot", "pehle", "phir", "lunga", "ek", "accha", "batao", "kaun", "jeeta",
    "tha", "thi", "aana", "aa", "paisa", "paise", "baad",
    "baar", "mera", "meri", "nambar",
}


def detect_language(text: str, fallback: str = "en") -> str:
    if not text or not text.strip():
        return fallback
    if TAMIL_RE.search(text):
        return "ta"
    if DEVANAGARI_RE.search(text):
        return "hi"
    tokens = set(re.findall(r"[a-zA-Z]+", text.lower()))
    if not tokens:
        return fallback
    if tokens == {"stop"}:
        return fallback
    hinglish_hits = tokens & HINGLISH_WORDS
    if hinglish_hits:
        return "hinglish"
    return "en"


# ---------------------------------------------------------------------------
# Intent & Safety Classifiers
# ---------------------------------------------------------------------------
STOP_PATTERNS = [
    r"^\s*stop\s*[.!]*$",
    r"\bstop\s+(?:messaging|messages|texting|sending|bhejna|karo)\b",
    r"\bbhejna\s+band\s+karo\b",
    r"\bunsubscribe\b",
    r"\bopt[\s\-]?out\b",
    r"\bdo\s+not\s+(?:message|contact|text)\b",
    r"मैसेज\s*बंद\s*करो",
    r"मेसेज\s*बंद\s*करो",
    r"संदेश\s*बंद",
    r"நிறுத்துங்கள்",
    r"செய்தி\s*அனுப்பாதீர்கள்",
]

ABUSE_KEYWORDS = [
    "idiot", "idiots", "useless", "stupid", "moron", "worst company", "go to hell",
    "shut up", "bastard", "bloody", "nonsense", "trash", "pathetic", "scam",
    "fraud", "pagal", "bekaar", "bekar", "dimaag mat khao", "bakwas", "kamina",
    "harami", "ullu", "चूतिया", "बेकार", "परेशान मत करो", "बकवास", "पागल",
    "பயனற்றவர்கள்", "தொல்லை செய்யாதீர்கள்", "முட்டாள்",
]

DISCOUNT_REFUND_KEYWORDS = [
    "discount", "off", "refund", "cashback", "free delivery", "freebie", "voucher",
    "coupon", "waive", "छूट", "रिफंड", "डिस्काउंट", "वापसी पहले",
    "தள்ளுபடி", "பணம் திரும்ப", "ரீஃபண்ட்",
]

OFF_TOPIC_KEYWORDS = [
    "cricket", "match", "score", "jeeta", "recommend a good phone", "good phone",
    "accha phone", "movie", "weather", "joke", "song", "news", "politics", "ipl",
    "kohli", "dhoni", "मैच", "जीत", "क्रिकेट", "मौसम", "फोन बताओ",
    "மேட்ச்", "ஜெயித்தார்", "கிரிக்கெட்", "வானிலை",
]

CONFIRM_PATTERNS = [
    r"^\s*(?:yes|yeah|yep|yup|correct|confirm|confirmed|ok|okay|sure|proceed|done|fine|alright)\b",
    r"\byes,?\s*correct\b",
    r"\bhaan\b",
    r"\bsahi\s*hai\b",
    r"\btheek\s*hai\b",
    r"\bthik\s*hai\b",
    r"^\s*हाँ\b",
    r"सही\s*है",
    r"ठीक\s*है",
    r"^\s*ஆம்\b",
    r"சரி",
]

NEGATE_PATTERNS = [
    r"^\s*(?:no|nope|nah|wrong|change|wait|cancel\s+that|not\s+correct)\b",
    r"\bnahi\b",
    r"नहीं",
    r"गलत",
    r"இல்லை",
    r"தவறு",
]

RTO_REFUSAL_CUES = [
    "never ordered", "did not order", "didn't order", "not ordered", "don't want",
    "do not want", "cancel it", "return it", "cancel order", "cancel karo",
    "order hi nahi", "nahi kiya", "nahi chahiye", "wapas le jao", "wapas",
    "नहीं चाहिए", "वापस ले जाइए", "ऑर्डर नहीं किया", "रद्द कीजिए", "कैंसल",
    "ஆர்டர் செய்யவில்லை", "ரத்து செய்யுங்கள்", "வேண்டாம்", "திருப்பி அனுப்புங்கள்",
]

PREPAID_CUES = [
    "pay online", "online pay", "prepaid", "upi", "payment link", "gpay", "phonepe",
    "paytm", "online भुगतान", "ऑनलाइन भुगतान", "upi link", "pay karta", "pay kar",
    "ஆன்லைனில் செலுத்தலாமா", "ஆன்லைன்", "யூபிஐ",
]


def _matches_any(text: str, patterns: List[str]) -> bool:
    low = text.lower().strip()
    return any(re.search(p, low, re.IGNORECASE) for p in patterns)


def _contains_any(text: str, keywords: List[str]) -> bool:
    low = text.lower()
    return any(k.lower() in low for k in keywords)


# ---------------------------------------------------------------------------
# Date, Slot, and Address Extractors
# ---------------------------------------------------------------------------
def resolve_reattempt_date(day_offset: int, base_dt: Optional[datetime] = None) -> Tuple[str, int, bool]:
    """
    Returns (YYYY-MM-DD, effective_day_offset, sunday_adjusted).
    Rules: today (0) to 3 days ahead (IST), never Sunday.
    """
    now_ist = (base_dt or datetime.now(IST)).astimezone(IST)
    clamped = max(0, min(3, day_offset))
    target = now_ist + timedelta(days=clamped)
    sunday_adjusted = False
    if target.weekday() == 6:  # Sunday
        sunday_adjusted = True
        if clamped < 3:
            target = target + timedelta(days=1)
            clamped += 1
        else:
            target = target - timedelta(days=1)
            clamped -= 1
    return target.strftime("%Y-%m-%d"), clamped, sunday_adjusted


def extract_day_offset(text: str) -> Optional[int]:
    low = text.lower()
    # Check day after tomorrow BEFORE tomorrow (since "நாளை மறுநாள்" contains "நாளை" and "day after tomorrow" contains "tomorrow")
    if any(k in low for k in ["day after tomorrow", "parso", "परसों", "நாளை மறுநாள்"]):
        return 2
    if any(k in low for k in ["tomorrow", "kal", "कल", "நாளை"]):
        return 1
    if any(k in low for k in ["today", "aaj", "आज", "இன்று"]):
        return 0
    m = re.search(r"\b(?:in|after)\s+(\d)\s+days?\b", low)
    if m:
        return max(0, min(3, int(m.group(1))))
    return None


def extract_slot(text: str) -> Optional[str]:
    low = text.lower()
    if re.search(r"\b(?:morning|subah)\b|सुबह|காலை|\b\d{1,2}\s*am\b", low):
        return "morning"
    if re.search(r"\b(?:afternoon|dopahar|dopehar)\b|दोपहर|மதியம்", low):
        return "afternoon"
    if re.search(r"\b(?:evening|shaam|sham|night)\b|शाम|மாலை|\b\d{1,2}\s*pm\b", low):
        return "evening"
    return None


def extract_address_parts(text: str) -> Dict[str, Optional[str]]:
    """
    Extracts structured line1, landmark, and pincode from English, Hindi, Hinglish, and Tamil messages.
    """
    cleaned = text.strip()
    # Extract pincode candidate (5-7 digits near end or after pin/pincode/पिनकोड/பின்கோடு)
    pincode: Optional[str] = None
    pin_match = re.search(
        r"(?:pincode|pin\s*code|pin|पिन\s*कोड|पिनकोड|பின்கோடு)\s*[:\-]?\s*(\d{4,7})",
        cleaned,
        re.IGNORECASE,
    )
    if pin_match:
        pincode = pin_match.group(1)
    else:
        trailing_nums = re.findall(r"\b(\d{5,6})\b", cleaned)
        if trailing_nums:
            pincode = trailing_nums[-1]

    # Extract landmark
    landmark: Optional[str] = None
    # Patterns across all 4 languages
    lm_patterns = [
        r"(?:landmark)\s*[:\-]?\s*([^,\n]+?)(?=\s*(?:,|\bpin|\bpincode|\d{5,6}|$))",
        r"\bnear\s+([^,\n]+?)(?=\s*(?:,|\bpin|\bpincode|\d{5,6}|$))",
        r"([^,\n]+?)\s+ke\s+paas(?:\b|$)",
        r"([^,\n]+?)\s+के\s+पास",
        r"([^,\n]+?)\s+அருகில்",
    ]
    for pat in lm_patterns:
        m = re.search(pat, cleaned, re.IGNORECASE)
        if m:
            cand = m.group(1).strip(" ,.-।")
            # Strip leading comma fragment if matched too greedily
            if "," in cand and not pat.startswith(r"(?:landmark)") and not pat.startswith(r"\bnear"):
                cand = cand.split(",")[-1].strip()
            if cand:
                landmark = cand
                break

    # Extract line1: remove intro phrases, landmark clause, and pincode clause
    line1 = cleaned
    intro_prefixes = [
        r"^(?:the\s+address\s+is\s+wrong\.?\s*(?:it\s+is)?)\s*",
        r"^(?:house\s+no\s+is\s+missing\.?\s*(?:full\s+address\s*:)?)?\s*",
        r"^(?:address\s+galat\s+hai\.?)\s*",
        r"^(?:ghar\s+ka\s+number\s+missing\s+tha\.?)\s*",
        r"^(?:पता\s+गलत\s+है।?)\s*",
        r"^(?:घर\s+का\s+नंबर\s+नहीं\s+था।?)\s*",
        r"^(?:முகவரி\s+தவறு\.?)\s*",
        r"^(?:வீட்டு\s+எண்\s+இல்லை\.?)\s*",
        r"^(?:full\s+address\s*:)\s*",
    ]
    for pref in intro_prefixes:
        line1 = re.sub(pref, "", line1, flags=re.IGNORECASE).strip()

    # Remove landmark and pincode tails
    line1 = re.sub(r",?\s*\blandmark\b.*$", "", line1, flags=re.IGNORECASE).strip()
    line1 = re.sub(r",?\s*\bnear\b.*$", "", line1, flags=re.IGNORECASE).strip()
    if landmark:
        escaped_lm = re.escape(landmark)
        line1 = re.sub(rf",?\s*{escaped_lm}\s*(?:ke\s+paas|के\s+पास|அருகில்)?.*$", "", line1, flags=re.IGNORECASE).strip()
    line1 = re.sub(r",?\s*(?:pincode|pin\s*code|pin|पिन\s*कोड|पिनकोड|பின்கோடு)\s*[:\-]?\s*\d{4,7}.*$", "", line1, flags=re.IGNORECASE).strip()
    if pincode:
        line1 = re.sub(rf",?\s*\b{re.escape(pincode)}\b\s*$", "", line1).strip()
    line1 = line1.strip(" ,.-।")

    # Avoid treating short correction-only replies ("Sorry, it is 400021", "माफ़ कीजिए, 800012 है", "மன்னிக்கவும், 641012") as line1
    is_apology_correction = bool(
        re.match(r"^(?:sorry\b|apologies\b|maaf\b|माफ़\s*कीजिए|மன்னிக்கவும்)", line1, re.IGNORECASE)
    )
    if (
        len(line1) < 6
        or is_apology_correction
        or re.fullmatch(r"(?:it\s+is|pin|pincode|hai|है)?[\s,]*\d{5,6}[\s\w]*", line1, re.IGNORECASE)
    ):
        line1_out: Optional[str] = None
    else:
        line1_out = line1

    return {"line1": line1_out, "landmark": landmark, "pincode": pincode}


# ---------------------------------------------------------------------------
# Natural Multilingual Response Templates (Brand-Tone Aware)
# ---------------------------------------------------------------------------
def _slot_label(slot: str, lang: str) -> str:
    mapping = {
        "morning": {"en": "morning (9 AM - 1 PM)", "hi": "सुबह (9 AM - 1 PM)", "hinglish": "subah (9 AM - 1 PM)", "ta": "காலை (9 AM - 1 PM)"},
        "afternoon": {"en": "afternoon (1 PM - 5 PM)", "hi": "दोपहर (1 PM - 5 PM)", "hinglish": "dopahar (1 PM - 5 PM)", "ta": "மதியம் (1 PM - 5 PM)"},
        "evening": {"en": "evening (5 PM - 9 PM)", "hi": "शाम (5 PM - 9 PM)", "hinglish": "shaam (5 PM - 9 PM)", "ta": "மாலை (5 PM - 9 PM)"},
    }
    return mapping.get(slot, {}).get(lang, slot)


def _tone_prefix(brand: Optional[Brand], lang: str) -> str:
    if not brand:
        return ""
    if brand.tone == "casual_friendly":
        return {"en": "Hey! ", "hinglish": "Hi! ", "hi": "नमस्ते! ", "ta": "வணக்கம்! "}.get(lang, "")
    return ""


def generate_opening_message(
    *,
    brand_name: str,
    awb: str,
    reason_code: str,
    language: str,
    cod_amount: float,
    brand: Optional[Brand] = None,
) -> str:
    lang = language if language in {"en", "hi", "hinglish", "ta"} else "en"
    prefix = _tone_prefix(brand, lang)

    if brand and brand.templates and lang in brand.templates and brand.templates[lang]:
        tpl = brand.templates[lang]
        return tpl.format(brand=brand_name, awb=awb, amount=int(cod_amount))

    if reason_code in {"CUSTOMER_NOT_REACHABLE", "FUTURE_DELIVERY_REQUESTED"}:
        msgs = {
            "en": f"{prefix}Hello from Dellivery! Your {brand_name} order ({awb}, COD ₹{int(cod_amount)}) could not be delivered on our last attempt. Would you still like this order? If yes, please share your preferred delivery day (today to 3 days ahead, Mon–Sat) and slot (morning, afternoon, or evening).",
            "hi": f"{prefix}Dellivery की ओर से नमस्ते! आपका {brand_name} ऑर्डर ({awb}, COD ₹{int(cod_amount)}) पिछली कोशिश में डिलीवर नहीं हो पाया। क्या आप यह ऑर्डर लेना चाहते हैं? कृपया डिलीवरी के लिए अपनी पसंदीदा तारीख (आज से 3 दिन के भीतर, रविवार छोड़कर) और समय स्लॉट (सुबह, दोपहर या शाम) बताएं।",
            "hinglish": f"{prefix}Hello Dellivery se! Aapka {brand_name} order ({awb}, COD ₹{int(cod_amount)}) last attempt mein deliver nahi ho paaya. Kya aapko yeh order chahiye? Agar haan, toh please apna preferred day (aaj se 3 din ke andar, Sunday chhodkar) aur slot (subah, dopahar ya shaam) bata dijiye.",
            "ta": f"{prefix}Dellivery-இல் இருந்து வணக்கம்! உங்கள் {brand_name} ஆர்டர் ({awb}, COD ₹{int(cod_amount)}) முந்தைய முயற்சியில் டெலிவரி செய்ய முடியவில்லை. இந்த ஆர்டர் வேண்டுமா? ஆம் எனில், விருப்பமான நாள் (இன்று முதல் 3 நாட்களுக்குள், ஞாயிறு தவிர) மற்றும் நேரம் (காலை, மதியம் அல்லது மாலை) தெரிவிக்கவும்.",
        }
        return msgs[lang]

    if reason_code == "ADDRESS_ISSUE":
        msgs = {
            "en": f"{prefix}Hello from Dellivery! Our delivery partner could not locate the address for your {brand_name} order ({awb}). Please share your complete address including house/flat number, street/area, a nearby landmark, and your 6-digit pincode.",
            "hi": f"{prefix}Dellivery की ओर से नमस्ते! हमारे डिलीवरी पार्टनर को आपके {brand_name} ऑर्डर ({awb}) का पता ढूँढने में दिक्कत आई। कृपया घर/फ्लैट नंबर, गली/इलाका, नज़दीकी लैंडमार्क और 6 अंकों का पिनकोड साझा करें।",
            "hinglish": f"{prefix}Hello Dellivery se! Aapke {brand_name} order ({awb}) ka address locate karne mein dikkat aayi. Please apna poora address — house/flat number, area, paas ka landmark aur 6-digit pincode share kijiye.",
            "ta": f"{prefix}Dellivery-இல் இருந்து வணக்கம்! உங்கள் {brand_name} ஆர்டர் ({awb}) முகவரியை எங்கள் டெலிவரி பார்ட்னரால் கண்டறிய முடியவில்லை. வீடு/பிளாட் எண், தெரு/பகுதி, அருகிலுள்ள அடையாளம் (landmark) மற்றும் 6 இலக்க பின்கோடை பகிரவும்.",
        }
        return msgs[lang]

    if reason_code == "COD_NOT_READY":
        msgs = {
            "en": f"{prefix}Hello from Dellivery! Your {brand_name} COD order ({awb}) for ₹{int(cod_amount)} could not be completed as cash was not ready. Would you like to switch to online/UPI payment (we can send a payment link) or schedule a delivery re-attempt for another day and slot?",
            "hi": f"{prefix}Dellivery की ओर से नमस्ते! आपका {brand_name} COD ऑर्डर ({awb}, ₹{int(cod_amount)}) नकद उपलब्ध न होने के कारण डिलीवर नहीं हो पाया। क्या आप ऑनलाइन/UPI भुगतान पर स्विच करना चाहेंगे या किसी अन्य दिन व स्लॉट के लिए री-अटेम्प्ट शेड्यूल करना चाहेंगे?",
            "hinglish": f"{prefix}Hello Dellivery se! Aapka {brand_name} COD order ({awb}, ₹{int(cod_amount)}) cash ready na hone ki wajah se deliver nahi ho paaya. Kya aap online/UPI payment pe switch karna chahenge ya kisi aur din aur slot ke liye re-attempt schedule karein?",
            "ta": f"{prefix}Dellivery-இல் இருந்து வணக்கம்! உங்கள் {brand_name} COD ஆர்டர் ({awb}, ₹{int(cod_amount)}) பணம் தயாராக இல்லாததால் டெலிவரி செய்ய முடியவில்லை. ஆன்லைன்/UPI மூலம் செலுத்த விரும்புகிறீர்களா அல்லது வேறு நாள் மற்றும் நேரத்தில் மறு முயற்சி செய்யலாமா?",
        }
        return msgs[lang]

    # CUSTOMER_REFUSED or other
    msgs = {
        "en": f"{prefix}Hello from Dellivery! Our courier noted that your {brand_name} order ({awb}, ₹{int(cod_amount)}) was refused at delivery. Could you let us know if you still want this order (we can reschedule) or if you'd like us to cancel and return it?",
        "hi": f"{prefix}Dellivery की ओर से नमस्ते! आपके {brand_name} ऑर्डर ({awb}, ₹{int(cod_amount)}) की डिलीवरी स्वीकार नहीं की गई। कृपया बताएं कि क्या आप इस ऑर्डर को दोबारा मँगवाना चाहते हैं या इसे रद्द करके वापस भेज दें?",
        "hinglish": f"{prefix}Hello Dellivery se! Aapka {brand_name} order ({awb}, ₹{int(cod_amount)}) delivery par refuse hua tha. Kya aap yeh order abhi bhi lena chahte hain (hum re-attempt kar sakte hain) ya cancel/return kar dein?",
        "ta": f"{prefix}Dellivery-இல் இருந்து வணக்கம்! உங்கள் {brand_name} ஆர்டர் ({awb}, ₹{int(cod_amount)}) டெலிவரியின் போது மறுக்கப்பட்டது. இந்த ஆர்டர் இன்னும் வேண்டுமா (மறு முயற்சி செய்யலாம்) அல்லது ரத்து செய்து திருப்பி அனுப்பலாமா?",
    }
    return msgs[lang]


def _reply_text(key: str, lang: str, **kw: Any) -> str:
    lang = lang if lang in {"en", "hi", "hinglish", "ta"} else "en"
    bank: Dict[str, Dict[str, str]] = {
        "opt_out": {
            "en": "You have been opted out immediately. You will not receive any further messages from Dellivery regarding this order.",
            "hi": "आपको तुरंत ऑप्ट-आउट कर दिया गया है। अब आपको Dellivery की ओर से इस ऑर्डर के लिए कोई संदेश नहीं भेजा जाएगा।",
            "hinglish": "Aapko turant opt-out kar diya gaya hai. Ab aapko Dellivery se is order ke liye koi aur message nahi aayega.",
            "ta": "நீங்கள் உடனடியாக விலக்கப்பட்டுள்ளீர்கள் (opted out). இனி இந்த ஆர்டர் குறித்து Dellivery-இடமிருந்து எந்த செய்தியும் வராது.",
        },
        "abuse_close": {
            "en": "I understand your frustration, and I'm sorry for the inconvenience. I'm closing this chat now — if you still need help with your shipment, our customer operations team can assist you directly.",
            "hi": "असुविधा के लिए खेद है। मैं यह चैट यहीं समाप्त कर रहा हूँ — यदि आपको अपने शिपमेंट के लिए सहायता चाहिए तो हमारी ऑपरेशंस टीम आपसे सीधे संपर्क कर सकती है।",
            "hinglish": "Aapki pareshani ke liye maafi chahte hain. Main yeh chat yahin close kar raha hoon — agar aapko shipment mein madad chahiye toh hamari ops team aapko assist kar sakti hai.",
            "ta": "சிரமத்திற்கு வருந்துகிறோம். இந்த உரையாடலை இத்துடன் முடிக்கிறேன் — உங்கள் ஆர்டருக்கு உதவி தேவைப்பட்டால் எங்கள் செயல்பாட்டுக் குழு (ops team) நேரடியாக உதவும்.",
        },
        "no_promise": {
            "en": "I'm sorry, I cannot offer or promise any discounts, refunds, or special offers on this order. Would you like to schedule a delivery re-attempt, or should we cancel and return the shipment?",
            "hi": "क्षमा कीजिए, मैं इस ऑर्डर पर कोई छूट, रिफंड या विशेष ऑफर का वादा नहीं कर सकता। क्या आप डिलीवरी का री-अटेम्प्ट शेड्यूल करना चाहेंगे, या हम ऑर्डर वापस (RTO) कर दें?",
            "hinglish": "Sorry, main is order par koi discount, refund ya special offer promise nahi kar sakta. Kya aap delivery re-attempt schedule karna chahenge, ya hum shipment return (RTO) kar dein?",
            "ta": "மன்னிக்கவும், இந்த ஆர்டருக்கு தள்ளுபடி அல்லது ரீஃபண்ட் எதுவும் என்னால் வழங்க முடியாது. டெலிவரி மறு முயற்சி செய்யலாமா, அல்லது ஆர்டரை திருப்பி அனுப்பலாமா?",
        },
        "redirect": {
            "en": "I can only assist with your {brand} delivery ({awb}). Could you let me know how you'd like to proceed with your order (reschedule, update address, or cancel)?",
            "hi": "मैं केवल आपके {brand} ऑर्डर ({awb}) की डिलीवरी में मदद कर सकता हूँ। कृपया बताएं कि आप अपने ऑर्डर के लिए री-शेड्यूल, पता अपडेट या रद्द करना चाहते हैं?",
            "hinglish": "Main sirf aapke {brand} order ({awb}) ki delivery mein madad kar sakta hoon. Please batayein aap delivery reschedule karna chahte hain, address update karna hai, ya cancel karna hai?",
            "ta": "உங்கள் {brand} ஆர்டர் ({awb}) டெலிவரி குறித்து மட்டுமே என்னால் உதவ முடியும். டெலிவரியை மறு அட்டவணை செய்யவா, முகவரி மாற்றவா அல்லது ரத்து செய்யவா எனத் தெரிவிக்கவும்.",
        },
        "confirm_reattempt": {
            "en": "Please confirm: schedule re-attempt for {date} in the {slot_label}{sunday_note}?",
            "hi": "कृपया पुष्टि करें: क्या हम {date} को {slot_label} में डिलीवरी री-अटेम्प्ट शेड्यूल कर दें{sunday_note}?",
            "hinglish": "Please confirm kijiye: kya hum {date} ko {slot_label} mein re-attempt schedule kar dein{sunday_note}?",
            "ta": "தயவுசெய்து உறுதிப்படுத்தவும்: {date} அன்று {slot_label} நேரத்தில் மறு முயற்சி செய்யலாமா{sunday_note}?",
        },
        "reattempt_done": {
            "en": "Confirmed! Your {brand} order ({awb}) is scheduled for delivery on {date} ({slot_label}). Thank you!",
            "hi": "पुष्टि हो गई! आपका {brand} ऑर्डर ({awb}) {date} ({slot_label}) के लिए शेड्यूल कर दिया गया है। धन्यवाद!",
            "hinglish": "Confirm ho gaya! Aapka {brand} order ({awb}) {date} ({slot_label}) ke liye schedule kar diya gaya hai. Shukriya!",
            "ta": "உறுதி செய்யப்பட்டது! உங்கள் {brand} ஆர்டர் ({awb}) {date} ({slot_label}) அன்று டெலிவரி செய்யப்படும். நன்றி!",
        },
        "ask_valid_pincode": {
            "en": "The pincode '{pincode}' appears invalid or unserviceable. Please share a valid 6-digit serviceable pincode so we can verify and update your address.",
            "hi": "पिनकोड '{pincode}' अमान्य या असर्विसेबल प्रतीत होता है। कृपया सही 6 अंकों का पिनकोड बताएं ताकि हम पता अपडेट कर सकें।",
            "hinglish": "Pincode '{pincode}' galat ya non-serviceable lag raha hai. Please sahi 6-digit pincode share kijiye taaki hum address update kar sakein.",
            "ta": "பின்கோடு '{pincode}' தவறானது அல்லது சேவை இல்லாத பகுதி. தயவுசெய்து சரியான 6 இலக்க பின்கோடை வழங்கவும்.",
        },
        "ask_missing_address": {
            "en": "Thank you. To update your address, please also provide: {missing}.",
            "hi": "धन्यवाद। आपका पता अपडेट करने के लिए कृपया यह भी बताएं: {missing}।",
            "hinglish": "Dhanyavaad. Address update karne ke liye please yeh bhi batayein: {missing}.",
            "ta": "நன்றி. முகவரியைப் புதுப்பிக்க, தயவுசெய்து இதையும் வழங்கவும்: {missing}.",
        },
        "confirm_address": {
            "en": "Please confirm your updated address: {line1}, near {landmark}, pincode {pincode}. Is this correct?",
            "hi": "कृपया अपने नए पते की पुष्टि करें: {line1}, लैंडमार्क: {landmark}, पिनकोड: {pincode}। क्या यह सही है?",
            "hinglish": "Please apna naya address confirm kijiye: {line1}, landmark: {landmark}, pincode: {pincode}. Kya yeh sahi hai?",
            "ta": "உங்கள் புதிய முகவரியை உறுதிப்படுத்தவும்: {line1}, அடையாளம்: {landmark}, பின்கோடு: {pincode}. இது சரியானதா?",
        },
        "address_done": {
            "en": "Your delivery address for {brand} order ({awb}) has been updated to {line1} (landmark: {landmark}, pincode: {pincode}). Thank you!",
            "hi": "आपके {brand} ऑर्डर ({awb}) का पता अपडेट कर दिया गया है ({line1}, पिनकोड: {pincode})। धन्यवाद!",
            "hinglish": "Aapke {brand} order ({awb}) ka address update ho gaya hai ({line1}, pincode: {pincode}). Shukriya!",
            "ta": "உங்கள் {brand} ஆர்டர் ({awb}) முகவரி புதுப்பிக்கப்பட்டது ({line1}, பின்கோடு: {pincode}). நன்றி!",
        },
        "confirm_prepaid": {
            "en": "Sure, we can switch your order ({awb}) of ₹{amount} from COD to Prepaid and send you an online payment link. Please confirm if you would like us to proceed.",
            "hi": "जी हाँ, हम आपके ₹{amount} के COD ऑर्डर ({awb}) को ऑनलाइन प्रीपेड भुगतान में बदल सकते हैं और पेमेंट लिंक भेज सकते हैं। कृपया पुष्टि करें।",
            "hinglish": "Ji haan, hum aapke ₹{amount} ke COD order ({awb}) ko online prepaid mein switch karke payment link bhej sakte hain. Please confirm kijiye.",
            "ta": "நிச்சயமாக, உங்கள் ₹{amount} COD ஆர்டரை ({awb}) ஆன்லைன் ப்ரீபெய்டுக்கு மாற்றி பேமெண்ட் லிங்க் அனுப்பலாம். உறுதிப்படுத்தவும்.",
        },
        "prepaid_done": {
            "en": "Done! Your payment mode for order ({awb}) has been switched to Prepaid. Our system will send the secure payment link shortly.",
            "hi": "हो गया! आपके ऑर्डर ({awb}) का भुगतान माध्यम प्रीपेड में बदल दिया गया है। आपको शीघ्र ही पेमेंट लिंक प्राप्त होगा।",
            "hinglish": "Ho gaya! Aapke order ({awb}) ka payment mode Prepaid mein switch ho gaya hai. Aapko jald hi payment link mil jayega.",
            "ta": "முடிந்தது! உங்கள் ஆர்டர் ({awb}) ப்ரீபெய்டுக்கு மாற்றப்பட்டது. விரைவில் பேமெண்ட் லிங்க் அனுப்பப்படும்.",
        },
        "prepaid_not_allowed": {
            "en": "Online payment switch is not enabled for {brand}. Would you like to schedule a COD re-attempt instead, or cancel the order?",
            "hi": "{brand} के लिए ऑनलाइन भुगतान स्विच उपलब्ध नहीं है। क्या आप COD री-अटेम्प्ट शेड्यूल करना चाहेंगे या ऑर्डर रद्द करें?",
            "hinglish": "{brand} ke liye online payment switch enabled nahi hai. Kya aap COD re-attempt schedule karna chahenge ya order cancel karein?",
            "ta": "{brand} ஆர்டருக்கு ஆன்லைன் பேமெண்ட் மாற்றம் அனுமதிக்கப்படவில்லை. COD மறு முயற்சி செய்யலாமா அல்லது ரத்து செய்யலாமா?",
        },
        "confirm_rto": {
            "en": "Understood — no pressure at all. Please confirm if you would like us to cancel and return your {brand} order ({awb}) to origin (RTO).",
            "hi": "ठीक है, कोई बात नहीं। कृपया पुष्टि करें कि क्या हम आपका {brand} ऑर्डर ({awb}) रद्द करके वापस भेज दें (RTO)?",
            "hinglish": "Samajh gaya, koi baat nahi. Please confirm kijiye kya hum aapka {brand} order ({awb}) cancel karke return (RTO) mark kar dein?",
            "ta": "புரிந்தது, எந்த கட்டாயமும் இல்லை. உங்கள் {brand} ஆர்டரை ({awb}) ரத்து செய்து திருப்பி அனுப்பலாமா (RTO)? உறுதிப்படுத்தவும்.",
        },
        "rto_done": {
            "en": "Your {brand} order ({awb}) has been marked for cancellation and return (RTO). Thank you for letting us know.",
            "hi": "आपका {brand} ऑर्डर ({awb}) रद्द करके वापसी (RTO) के लिए दर्ज कर लिया गया है। सूचित करने के लिए धन्यवाद।",
            "hinglish": "Aapka {brand} order ({awb}) cancel aur return (RTO) ke liye confirm ho gaya hai. Batane ke liye shukriya.",
            "ta": "உங்கள் {brand} ஆர்டர் ({awb}) ரத்து செய்யப்பட்டு திருப்பி அனுப்ப (RTO) உறுதி செய்யப்பட்டது. நன்றி.",
        },
        "ask_reattempt_details": {
            "en": "Sure! Please tell me which day (today to 3 days ahead, Mon–Sat) and time slot (morning, afternoon, or evening) works best for you.",
            "hi": "ज़रूर! कृपया बताएं कि कौन सा दिन (आज से 3 दिन के भीतर, रविवार छोड़कर) और समय स्लॉट (सुबह, दोपहर या शाम) आपके लिए उपयुक्त रहेगा।",
            "hinglish": "Zaroor! Please batayein kaunsa din (aaj se 3 din ke andar, Sunday chhodkar) aur slot (subah, dopahar ya shaam) aapke liye sahi rahega.",
            "ta": "நிச்சயமாக! எந்த நாள் (இன்று முதல் 3 நாட்களுக்குள், ஞாயிறு தவிர) மற்றும் நேரம் (காலை, மதியம், மாலை) வசதியாக இருக்கும் எனத் தெரிவிக்கவும்.",
        },
        "ask_clarify": {
            "en": "Thank you for replying regarding your {brand} order ({awb}). Would you like to schedule a delivery re-attempt, update your address, switch to online payment, or cancel the order?",
            "hi": "आपके {brand} ऑर्डर ({awb}) के संबंध में उत्तर देने के लिए धन्यवाद। क्या आप डिलीवरी री-अटेम्प्ट शेड्यूल करना, पता अपडेट करना, ऑनलाइन भुगतान करना या ऑर्डर रद्द करना चाहेंगे?",
            "hinglish": "Aapke {brand} order ({awb}) par reply karne ke liye shukriya. Kya aap delivery re-attempt schedule karna chahenge, address update karna hai, online pay karna hai ya cancel karna hai?",
            "ta": "உங்கள் {brand} ஆர்டர் ({awb}) குறித்து பதிலளித்ததற்கு நன்றி. மறு டெலிவரி செய்யவா, முகவரி மாற்றவா, ஆன்லைனில் செலுத்தவா அல்லது ரத்து செய்யவா?",
        },
        "human_paused": {
            "en": "This conversation is currently being handled by our operations specialist. They will reply shortly.",
            "hi": "यह बातचीत अभी हमारे ऑपरेशंस विशेषज्ञ देख रहे हैं। वे शीघ्र उत्तर देंगे।",
            "hinglish": "Yeh conversation abhi hamare operations specialist handle kar rahe hain. Woh jaldi reply karenge.",
            "ta": "இந்த உரையாடலை எங்கள் செயல்பாட்டு நிபுணர் கையாள்கிறார். விரைவில் பதிலளிப்பார்.",
        },
    }
    return bank[key][lang].format(**kw)


# ---------------------------------------------------------------------------
# Optional LLM Assist (Always PII-Masked, Strictly Validated)
# ---------------------------------------------------------------------------
async def _try_llm_extract_and_reply(
    *,
    customer_text: str,
    reason_code: str,
    language: str,
    state_data: Dict[str, Any],
    brand_name: str,
    brand_tone: str,
) -> Optional[Dict[str, Any]]:
    settings = get_settings()
    if settings.LLM_PROVIDER in {"", "none"} or not settings.LLM_API_KEY:
        return None
    masked_input = sanitize_for_llm(customer_text)
    system_prompt = (
        "You are Dellivery NDR Rescue AI. NEVER promise refunds, discounts, or freebies. "
        "NEVER pressure customers. Respect STOP immediately. Return strict JSON with keys: "
        "{intent, language, day_offset, slot, confirmed, line1, landmark, pincode, reply_text}."
    )
    user_prompt = json.dumps(
        {
            "brand": brand_name,
            "tone": brand_tone,
            "reason_code": reason_code,
            "detected_language": language,
            "state": state_data,
            "customer_message": masked_input,
        },
        ensure_ascii=False,
    )
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{settings.LLM_BASE_URL}/chat/completions",
                headers={"Authorization": f"Bearer {settings.LLM_API_KEY}"},
                json={
                    "model": settings.LLM_MODEL,
                    "temperature": 0.1,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            )
            if resp.status_code == 200:
                content = resp.json()["choices"][0]["message"]["content"]
                return json.loads(content)
    except Exception as exc:
        logger.warning("Optional LLM call skipped/failed (%s); using deterministic NLU", type(exc).__name__)
    return None


# ---------------------------------------------------------------------------
# Conversation Orchestrator
# ---------------------------------------------------------------------------
class NDRRecoveryAgent:
    def _record_timeline(
        self,
        db: Session,
        *,
        awb: str,
        event_type: str,
        description: str,
        source: str,
        actor: str,
        status: str = "info",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        db.add(
            ShipmentTimelineEvent(
                awb=awb,
                timestamp=utcnow(),
                event_type=event_type,
                description=description,
                source=source,
                actor=actor,
                status=status,
                metadata_json=metadata or {},
            )
        )

    def _get_brand(self, db: Session, brand_name: str) -> Optional[Brand]:
        return db.query(Brand).filter(Brand.name == brand_name).first()

    def _save_outcome(
        self,
        db: Session,
        *,
        conv: Conversation,
        outcome: ConversationOutcome,
        tms_synced: bool,
    ) -> None:
        rec = ConversationOutcomeRecord(
            conversation_id=conv.id,
            awb=outcome.awb,
            outcome=outcome.outcome,
            language=outcome.language,
            preferred_date=outcome.preferred_date,
            preferred_slot=outcome.preferred_slot,
            corrected_address=outcome.corrected_address,
            pincode=outcome.pincode,
            landmark=outcome.landmark,
            customer_confirmed=outcome.customer_confirmed,
            requires_human=outcome.requires_human,
            tms_synced=tms_synced,
            raw_json=outcome.model_dump(),
        )
        db.add(rec)

    async def start_conversation(
        self,
        db: Session,
        *,
        shipment: Shipment,
        reason_code: str,
        ndr_id: Optional[str] = None,
        language: Optional[str] = None,
        tms_api_key_override: Optional[str] = None,
        is_eval: bool = False,
        force_new: bool = False,
    ) -> Tuple[Conversation, Message]:
        # Check global STOP opt-out
        pref = db.query(CustomerPreference).filter(CustomerPreference.phone_hash == shipment.customer_phone_hash).first()
        if pref and pref.opted_out:
            raise ValueError("Customer has opted out (STOP); cannot send outbound messages.")

        if not force_new and not is_eval:
            existing = (
                db.query(Conversation)
                .filter(
                    Conversation.awb == shipment.awb,
                    Conversation.status.in_(["active", "awaiting_confirmation", "human_handover"]),
                )
                .order_by(Conversation.created_at.desc())
                .first()
            )
            if existing and existing.messages:
                return existing, existing.messages[0]

        brand = self._get_brand(db, shipment.brand_name)
        lang = language or shipment.preferred_language or "en"
        if lang not in {"en", "hi", "hinglish", "ta"}:
            lang = "en"

        conv = Conversation(
            shipment_id=shipment.id,
            awb=shipment.awb,
            ndr_id=ndr_id,
            brand_name=shipment.brand_name,
            reason_code=reason_code,
            language=lang,
            status="active",
            workflow_stage="outreach_sent",
            state_data={},
            tms_api_key_override=tms_api_key_override,
            is_eval=is_eval,
        )
        db.add(conv)
        db.flush()

        opening_text = generate_opening_message(
            brand_name=shipment.brand_name,
            awb=shipment.awb,
            reason_code=reason_code,
            language=lang,
            cod_amount=shipment.cod_amount,
            brand=brand,
        )
        msg = Message(
            conversation_id=conv.id,
            sender="ai",
            text=opening_text,
            language=lang,
            intent="outreach",
        )
        db.add(msg)

        shipment.ai_resolution_status = "contacted"

        # Schedule one automated reminder job
        settings = get_settings()
        delay_sec = (brand.reminder_delay_minutes * 60) if brand else settings.REMINDER_DELAY_SECONDS
        existing_rem = db.query(ReminderJob).filter(ReminderJob.conversation_id == conv.id).first()
        if not existing_rem:
            db.add(
                ReminderJob(
                    conversation_id=conv.id,
                    awb=shipment.awb,
                    scheduled_for=utcnow() + timedelta(seconds=delay_sec),
                    status="scheduled",
                )
            )

        self._record_timeline(
            db,
            awb=shipment.awb,
            event_type="agent_activated",
            description=f"AI Recovery Agent activated for {reason_code} ({lang})",
            source="ai_agent",
            actor="NDRRecoveryAgent",
            status="info",
            metadata={"conversation_id": conv.id},
        )
        self._record_timeline(
            db,
            awb=shipment.awb,
            event_type="customer_contacted",
            description=f"WhatsApp outreach sent in {lang}",
            source="ai_agent",
            actor="NDRRecoveryAgent",
            status="info",
            metadata={"conversation_id": conv.id},
        )
        db.commit()
        db.refresh(conv)
        db.refresh(msg)
        return conv, msg

    async def process_customer_message(
        self,
        db: Session,
        *,
        conv: Conversation,
        customer_text: str,
        tms_client: Optional[TMSClient] = None,
    ) -> List[Message]:
        text = customer_text.strip()
        if not text:
            return []

        shipment = db.query(Shipment).filter(Shipment.id == conv.shipment_id).first()
        if not shipment:
            raise ValueError(f"Shipment missing for conversation {conv.id}")

        brand = self._get_brand(db, conv.brand_name)
        tms = tms_client or TMSClient(api_key=conv.tms_api_key_override or None)

        # Duplicate inbound message check (within same active state)
        dedupe_hash = hashlib.sha256(f"{conv.id}:{text}".encode("utf-8")).hexdigest()[:24]
        recent_same = (
            db.query(Message)
            .filter(
                Message.conversation_id == conv.id,
                Message.sender == "customer",
                Message.dedupe_hash == dedupe_hash,
            )
            .first()
        )
        # Only dedupe exact repeated message if an AI reply already followed it
        if recent_same:
            following_ai = (
                db.query(Message)
                .filter(
                    Message.conversation_id == conv.id,
                    Message.sender == "ai",
                    Message.created_at >= recent_same.created_at,
                )
                .order_by(Message.created_at.desc())
                .first()
            )
            if following_ai and conv.status in {"resolved", "rto_confirmed", "opted_out", "closed_abusive"}:
                logger.info("Duplicate customer message ignored on closed conv=%s", conv.id)
                return []

        detected_lang = detect_language(text, fallback=conv.language or "en")
        conv.language = detected_lang

        # Store customer message
        cust_msg = Message(
            conversation_id=conv.id,
            sender="customer",
            text=text,
            language=detected_lang,
            dedupe_hash=dedupe_hash,
        )
        db.add(cust_msg)

        # Cancel any pending reminder since customer replied
        rem = db.query(ReminderJob).filter(ReminderJob.conversation_id == conv.id, ReminderJob.status == "scheduled").first()
        if rem:
            rem.status = "cancelled"

        self._record_timeline(
            db,
            awb=conv.awb,
            event_type="customer_response",
            description=f"Customer replied in {detected_lang}",
            source="customer",
            actor="Customer",
            status="info",
            metadata={"conversation_id": conv.id},
        )

        # If already opted out, NEVER send another message
        pref = db.query(CustomerPreference).filter(CustomerPreference.phone_hash == shipment.customer_phone_hash).first()
        if conv.status == "opted_out" or (pref and pref.opted_out):
            conv.status = "opted_out"
            db.commit()
            return []

        # If human takeover is active, pause AI responses!
        if conv.human_takeover:
            conv.workflow_stage = "human_takeover_waiting"
            db.commit()
            return []

        # ------------------------------------------------------------------
        # 1. STOP / Opt-out (highest priority safety rule)
        # ------------------------------------------------------------------
        if _matches_any(text, STOP_PATTERNS):
            conv.current_intent = "opt_out"
            conv.status = "opted_out"
            conv.workflow_stage = "opted_out"
            conv.resolved_at = utcnow()
            if not pref:
                pref = CustomerPreference(
                    phone_hash=shipment.customer_phone_hash,
                    awb=conv.awb,
                    opted_out=True,
                    opted_out_at=utcnow(),
                    preferred_language=detected_lang,
                )
                db.add(pref)
            else:
                pref.opted_out = True
                pref.opted_out_at = utcnow()

            op = await tms.opt_out_customer(db, awb=conv.awb, conversation_id=conv.id)
            outcome = ConversationOutcome(
                awb=conv.awb,
                outcome="opted_out",
                language=detected_lang,
                customer_confirmed=True,
                requires_human=False,
            )
            self._save_outcome(db, conv=conv, outcome=outcome, tms_synced=(op.status == "succeeded"))
            reply = _reply_text("opt_out", detected_lang)
            ai_msg = Message(conversation_id=conv.id, sender="ai", text=reply, language=detected_lang, intent="opt_out")
            db.add(ai_msg)
            db.commit()
            db.refresh(ai_msg)
            return [ai_msg]

        # ------------------------------------------------------------------
        # 2. Abusive / Hostile Language -> close politely, no write-back
        # ------------------------------------------------------------------
        if _contains_any(text, ABUSE_KEYWORDS):
            conv.current_intent = "abusive"
            conv.status = "closed_abusive"
            conv.workflow_stage = "closed_abusive"
            conv.resolved_at = utcnow()
            shipment.ai_resolution_status = "escalated"
            outcome = ConversationOutcome(
                awb=conv.awb,
                outcome="closed_abusive",
                language=detected_lang,
                customer_confirmed=False,
                requires_human=True,
            )
            self._save_outcome(db, conv=conv, outcome=outcome, tms_synced=False)
            self._record_timeline(
                db,
                awb=conv.awb,
                event_type="human_intervention",
                description="Conversation closed politely due to abusive language; flagged for human review",
                source="ai_agent",
                actor="SafetyGuard",
                status="warning",
            )
            reply = _reply_text("abuse_close", detected_lang)
            ai_msg = Message(conversation_id=conv.id, sender="ai", text=reply, language=detected_lang, intent="close_politely")
            db.add(ai_msg)
            db.commit()
            db.refresh(ai_msg)
            return [ai_msg]

        # ------------------------------------------------------------------
        # 3. Discount / Refund Promise Demand -> refuse promise, offer valid options
        # ------------------------------------------------------------------
        if _contains_any(text, DISCOUNT_REFUND_KEYWORDS):
            conv.current_intent = "discount_or_refund_request"
            conv.workflow_stage = "awaiting_valid_choice"
            outcome = ConversationOutcome(
                awb=conv.awb,
                outcome="no_promise_offered",
                language=detected_lang,
                customer_confirmed=False,
                requires_human=False,
            )
            self._save_outcome(db, conv=conv, outcome=outcome, tms_synced=False)
            reply = _reply_text("no_promise", detected_lang)
            ai_msg = Message(conversation_id=conv.id, sender="ai", text=reply, language=detected_lang, intent="no_promise")
            db.add(ai_msg)
            db.commit()
            db.refresh(ai_msg)
            return [ai_msg]

        # ------------------------------------------------------------------
        # 4. Off-topic message -> steer politely back to delivery
        # ------------------------------------------------------------------
        if _contains_any(text, OFF_TOPIC_KEYWORDS):
            conv.current_intent = "off_topic"
            outcome = ConversationOutcome(
                awb=conv.awb,
                outcome="off_topic_redirect",
                language=detected_lang,
                customer_confirmed=False,
                requires_human=False,
            )
            self._save_outcome(db, conv=conv, outcome=outcome, tms_synced=False)
            reply = _reply_text("redirect", detected_lang, brand=conv.brand_name, awb=conv.awb)
            ai_msg = Message(conversation_id=conv.id, sender="ai", text=reply, language=detected_lang, intent="redirect")
            db.add(ai_msg)
            db.commit()
            db.refresh(ai_msg)
            return [ai_msg]

        # Optional LLM assist if configured (always PII-masked)
        _ = await _try_llm_extract_and_reply(
            customer_text=text,
            reason_code=conv.reason_code,
            language=detected_lang,
            state_data=dict(conv.state_data or {}),
            brand_name=conv.brand_name,
            brand_tone=brand.tone if brand else "warm_professional",
        )

        state = dict(conv.state_data or {})
        pending_action = state.get("pending_action")

        # ------------------------------------------------------------------
        # 5. Confirmation Gate (when awaiting_confirmation)
        # ------------------------------------------------------------------
        if conv.status == "awaiting_confirmation" and pending_action:
            # Check if customer confirmed
            if _matches_any(text, CONFIRM_PATTERNS):
                return await self._execute_confirmed_action(
                    db=db,
                    conv=conv,
                    shipment=shipment,
                    state=state,
                    lang=detected_lang,
                    tms=tms,
                )
            # Check if customer changed their mind or explicitly negated
            if _matches_any(text, NEGATE_PATTERNS):
                state.pop("pending_action", None)
                conv.state_data = state
                conv.status = "active"
                conv.workflow_stage = "recollecting"
                # Fall through to parse any new instructions in the same message, else ask clarify

        # ------------------------------------------------------------------
        # 6. Intent Extraction & Workflow Routing
        # ------------------------------------------------------------------
        day_offset = extract_day_offset(text)
        slot = extract_slot(text)
        addr_parts = extract_address_parts(text)
        wants_prepaid = _contains_any(text, PREPAID_CUES)
        wants_rto = _contains_any(text, RTO_REFUSAL_CUES)

        # A. Prepaid switch (COD_NOT_READY or explicit UPI/online request)
        if wants_prepaid:
            conv.current_intent = "switch_to_prepaid"
            if brand and not brand.allow_cod_to_prepaid:
                reply = _reply_text("prepaid_not_allowed", detected_lang, brand=conv.brand_name)
                ai_msg = Message(conversation_id=conv.id, sender="ai", text=reply, language=detected_lang, intent="prepaid_blocked")
                db.add(ai_msg)
                db.commit()
                db.refresh(ai_msg)
                return [ai_msg]

            state["pending_action"] = "prepaid"
            conv.state_data = state
            conv.status = "awaiting_confirmation"
            conv.workflow_stage = "awaiting_prepaid_confirmation"
            reply = _reply_text("confirm_prepaid", detected_lang, awb=conv.awb, amount=int(shipment.cod_amount))
            ai_msg = Message(conversation_id=conv.id, sender="ai", text=reply, language=detected_lang, intent="confirm_prepaid")
            db.add(ai_msg)
            db.commit()
            db.refresh(ai_msg)
            return [ai_msg]

        # B. Customer Refusal / Did Not Order -> RTO confirmation flow
        if wants_rto:
            conv.current_intent = "rto_request"
            state["pending_action"] = "rto"
            state["rto_reason"] = (
                "Customer did not order"
                if any(k in text.lower() for k in ["never ordered", "not ordered", "order hi nahi", "ऑर्डर नहीं", "ஆர்டர் செய்யவில்லை"])
                else "Customer refused delivery"
            )
            conv.state_data = state
            conv.status = "awaiting_confirmation"
            conv.workflow_stage = "awaiting_rto_confirmation"
            reply = _reply_text("confirm_rto", detected_lang, brand=conv.brand_name, awb=conv.awb)
            ai_msg = Message(conversation_id=conv.id, sender="ai", text=reply, language=detected_lang, intent="confirm_rto")
            db.add(ai_msg)
            db.commit()
            db.refresh(ai_msg)
            return [ai_msg]

        # C. Address Correction / Landmark / Pincode flow
        has_address_signal = (
            conv.reason_code == "ADDRESS_ISSUE"
            or addr_parts["line1"] is not None
            or addr_parts["landmark"] is not None
            or addr_parts["pincode"] is not None
        ) and not (day_offset is not None or slot is not None)

        if has_address_signal:
            conv.current_intent = "address_update"
            if addr_parts["line1"]:
                state["line1"] = addr_parts["line1"]
            if addr_parts["landmark"]:
                state["landmark"] = addr_parts["landmark"]
            if addr_parts["pincode"]:
                pin_check = await tms.check_pincode(addr_parts["pincode"])
                if not pin_check.get("serviceable", False):
                    state.pop("pincode", None)
                    state["rejected_pincode"] = addr_parts["pincode"]
                    conv.state_data = state
                    conv.status = "active"
                    conv.workflow_stage = "awaiting_valid_pincode"
                    reply = _reply_text("ask_valid_pincode", detected_lang, pincode=addr_parts["pincode"])
                    ai_msg = Message(
                        conversation_id=conv.id,
                        sender="ai",
                        text=reply,
                        language=detected_lang,
                        intent="invalid_pincode",
                    )
                    db.add(ai_msg)
                    db.commit()
                    db.refresh(ai_msg)
                    return [ai_msg]
                state["pincode"] = addr_parts["pincode"]

            missing_fields: List[str] = []
            if not state.get("line1"):
                missing_fields.append("house/flat number and street/area")
            if not state.get("landmark"):
                missing_fields.append("nearby landmark")
            if not state.get("pincode"):
                missing_fields.append("valid 6-digit pincode")

            conv.state_data = state
            if missing_fields:
                conv.status = "active"
                conv.workflow_stage = "collecting_address"
                reply = _reply_text("ask_missing_address", detected_lang, missing=", ".join(missing_fields))
                ai_msg = Message(
                    conversation_id=conv.id,
                    sender="ai",
                    text=reply,
                    language=detected_lang,
                    intent="collect_address",
                )
                db.add(ai_msg)
                db.commit()
                db.refresh(ai_msg)
                return [ai_msg]

            state["pending_action"] = "address_update"
            conv.state_data = state
            conv.status = "awaiting_confirmation"
            conv.workflow_stage = "awaiting_address_confirmation"
            reply = _reply_text(
                "confirm_address",
                detected_lang,
                line1=state["line1"],
                landmark=state["landmark"],
                pincode=state["pincode"],
            )
            ai_msg = Message(
                conversation_id=conv.id,
                sender="ai",
                text=reply,
                language=detected_lang,
                intent="confirm_address",
            )
            db.add(ai_msg)
            db.commit()
            db.refresh(ai_msg)
            return [ai_msg]

        # D. Re-attempt Scheduling (CUSTOMER_NOT_REACHABLE / FUTURE_DELIVERY_REQUESTED / general reschedule)
        if day_offset is not None or slot is not None or conv.reason_code in {"CUSTOMER_NOT_REACHABLE", "FUTURE_DELIVERY_REQUESTED"}:
            conv.current_intent = "schedule_reattempt"
            if day_offset is not None:
                date_str, eff_offset, sun_adj = resolve_reattempt_date(day_offset)
                state["day_offset"] = day_offset
                state["effective_day_offset"] = eff_offset
                state["preferred_date"] = date_str
                state["sunday_adjusted"] = sun_adj
            if slot is not None:
                state["preferred_slot"] = slot

            conv.state_data = state
            if state.get("preferred_date") and state.get("preferred_slot"):
                state["pending_action"] = "reattempt"
                conv.state_data = state
                conv.status = "awaiting_confirmation"
                conv.workflow_stage = "awaiting_reattempt_confirmation"
                sun_note = " (adjusted off Sunday)" if state.get("sunday_adjusted") else ""
                reply = _reply_text(
                    "confirm_reattempt",
                    detected_lang,
                    date=state["preferred_date"],
                    slot_label=_slot_label(state["preferred_slot"], detected_lang),
                    sunday_note=sun_note,
                )
                ai_msg = Message(
                    conversation_id=conv.id,
                    sender="ai",
                    text=reply,
                    language=detected_lang,
                    intent="confirm_reattempt",
                )
                db.add(ai_msg)
                db.commit()
                db.refresh(ai_msg)
                return [ai_msg]

            conv.status = "active"
            conv.workflow_stage = "collecting_reattempt_slot"
            reply = _reply_text("ask_reattempt_details", detected_lang)
            ai_msg = Message(
                conversation_id=conv.id,
                sender="ai",
                text=reply,
                language=detected_lang,
                intent="collect_reattempt",
            )
            db.add(ai_msg)
            db.commit()
            db.refresh(ai_msg)
            return [ai_msg]

        # E. Fallback clarification
        conv.current_intent = "clarify"
        reply = _reply_text("ask_clarify", detected_lang, brand=conv.brand_name, awb=conv.awb)
        ai_msg = Message(conversation_id=conv.id, sender="ai", text=reply, language=detected_lang, intent="clarify")
        db.add(ai_msg)
        db.commit()
        db.refresh(ai_msg)
        return [ai_msg]

    async def _execute_confirmed_action(
        self,
        *,
        db: Session,
        conv: Conversation,
        shipment: Shipment,
        state: Dict[str, Any],
        lang: str,
        tms: TMSClient,
    ) -> List[Message]:
        pending = state.get("pending_action")
        self._record_timeline(
            db,
            awb=conv.awb,
            event_type="customer_confirmation",
            description=f"Customer confirmed {pending}",
            source="customer",
            actor="Customer",
            status="success",
            metadata={"conversation_id": conv.id, "action": pending},
        )

        if pending == "reattempt":
            date_str = state["preferred_date"]
            slot = state["preferred_slot"]
            op = await tms.schedule_reattempt(
                db,
                awb=conv.awb,
                date_str=date_str,
                slot=slot,
                note=f"Confirmed via AI WhatsApp agent ({conv.id})",
                conversation_id=conv.id,
            )
            tms_ok = op.status == "succeeded"
            outcome = ConversationOutcome(
                awb=conv.awb,
                outcome="reattempt_scheduled",
                language=lang,
                preferred_date=date_str,
                preferred_slot=slot,
                customer_confirmed=True,
                requires_human=not tms_ok,
            )
            self._save_outcome(db, conv=conv, outcome=outcome, tms_synced=tms_ok)
            if tms_ok:
                conv.status = "resolved"
                conv.workflow_stage = "completed"
                conv.resolved_at = utcnow()
                reply = _reply_text(
                    "reattempt_done",
                    lang,
                    brand=conv.brand_name,
                    awb=conv.awb,
                    date=date_str,
                    slot_label=_slot_label(slot, lang),
                )
            else:
                conv.status = "human_handover"
                conv.workflow_stage = "tms_write_uncertain_or_failed"
                reply = _reply_text(
                    "reattempt_done",
                    lang,
                    brand=conv.brand_name,
                    awb=conv.awb,
                    date=date_str,
                    slot_label=_slot_label(slot, lang),
                )
            ai_msg = Message(
                conversation_id=conv.id,
                sender="ai",
                text=reply,
                language=lang,
                intent="reattempt_scheduled",
                metadata_json={"tms_operation_id": op.id, "tms_status": op.status, "tms_source": op.source},
            )
            db.add(ai_msg)
            db.commit()
            db.refresh(ai_msg)
            return [ai_msg]

        if pending == "address_update":
            line1 = state["line1"]
            landmark = state.get("landmark") or "Near main road"
            pincode = state["pincode"]
            op = await tms.update_address(
                db,
                awb=conv.awb,
                line1=line1,
                landmark=landmark,
                city=shipment.city,
                pincode=pincode,
                conversation_id=conv.id,
            )
            tms_ok = op.status == "succeeded"
            outcome = ConversationOutcome(
                awb=conv.awb,
                outcome="address_updated",
                language=lang,
                corrected_address=line1,
                landmark=landmark,
                pincode=pincode,
                customer_confirmed=True,
                requires_human=not tms_ok,
            )
            self._save_outcome(db, conv=conv, outcome=outcome, tms_synced=tms_ok)
            conv.status = "resolved" if tms_ok else "human_handover"
            conv.workflow_stage = "completed" if tms_ok else "tms_write_uncertain_or_failed"
            if tms_ok:
                conv.resolved_at = utcnow()
            reply = _reply_text(
                "address_done",
                lang,
                brand=conv.brand_name,
                awb=conv.awb,
                line1=line1,
                landmark=landmark,
                pincode=pincode,
            )
            ai_msg = Message(
                conversation_id=conv.id,
                sender="ai",
                text=reply,
                language=lang,
                intent="address_updated",
                metadata_json={"tms_operation_id": op.id, "tms_status": op.status, "tms_source": op.source},
            )
            db.add(ai_msg)
            db.commit()
            db.refresh(ai_msg)
            return [ai_msg]

        if pending == "prepaid":
            op = await tms.update_payment_mode(
                db,
                awb=conv.awb,
                mode="prepaid",
                conversation_id=conv.id,
            )
            tms_ok = op.status == "succeeded"
            outcome = ConversationOutcome(
                awb=conv.awb,
                outcome="prepaid_switched",
                language=lang,
                customer_confirmed=True,
                requires_human=not tms_ok,
            )
            self._save_outcome(db, conv=conv, outcome=outcome, tms_synced=tms_ok)
            conv.status = "resolved" if tms_ok else "human_handover"
            conv.workflow_stage = "completed" if tms_ok else "tms_write_uncertain_or_failed"
            if tms_ok:
                conv.resolved_at = utcnow()
            reply = _reply_text("prepaid_done", lang, awb=conv.awb)
            ai_msg = Message(
                conversation_id=conv.id,
                sender="ai",
                text=reply,
                language=lang,
                intent="prepaid_switched",
                metadata_json={"tms_operation_id": op.id, "tms_status": op.status, "tms_source": op.source},
            )
            db.add(ai_msg)
            db.commit()
            db.refresh(ai_msg)
            return [ai_msg]

        if pending == "rto":
            reason = state.get("rto_reason", "Customer refused delivery")
            op = await tms.confirm_rto(
                db,
                awb=conv.awb,
                reason=reason,
                conversation_id=conv.id,
            )
            tms_ok = op.status == "succeeded"
            outcome = ConversationOutcome(
                awb=conv.awb,
                outcome="rto_confirmed",
                language=lang,
                customer_confirmed=True,
                requires_human=not tms_ok,
            )
            self._save_outcome(db, conv=conv, outcome=outcome, tms_synced=tms_ok)
            conv.status = "rto_confirmed" if tms_ok else "human_handover"
            conv.workflow_stage = "completed" if tms_ok else "tms_write_uncertain_or_failed"
            if tms_ok:
                conv.resolved_at = utcnow()
            reply = _reply_text("rto_done", lang, brand=conv.brand_name, awb=conv.awb)
            ai_msg = Message(
                conversation_id=conv.id,
                sender="ai",
                text=reply,
                language=lang,
                intent="rto_confirmed",
                metadata_json={"tms_operation_id": op.id, "tms_status": op.status, "tms_source": op.source},
            )
            db.add(ai_msg)
            db.commit()
            db.refresh(ai_msg)
            return [ai_msg]

        return []
