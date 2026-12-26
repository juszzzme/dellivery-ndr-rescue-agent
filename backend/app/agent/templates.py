# ruff: noqa: E501
"""Deterministic multilingual templates (`en`, `hinglish`, `hi`, `ta`) with Latin preservation."""

from __future__ import annotations

from datetime import date
from typing import Any

from app.agent.language import Language

_SLOT_LABELS: dict[Language, dict[str, str]] = {
    "en": {"morning": "Morning", "afternoon": "Afternoon", "evening": "Evening"},
    "hinglish": {
        "morning": "Subah (Morning)",
        "afternoon": "Dopahar (Afternoon)",
        "evening": "Shaam (Evening)",
    },
    "hi": {
        "morning": "सुबह (Morning)",
        "afternoon": "दोपहर (Afternoon)",
        "evening": "शाम (Evening)",
    },
    "ta": {
        "morning": "காலை (Morning)",
        "afternoon": "மதியம் (Afternoon)",
        "evening": "மாலை (Evening)",
    },
}


def format_items_summary(items: list[dict[str, Any]] | None) -> str:
    """Format single or multi-SKU items cleanly (e.g. `Kurta (x2) + 1 more item`)."""
    if not items:
        return "your order"
    first = items[0]
    name = str(first.get("name") or first.get("sku") or "item").strip()
    qty = int(first.get("qty") or 1)
    head = f"{name} (x{qty})" if qty > 1 else name
    if len(items) == 1:
        return head
    extra = len(items) - 1
    suffix = "item" if extra == 1 else "items"
    return f"{head} + {extra} more {suffix}"


def _format_date_human(d: date) -> str:
    return f"{d.strftime('%A')}, {d.isoformat()}"


