"""Localised, safety-critical message templates (English and Hindi).

These strings are deterministic and must not be machine-translated at runtime. Hindi text
was written for this prototype and is flagged for separate professional review before any
real-world use (see docs/translations-review.md).
"""

from __future__ import annotations

from app.core.config import get_settings
from app.schemas.domain import Urgency

TRANSLATION_REVIEW_STATUS = "pending_professional_review"

_MESSAGES: dict[str, dict[str, str]] = {
    "symptom_reason": {
        "en": "You reported an emergency warning sign: {symptom}.",
        "hi": "आपने एक आपातकालीन चेतावनी संकेत बताया है: {symptom}।",
    },
    "bound_uncertain": {
        "en": "This result is reported as a limit (for example '<' or '>') and may be at a critical level.",
        "hi": "यह परिणाम एक सीमा के रूप में दर्ज है (जैसे '<' या '>') और गंभीर स्तर पर हो सकता है।",
    },
    "unreadable_safety_value": {
        "en": "An important value could not be read reliably from the report.",
        "hi": "रिपोर्ट से एक महत्वपूर्ण मान विश्वसनीय रूप से पढ़ा नहीं जा सका।",
    },
    "unverified_possible_critical": {
        "en": "We could not verify this value. If it is correct, it may be at a level that needs urgent attention.",
        "hi": "हम इस मान की पुष्टि नहीं कर सके। यदि यह सही है, तो यह ऐसे स्तर पर हो सकता है जिस पर तुरंत ध्यान देने की ज़रूरत है।",
    },
    "unverified_reason": {
        "en": "{count} important value(s) could not be verified. Please check them against your printed report.",
        "hi": "{count} महत्वपूर्ण मान की पुष्टि नहीं हो सकी। कृपया इन्हें अपनी छपी हुई रिपोर्ट से मिलाएँ।",
    },
    "unsupported_report": {
        "en": "No supported laboratory results were recognized for the automated urgency check. The report text may still be summarized below, but this check covers only selected CBC, lipid, glucose/HbA1c, liver, kidney and thyroid results and does not assess incident reports or vital signs alone.",
        "hi": "स्वचालित तात्कालिकता जाँच के लिए समर्थित प्रयोगशाला परिणाम पहचाने नहीं गए। नीचे रिपोर्ट के पाठ का सारांश फिर भी दिया जा सकता है, लेकिन यह जाँच केवल चुनिंदा CBC, लिपिड, ग्लूकोज़/HbA1c, लिवर, किडनी और थायरॉइड परिणामों को कवर करती है; घटना रिपोर्ट या केवल vital signs का आकलन नहीं करती।",
    },
    "unsupported_report_action": {
        "en": "This status refers to the automated urgency check, not whether the report could be opened. Read any summary below and discuss the original report with a healthcare professional.",
        "hi": "यह स्थिति केवल स्वचालित तात्कालिकता जाँच के बारे में है, रिपोर्ट खुलने के बारे में नहीं। नीचे दिया गया सारांश पढ़ें और मूल रिपोर्ट पर किसी स्वास्थ्य विशेषज्ञ से चर्चा करें।",
    },
    "low_verification": {
        "en": "Too many values could not be verified for a reliable assessment. A clearer copy of the report would help.",
        "hi": "विश्वसनीय आकलन के लिए बहुत से मानों की पुष्टि नहीं हो सकी। रिपोर्ट की एक साफ़ प्रति मददगार होगी।",
    },
    "out_of_range_reason": {
        "en": "Some results are outside the laboratory's reference interval: {names}.",
        "hi": "कुछ परिणाम प्रयोगशाला की संदर्भ सीमा से बाहर हैं: {names}।",
    },
    "no_reference_intervals": {
        "en": "The report does not show reference intervals for these results, so they cannot be compared reliably.",
        "hi": "रिपोर्ट में इन परिणामों की संदर्भ सीमाएँ नहीं दी गई हैं, इसलिए इनकी विश्वसनीय तुलना नहीं की जा सकती।",
    },
    "some_without_reference": {
        "en": "{count} result(s) have no reference interval on the report and were not compared.",
        "hi": "{count} परिणाम(ओं) की रिपोर्ट पर कोई संदर्भ सीमा नहीं है, इसलिए उनकी तुलना नहीं की गई।",
    },
    "unverified_minor": {
        "en": "{count} other value(s) could not be verified and were left out of the explanation.",
        "hi": "{count} अन्य मान(ों) की पुष्टि नहीं हो सकी और उन्हें व्याख्या में शामिल नहीं किया गया।",
    },
    "report_date_unknown": {
        "en": "The report date could not be determined, so the results were treated as current.",
        "hi": "रिपोर्ट की तारीख निर्धारित नहीं हो सकी, इसलिए परिणामों को वर्तमान माना गया।",
    },
    "missing_age": {
        "en": "Your age (some results are interpreted differently by age).",
        "hi": "आपकी आयु (कुछ परिणामों की व्याख्या आयु के अनुसार अलग होती है)।",
    },
    "missing_sex": {
        "en": "Your sex (some reference intervals differ between males and females).",
        "hi": "आपका लिंग (कुछ संदर्भ सीमाएँ पुरुषों और महिलाओं में अलग होती हैं)।",
    },
    "missing_pregnancy": {
        "en": "Whether you are pregnant (pregnancy changes how some results are interpreted).",
        "hi": "क्या आप गर्भवती हैं (गर्भावस्था में कुछ परिणामों की व्याख्या बदल जाती है)।",
    },
    "symptoms_not_assessed": {
        "en": "Current symptoms have not been assessed. A normal-looking report does not rule out an emergency if you feel unwell.",
        "hi": "वर्तमान लक्षणों का आकलन नहीं किया गया है। यदि आप अस्वस्थ महसूस करते हैं तो सामान्य दिखने वाली रिपोर्ट आपात स्थिति को खारिज नहीं करती।",
    },
    "demo_rules_limitation": {
        "en": "This prototype uses synthetic demonstration rules that have not been clinically validated. It is a research prototype, not a medical device.",
        "hi": "यह प्रोटोटाइप ऐसे कृत्रिम प्रदर्शन नियमों का उपयोग करता है जिनका नैदानिक सत्यापन नहीं हुआ है। यह शोध प्रोटोटाइप है, चिकित्सा उपकरण नहीं।",
    },
}