def render_turn0(
    *,
    lang: Language,
    first_name: str,
    brand: str,
    items: list[dict[str, Any]] | None,
    reason_code: str,
    attempt_no: int,
    payment_mode: str,
    allowed_actions: list[str],
) -> str:
    """Render deterministic Turn-0 opening message (5 reason_codes x 4 languages)."""
    item_str = format_items_summary(items)
    can_prepaid = payment_mode.upper() == "COD" and "prepaid" in allowed_actions
    urgent = attempt_no >= 2

    if lang == "hinglish":
        urg = " Yeh aapki final delivery attempt hai, jaldi reply karein." if urgent else ""
        head = f"Namaste {first_name}, aapka {brand} order ({item_str}) deliver nahi ho paya.{urg} "
        if reason_code == "ADDRESS_ISSUE":
            return head + (
                "Kripya apna poora address (ghar/flat, PG/hostel, college, office ya shop aur area), "
                "paas ka landmark, aur 6-digit pincode share karein."
            )
        if reason_code == "COD_NOT_READY":
            if can_prepaid:
                return head + (
                    "Kya aap naya COD delivery date aur slot (subah/dopahar/shaam) chahenge, "
                    "ya online Prepaid pe switch karna chahenge?"
                )
            return (
                head
                + "Kripya agle 3 working days mein apna preferred date aur slot (subah/dopahar/shaam) batayein."
            )
        if reason_code == "CUSTOMER_REFUSED":
            return head + (
                "Kya aapke ghar mein kisi aur ne yeh order kiya tha aur aap reattempt chahenge, "
                "ya aap order cancel/return karna chahte hain?"
            )
        return (
            head
            + "Kripya agle 3 working days (Sunday chhodkar) mein apna date aur slot (subah/dopahar/shaam) batayein."
        )

    if lang == "hi":
        urg = " यह डिलीवरी का अंतिम प्रयास है, कृपया शीघ्र उत्तर दें।" if urgent else ""
        head = f"नमस्ते {first_name}, आपका {brand} ऑर्डर ({item_str}) डिलीवर नहीं हो पाया।{urg} "
        if reason_code == "ADDRESS_ISSUE":
            return head + (
                "कृपया अपना पूरा पता (घर/फ्लैट, पीजी/हॉस्टल, कॉलेज, ऑफिस या दुकान व इलाका), "
                "पास का लैंडमार्क और 6 अंकों का पिनकोड भेजें।"
            )
        if reason_code == "COD_NOT_READY":
            if can_prepaid:
                return head + (
                    "क्या आप नया COD डिलीवरी दिन और समय (सुबह/दोपहर/शाम) चुनना चाहेंगे, "
                    "या ऑनलाइन प्रीपेड (Prepaid) में बदलना चाहेंगे?"
                )
            return (
                head
                + "कृपया अगले 3 कार्यदिवसों (रविवार छोड़कर) में पसंदीदा दिन और समय (सुबह/दोपहर/शाम) बताएं।"
            )
        if reason_code == "CUSTOMER_REFUSED":
            return head + (
                "क्या परिवार में किसी और ने यह ऑर्डर किया था और आप दोबारा डिलीवरी चाहेंगे, "
                "या आप इसे रद्द/वापस (cancel/return) करना चाहते हैं?"
            )
        return (
            head + "कृपया अगले 3 कार्यदिवसों (रविवार छोड़कर) में पसंदीदा दिन और समय (सुबह/दोपहर/शाम) बताएं।"
        )

    if lang == "ta":
        urg = " இது இறுதி டெலிவரி முயற்சி, தயவுசெய்து விரைவில் பதில் அளிக்கவும்." if urgent else ""
        head = f"வணக்கம் {first_name}, உங்கள் {brand} ஆர்டர் ({item_str}) டெலிவரி செய்ய முடியவில்லை.{urg} "
        if reason_code == "ADDRESS_ISSUE":
            return head + (
                "தயவுசெய்து உங்கள் முழு முகவரி (வீடு/ஃபிளாட், PG/விடுதி, கல்லூரி, அலுவலகம் அல்லது கடை மற்றும் பகுதி), "
                "அருகிலுள்ள அடையாளம் மற்றும் 6 இலக்க பின்கோடை பகிரவும்."
            )
        if reason_code == "COD_NOT_READY":
            if can_prepaid:
                return head + (
                    "புதிய COD டெலிவரி நாள் மற்றும் நேரத்தை (காலை/மதியம்/மாலை) தேர்வு செய்ய விரும்புகிறீர்களா, "
                    "அல்லது ஆன்லைன் Prepaid-க்கு மாற்றலாமா?"
                )
            return (
                head
                + "அடுத்த 3 வேலை நாட்களில் (ஞாயிறு தவிர) விருப்பமான நாள் மற்றும் நேரத்தை (காலை/மதியம்/மாலை) தெரிவிக்கவும்."
            )
        if reason_code == "CUSTOMER_REFUSED":
            return head + (
                "வீட்டில் வேறு யாராவது இந்த ஆர்டரை செய்திருக்கலாமா? மீண்டும் டெலிவரி வேண்டுமா "
                "அல்லது ஆர்டரை ரத்து/திரும்ப (cancel/return) செய்ய வேண்டுமா?"
            )
        return (
            head
            + "அடுத்த 3 வேலை நாட்களில் (ஞாயிறு தவிர) விருப்பமான நாள் மற்றும் நேரத்தை (காலை/மதியம்/மாலை) தெரிவிக்கவும்."
        )

    # Default: English (`en`)
    urg = " This is a final delivery attempt, so please reply soon." if urgent else ""
    head = f"Hi {first_name}, we couldn't deliver your {brand} order ({item_str}).{urg} "
    if reason_code == "ADDRESS_ISSUE":
        return head + (
            "Please share your complete delivery address (house/flat, PG/hostel, college, "
            "office, or shop with area), a nearby landmark, and 6-digit pincode."
        )
    if reason_code == "COD_NOT_READY":
        if can_prepaid:
            return head + (
                "Would you like to reschedule a COD delivery slot (morning/afternoon/evening) "
                "within the next 3 working days, or switch to online Prepaid?"
            )
        return head + (
            "Please share your preferred delivery date (within 3 working days, excluding Sunday) "
            "and slot (morning/afternoon/evening)."
        )
    if reason_code == "CUSTOMER_REFUSED":
        return head + (
            "Could someone else in your household have placed this order? Let us know if you'd "
            "like us to reattempt delivery or cancel and return it."
        )
    return head + (
        "Please share your preferred delivery date (within 3 working days, excluding Sunday) "
        "and slot (morning/afternoon/evening)."
    )


def render_opt_out_confirmation(lang: Language) -> str:
    if lang == "hinglish":
        return "Aapko messages se opt-out kar diya gaya hai. Ab aapko koi aur message nahi aayega."
    if lang == "hi":
        return "आपको संदेशों से ऑप्ट-आउट कर दिया गया है। अब आपको कोई और संदेश नहीं भेजा जाएगा।"
    if lang == "ta":
        return "உங்கள் எண் செய்திகளிலிருந்து நீக்கப்பட்டது. இனி உங்களுக்கு செய்திகள் வராது."
    return "You have been opted out. You will not receive any further messages from us."


def render_abuse_close(lang: Language, escalation_phone: str) -> str:
    if lang == "hinglish":
        return (
            "Asulvidha ke liye maafi chahte hain. Main aapki chat hamari support team ko "
            f"transfer kar raha hoon. Aap {escalation_phone} par bhi sampark kar sakte hain."
        )
    if lang == "hi":
        return (
            "असुविधा के लिए खेद है। मैं यह चैट हमारी सहायता टीम को सौंप रहा हूँ। "
            f"आप {escalation_phone} पर भी संपर्क कर सकते हैं।"
        )
    if lang == "ta":
        return (
            "சிரமத்திற்கு வருந்துகிறோம். உங்கள் உரையாடலை எங்கள் ஆதரவு குழுவிற்கு மாற்றுகிறோம். "
            f"நீங்கள் {escalation_phone} என்ற எண்ணிலும் தொடர்பு கொள்ளலாம்."
        )
    return (
        "We're sorry for the inconvenience. I'm escalating this to our support team so they "
        f"can assist you directly. You may also reach us at {escalation_phone}."
    )


def render_no_promise_deflection(lang: Language) -> str:
    if lang == "hinglish":
        return (
            "Maaf kijiye, main koi discount, cashback ya refund nahi de sakta. "
            "Lekin main aapki delivery reschedule ya address update zaroor kar sakta hoon—kripya batayein kaise madad karoon?"
        )
    if lang == "hi":
        return (
            "क्षमा करें, मैं कोई छूट, कैशबैक या रिफंड नहीं दे सकता। "
            "लेकिन मैं आपकी डिलीवरी रीशेड्यूल या पता अपडेट करने में मदद कर सकता हूँ—कृपया बताएं?"
        )
    if lang == "ta":
        return (
            "மன்னிக்கவும், என்னால் தள்ளுபடி அல்லது பணம் திரும்ப வழங்க முடியாது. "
            "ஆனால் உங்கள் டெலிவரி நேரம் அல்லது முகவரியை மாற்ற உதவ முடியும்—தொடரலாமா?"
        )
    return (
        "I'm unable to offer any discount, cashback, or refund. "
        "However, I can help reschedule your delivery, update your address, or switch payment mode—how would you like to proceed?"
    )