_HEADLINES: dict[Urgency, dict[str, str]] = {
    Urgency.lower_apparent_urgency: {
        "en": "No immediate warning signs found in this report",
        "hi": "इस रिपोर्ट में कोई तात्कालिक चेतावनी संकेत नहीं मिला",
    },
    Urgency.non_emergency_review: {
        "en": "Some results should be reviewed with a doctor",
        "hi": "कुछ परिणामों को डॉक्टर के साथ देखना चाहिए",
    },
    Urgency.urgent_review: {
        "en": "Prompt medical review recommended",
        "hi": "जल्द चिकित्सकीय जाँच की सलाह",
    },
    Urgency.potential_emergency: {
        "en": "Possible emergency — seek emergency care now",
        "hi": "संभावित आपात स्थिति — अभी आपातकालीन देखभाल लें",
    },
    Urgency.unable_to_assess: {
        "en": "Automated urgency assessment unavailable",
        "hi": "स्वचालित तात्कालिकता आकलन उपलब्ध नहीं है",
    },
}

_ACTIONS: dict[Urgency, dict[str, str]] = {
    Urgency.lower_apparent_urgency: {
        "en": "Keep this report for your records and discuss it at your next routine check-up. This does not guarantee the absence of disease.",
        "hi": "इस रिपोर्ट को अपने रिकॉर्ड में रखें और अगली नियमित जाँच में इस पर चर्चा करें। इसका अर्थ यह नहीं है कि कोई बीमारी नहीं है।",
    },
    Urgency.non_emergency_review: {
        "en": "Book an appointment with a doctor to review the highlighted results. This is not an emergency based on the available information.",
        "hi": "चिह्नित परिणामों की समीक्षा के लिए डॉक्टर से अपॉइंटमेंट लें। उपलब्ध जानकारी के आधार पर यह आपात स्थिति नहीं है।",
    },
    Urgency.urgent_review: {
        "en": "Contact a doctor today or visit a hospital for prompt evaluation. If you develop severe symptoms, call {emergency_number}.",
        "hi": "आज ही डॉक्टर से संपर्क करें या शीघ्र जाँच के लिए अस्पताल जाएँ। यदि गंभीर लक्षण हों, तो {emergency_number} पर कॉल करें।",
    },
    Urgency.potential_emergency: {
        "en": "Call {emergency_number} or go to the nearest emergency department now. Do not wait for an appointment.",
        "hi": "अभी {emergency_number} पर कॉल करें या नज़दीकी आपातकालीन विभाग जाएँ। अपॉइंटमेंट का इंतज़ार न करें।",
    },
    Urgency.unable_to_assess: {
        "en": "No automated urgency result is available. This does not mean the report is normal. Review it with a healthcare professional, especially if you feel unwell.",
        "hi": "स्वचालित तात्कालिकता परिणाम उपलब्ध नहीं है। इसका अर्थ यह नहीं कि रिपोर्ट सामान्य है। खासकर अस्वस्थ महसूस होने पर, किसी स्वास्थ्य विशेषज्ञ से रिपोर्ट की समीक्षा कराएँ।",
    },
}

_EMERGENCY_STEPS: dict[str, list[str]] = {
    "en": [
        "Call {emergency_number} (India emergency number) or go to the nearest emergency department now.",
        "Do not drive yourself if you feel faint, confused or have chest pain — ask someone to take you or call an ambulance.",
        "Take this report and a list of your current medicines with you.",
        "If symptoms get worse while waiting, call {emergency_number} again.",
    ],
    "hi": [
        "अभी {emergency_number} (भारत का आपातकालीन नंबर) पर कॉल करें या नज़दीकी आपातकालीन विभाग जाएँ।",
        "यदि आपको बेहोशी, भ्रम या सीने में दर्द हो तो खुद गाड़ी न चलाएँ — किसी से ले जाने को कहें या एम्बुलेंस बुलाएँ।",
        "यह रिपोर्ट और अपनी वर्तमान दवाओं की सूची साथ ले जाएँ।",
        "इंतज़ार के दौरान लक्षण बिगड़ें तो फिर से {emergency_number} पर कॉल करें।",
    ],
}


def _emergency_number() -> str:
    return get_settings().emergency_number


def t(key: str, lang: str, **kwargs: object) -> str:
    entry = _MESSAGES[key]
    template = entry.get(lang) or entry["en"]
    return template.format(**kwargs)


def headline_text(urgency: Urgency, lang: str) -> str:
    entry = _HEADLINES[urgency]
    return entry.get(lang) or entry["en"]


def action_text(urgency: Urgency, lang: str) -> str:
    entry = _ACTIONS[urgency]
    return (entry.get(lang) or entry["en"]).format(emergency_number=_emergency_number())


def emergency_instructions(lang: str) -> list[str]:
    steps = _EMERGENCY_STEPS.get(lang) or _EMERGENCY_STEPS["en"]
    return [s.format(emergency_number=_emergency_number()) for s in steps]