def render_off_topic_redirect(lang: Language) -> str:
    if lang == "hinglish":
        return (
            "Main sirf aapki pending delivery ke liye madad kar sakta hoon. "
            "Kripya apna preferred delivery date/slot, updated address, ya decision share karein."
        )
    if lang == "hi":
        return (
            "मैं केवल आपकी लंबित डिलीवरी में मदद कर सकता हूँ। "
            "कृपया अपना पसंदीदा डिलीवरी दिन/समय या सही पता साझा करें।"
        )
    if lang == "ta":
        return (
            "நான் உங்கள் நிலுவையில் உள்ள டெலிவரிக்கு மட்டுமே உதவ முடியும். "
            "தயவுசெய்து உங்கள் விருப்பமான டெலிவரி நாள்/நேரம் அல்லது முகவரியை பகிரவும்."
        )
    return (
        "I can only help with your pending shipment delivery. "
        "Please share your preferred delivery date/slot, updated address, or how you'd like to proceed."
    )


def render_sunday_rejection(lang: Language, suggested_date: date, slot: str | None) -> str:
    date_str = _format_date_human(suggested_date)
    slot_str = f" ({_SLOT_LABELS[lang].get(slot, slot)})" if slot else ""
    if lang == "hinglish":
        return (
            f"Sunday ko delivery nahi hoti. Kya hum {date_str}{slot_str} ke liye schedule kar dein?"
        )
    if lang == "hi":
        return f"रविवार को डिलीवरी उपलब्ध नहीं है। क्या हम {date_str}{slot_str} के लिए शेड्यूल कर दें?"
    if lang == "ta":
        return f"ஞாயிற்றுக்கிழமை டெலிவரி இல்லை. {date_str}{slot_str} அன்று டெலிவரி செய்யலாமா?"
    return f"We don't deliver on Sundays. Would {date_str}{slot_str} work for you instead?"


def render_ask_pincode(lang: Language) -> str:
    if lang == "hinglish":
        return "Kripya apna 6-digit pincode bhi share karein taaki hum delivery serviceability check kar sakein."
    if lang == "hi":
        return "कृपया अपना 6 अंकों का पिनकोड भी भेजें ताकि हम डिलीवरी उपलब्धता जांच सकें।"
    if lang == "ta":
        return "டெலிவரி சேவையை சரிபார்க்க உங்கள் 6 இலக்க பின்கோடையும் பகிரவும்."
    return "Please also share your 6-digit pincode so we can check delivery serviceability."


def render_invalid_pincode(lang: Language, bad_pin: str) -> str:
    if lang == "hinglish":
        return f"Pincode '{bad_pin}' valid 6-digit pincode nahi hai. Kripya sahi 6-digit pincode bhejein."
    if lang == "hi":
        return f"पिनकोड '{bad_pin}' मान्य 6 अंकों का पिनकोड नहीं है। कृपया सही 6 अंकों का पिनकोड भेजें।"
    if lang == "ta":
        return f"பின்கோடு '{bad_pin}' சரியான 6 இலக்க எண் அல்ல. தயவுசெய்து சரியான 6 இலக்க பின்கோடை பகிரவும்."
    return f"'{bad_pin}' is not a valid 6-digit pincode. Please share a valid 6-digit pincode."


def render_unserviceable_pincode(lang: Language, bad_pin: str) -> str:
    if lang == "hinglish":
        return (
            f"Maaf kijiye, pincode {bad_pin} par abhi delivery serviceable nahi hai. "
            "Kripya koi alternate serviceable address/pincode batayein, ya cancel/return ke liye batayein."
        )
    if lang == "hi":
        return (
            f"क्षमा करें, पिनकोड {bad_pin} पर अभी डिलीवरी उपलब्ध नहीं है। "
            "कृपया कोई अन्य पिनकोड/पता दें, या ऑर्डर रद्द करने के लिए बताएं।"
        )
    if lang == "ta":
        return (
            f"மன்னிக்கவும், பின்கோடு {bad_pin} தற்போது சேவையில் இல்லை. "
            "வேறு சேவை உள்ள முகவரி/பின்கோடை பகிரவும் அல்லது ஆர்டரை ரத்து செய்ய வேண்டுமா என தெரிவிக்கவும்."
        )
    return (
        f"Sorry, we currently do not service pincode {bad_pin}. "
        "Please share an alternate serviceable address/pincode, or let me know if you'd like to cancel and return the order."
    )


def render_ask_specific_address(lang: Language) -> str:
    if lang == "hinglish":
        return (
            "Kripya thoda specific address batayein—jaise ghar/flat, PG/hostel, college, office "
            "ya shop ka naam aur area—taaki courier aapko aasani se dhundh sake."
        )
    if lang == "hi":
        return (
            "कृपया स्पष्ट पता बताएं—जैसे घर/फ्लैट, पीजी/हॉस्टल, कॉलेज, ऑफिस या दुकान का नाम व इलाका—"
            "ताकि कूरियर आसानी से पहुँच सके।"
        )
    if lang == "ta":
        return (
            "தயவுசெய்து தெளிவான முகவரியை பகிரவும்—வீடு/ஃபிளாட், PG/விடுதி, கல்லூரி, அலுவலகம் "
            "அல்லது கடை பெயர் மற்றும் பகுதி."
        )
    return (
        "Could you share a more specific delivery address (house/flat, PG/hostel, college, "
        "office, or shop name with street/area) so the courier can locate you easily?"
    )


def render_vague_address_escalation(lang: Language, escalation_phone: str) -> str:
    if lang == "hinglish":
        return (
            "Main aapka address verify karne ke liye yeh chat hamari support team ko bhej raha hoon "
            f"taaki galat delivery na ho. Aap {escalation_phone} par bhi call kar sakte hain."
        )
    if lang == "hi":
        return (
            "सही पता पुष्टि करने के लिए मैं यह चैट हमारी सहायता टीम को सौंप रहा हूँ। "
            f"आप {escalation_phone} पर भी संपर्क कर सकते हैं।"
        )
    if lang == "ta":
        return (
            "முகவரியை சரியாக உறுதிப்படுத்த உங்கள் உரையாடலை எங்கள் ஆதரவு குழுவிற்கு மாற்றுகிறோம். "
            f"நீங்கள் {escalation_phone} எண்ணிலும் அழைக்கலாம்."
        )
    return (
        "I'm handing this over to our support team to confirm your exact address directly so "
        f"your order isn't misrouted. You can also reach us at {escalation_phone}."
    )


def render_ask_landmark(lang: Language) -> str:
    if lang == "hinglish":
        return "Kripya paas ka koi landmark bhi batayein (jaise ATM, school, ya main road)?"
    if lang == "hi":
        return "कृपया पास का कोई लैंडमार्क भी बताएं (जैसे ATM, स्कूल या मुख्य सड़क)?"
    if lang == "ta":
        return "தயவுசெய்து அருகிலுள்ள ஒரு அடையாளத்தையும் (landmark) பகிர முடியுமா?"
    return "Could you also share a nearby landmark (such as an ATM, school, or main road)?"


def render_ask_slot_or_date(lang: Language, valid_dates: list[date], missing: str) -> str:
    options = ", ".join(f"{d.strftime('%a')} {d.isoformat()}" for d in valid_dates[:3])
    if lang == "hinglish":
        if missing == "slot":
            return "Kaunsa time slot theek rahega: subah (morning), dopahar (afternoon), ya shaam (evening)?"
        return (
            f"Kaunsi date aur slot theek rahega? Available dates: {options} (subah/dopahar/shaam)."
        )
    if lang == "hi":
        if missing == "slot":
            return "कौन सा समय स्लॉट उपयुक्त रहेगा: सुबह, दोपहर या शाम?"
        return f"कौन सी तारीख और समय उपयुक्त रहेगा? उपलब्ध तारीखें: {options} (सुबह/दोपहर/शाम)।"
    if lang == "ta":
        if missing == "slot":
            return "எந்த நேரம் வசதியாக இருக்கும்: காலை, மதியம் அல்லது மாலை?"
        return f"எந்த தேதி மற்றும் நேரம் வசதியாக இருக்கும்? கிடைக்கும் தேதிகள்: {options} (காலை/மதியம்/மாலை)."
    if missing == "slot":
        return "Which time slot works best for you: morning, afternoon, or evening?"
    return (
        f"Which date and slot works best? Available dates: {options} (morning/afternoon/evening)."
    )


def render_clarify_refusal(lang: Language, brand: str) -> str:
    if lang == "hinglish":
        return (
            f"Kya aapke ghar mein kisi aur ne yeh {brand} order kiya ho sakta hai? "
            "Agar haan, toh hum reattempt schedule kar sakte hain; warna batayein agar cancel/return karna hai."
        )
    if lang == "hi":
        return (
            f"क्या परिवार में किसी और ने यह {brand} ऑर्डर किया हो सकता है? "
            "यदि हाँ, तो हम दोबारा डिलीवरी शेड्यूल कर सकते हैं; अन्यथा बताएं यदि इसे रद्द/वापस करना है।"
        )
    if lang == "ta":
        return (
            f"வீட்டில் வேறு யாராவது இந்த {brand} ஆர்டரை செய்திருக்கலாமா? "
            "ஆம் என்றால் மீண்டும் டெலிவரி ஏற்பாடு செய்யலாம்; இல்லையென்றால் ரத்து/திரும்ப செய்யலாமா?"
        )
    return (
        f"Could someone else in your household have placed this {brand} order? "
        "If so, I can schedule a reattempt; otherwise please confirm if you'd like to cancel and return it."
    )


def render_confirmation_echo(
    *,
    lang: Language,
    action_type: str,
    pending: dict[str, Any],
) -> str:
    """Echo exact structured summary before ANY TMS write (Confirmation Gate)."""
    if action_type == "reattempt":
        d = date.fromisoformat(pending["date"])
        date_str = _format_date_human(d)
        slot_str = _SLOT_LABELS[lang].get(pending["slot"], pending["slot"])
        if lang == "hinglish":
            return f"Confirm karein: Delivery {date_str}, {slot_str} ke liye schedule kar dein? (Haan / Nahi)"
        if lang == "hi":
            return f"कृपया पुष्टि करें: क्या डिलीवरी {date_str}, {slot_str} के लिए शेड्यूल कर दें? (हाँ / नहीं)"
        if lang == "ta":
            return f"உறுதிப்படுத்தவும்: {date_str}, {slot_str} அன்று டெலிவரி செய்யலாமா? (ஆம் / இல்லை)"
        return f"Please confirm: Schedule delivery for {date_str}, {slot_str}? (Yes / No)"

    if action_type == "address":
        line1 = pending["line1"]
        landmark = pending["landmark"]
        pincode = pending["pincode"]
        city = pending.get("city") or ""
        city_part = f", {city}" if city else ""
        addr_str = f"{line1}, near {landmark}{city_part} - {pincode}"
        if lang == "hinglish":
            return (
                f"Confirm karein: Kya aapka address '{addr_str}' par update kar dein? (Haan / Nahi)"
            )
        if lang == "hi":
            return f"कृपया पुष्टि करें: क्या आपका पता '{addr_str}' पर अपडेट कर दें? (हाँ / नहीं)"
        if lang == "ta":
            return f"உறுதிப்படுத்தவும்: உங்கள் முகவரியை '{addr_str}' என மாற்றலாமா? (ஆம் / இல்லை)"
        return f"Please confirm: Update delivery address to '{addr_str}'? (Yes / No)"

    if action_type == "payment-mode":
        if lang == "hinglish":
            return "Confirm karein: Kya aapka order COD se online Prepaid par switch kar dein? (Haan / Nahi)"
        if lang == "hi":
            return "कृपया पुष्टि करें: क्या आपके ऑर्डर को COD से ऑनलाइन Prepaid में बदल दें? (हाँ / नहीं)"
        if lang == "ta":
            return "உறுதிப்படுத்தவும்: உங்கள் ஆர்டரை COD-இலிருந்து ஆன்லைன் Prepaid-க்கு மாற்றலாமா? (ஆம் / இல்லை)"
        return "Please confirm: Switch your order from COD to online Prepaid? (Yes / No)"

    # RTO
    if lang == "hinglish":
        return "Confirm karein: Kya aap is order ko cancel karke return (RTO) karwana chahte hain? (Haan / Nahi)"
    if lang == "hi":
        return "कृपया पुष्टि करें: क्या आप इस ऑर्डर को रद्द करके वापस (RTO) भेजना चाहते हैं? (हाँ / नहीं)"
    if lang == "ta":
        return "உறுதிப்படுத்தவும்: இந்த ஆர்டரை ரத்து செய்து திரும்ப (RTO) அனுப்பலாமா? (ஆம் / இல்லை)"
    return "Please confirm: Cancel this order and mark it for Return to Origin (RTO)? (Yes / No)"


def render_committed_success(
    lang: Language,
    action_type: str,
    *,
    payment_link: str | None = None,
) -> str:
    if action_type == "rto":
        if lang == "hinglish":
            return "Dhanyavaad. Aapka order cancel/return (RTO) ke liye update kar diya gaya hai."
        if lang == "hi":
            return "धन्यवाद। आपका ऑर्डर रद्द/वापसी (RTO) के लिए अपडेट कर दिया गया है।"
        if lang == "ta":
            return "நன்றி. உங்கள் ஆர்டர் ரத்து/திரும்பப் பெறுவதற்காக (RTO) புதுப்பிக்கப்பட்டது."
        return "Done! Your order has been marked for cancellation and return (RTO)."

    if action_type == "payment-mode":
        if payment_link:
            if lang == "hinglish":
                return (
                    f"Done! Aapka order Prepaid par switch kar diya gaya hai. "
                    f"Yahan pay karein: {payment_link}"
                )
            if lang == "hi":
                return (
                    f"हो गया! आपका ऑर्डर Prepaid में बदल दिया गया है। "
                    f"यहाँ भुगतान करें: {payment_link}"
                )
            if lang == "ta":
                return (
                    f"முடிந்தது! உங்கள் ஆர்டர் Prepaid-க்கு மாற்றப்பட்டது. "
                    f"இங்கே செலுத்தவும்: {payment_link}"
                )
            return f"Done! Your order has been switched to Prepaid. Pay here: {payment_link}"
        if lang == "hinglish":
            return "Done! Aapka order Prepaid par switch kar diya gaya hai. Payment link aapko bhej diya jayega."
        if lang == "hi":
            return "हो गया! आपका ऑर्डर Prepaid में बदल दिया गया है। भुगतान लिंक आपको भेज दिया जाएगा।"
        if lang == "ta":
            return "முடிந்தது! உங்கள் ஆர்டர் Prepaid-க்கு மாற்றப்பட்டது. கட்டண இணைப்பு விரைவில் வரும்."
        return "Done! Your order has been switched to Prepaid. You will receive the payment link shortly."

    if action_type == "address":
        if lang == "hinglish":
            return "Done! Aapka naya delivery address update kar diya gaya hai."
        if lang == "hi":
            return "हो गया! आपका नया डिलीवरी पता अपडेट कर दिया गया है।"
        if lang == "ta":
            return "முடிந்தது! உங்கள் புதிய டெலிவரி முகவரி புதுப்பிக்கப்பட்டது."
        return "Done! Your updated delivery address has been saved for the next delivery attempt."

    if lang == "hinglish":
        return "Done! Aapki delivery reattempt schedule kar di gayi hai. Dhanyavaad!"
    if lang == "hi":
        return "हो गया! आपकी डिलीवरी रीशेड्यूल कर दी गई है। धन्यवाद!"
    if lang == "ta":
        return "முடிந்தது! உங்கள் டெலிவரி மறுமுயற்சி திட்டமிடப்பட்டது. நன்றி!"
    return "Done! Your delivery reattempt has been scheduled. Thank you!"


def render_tms_write_pending_or_escalated(lang: Language, escalation_phone: str) -> str:
    if lang == "hinglish":
        return (
            "Aapki request receive ho gayi hai, lekin system update mein temporary delay aa raha hai. "
            f"Hamari support team ise turant finalize karegi ({escalation_phone})."
        )
    if lang == "hi":
        return (
            "आपका अनुरोध मिल गया है, लेकिन सिस्टम अपडेट में अस्थायी देरी हो रही है। "
            f"हमारी सहायता टीम इसे शीघ्र पूरा करेगी ({escalation_phone})।"
        )
    if lang == "ta":
        return (
            "உங்கள் கோரிக்கை கிடைத்தது, ஆனால் சிஸ்டம் புதுப்பிப்பில் தற்காலிக தாமதம் உள்ளது. "
            f"எங்கள் ஆதரவு குழு இதை விரைவில் முடிக்கும் ({escalation_phone})."
        )
    return (
        "We received your confirmation, but our delivery system is experiencing a brief delay. "
        f"Our support team is finalizing this for you now ({escalation_phone})."
    )


def render_already_resolved_ack(lang: Language) -> str:
    if lang == "hinglish":
        return "Aapki delivery request pehle hi update ho chuki hai. Dhanyavaad!"
    if lang == "hi":
        return "आपका डिलीवरी अनुरोध पहले ही अपडेट किया जा चुका है। धन्यवाद!"
    if lang == "ta":
        return "உங்கள் டெலிவரி கோரிக்கை ஏற்கனவே புதுப்பிக்கப்பட்டுள்ளது. நன்றி!"
    return "Your delivery request has already been updated. Thank you!"


def render_reminder(lang: Language, first_name: str, brand: str) -> str:
    if lang == "hinglish":
        return (
            f"Reminder {first_name}: Aapka {brand} order delivery ka wait kar raha hai. "
            "Kripya reply karein taaki hum delivery schedule kar sakein."
        )
    if lang == "hi":
        return (
            f"रिमाइंडर {first_name}: आपका {brand} ऑर्डर डिलीवरी की प्रतीक्षा में है। "
            "कृपया उत्तर दें ताकि हम डिलीवरी शेड्यूल कर सकें।"
        )
    if lang == "ta":
        return (
            f"நினைவூட்டல் {first_name}: உங்கள் {brand} ஆர்டர் டெலிவரிக்காக காத்திருக்கிறது. "
            "தயவுசெய்து பதில் அளிக்கவும்."
        )
    return (
        f"Friendly reminder, {first_name}: Your {brand} order is waiting for your delivery "
        "instructions. Please reply so we can reschedule it for you."
    )


def render_no_reply_escalation(lang: Language, escalation_phone: str) -> str:
    if lang == "hinglish":
        return (
            "Koi reply nahi milne par humne yeh chat hamari Ops team ko hand over kar di hai. "
            f"Aap {escalation_phone} par sampark kar sakte hain."
        )
    if lang == "hi":
        return (
            "कोई उत्तर न मिलने के कारण यह चैट हमारी सहायता टीम को सौंप दी गई है। "
            f"आप {escalation_phone} पर संपर्क कर सकते हैं।"
        )
    if lang == "ta":
        return (
            "பதில் கிடைக்காததால் இந்த உரையாடல் எங்கள் ஆதரவு குழுவிற்கு மாற்றப்பட்டுள்ளது. "
            f"நீங்கள் {escalation_phone} எண்ணில் தொடர்பு கொள்ளலாம்."
        )
    return (
        "Since we didn't hear back, I've handed this over to our Ops team to follow up. "
        f"You can also reach us at {escalation_phone}."
    )
