"""Opt-in language preferences for streamed chat replies."""

from typing import Literal

ReplyLanguage = Literal["en-IN", "hi-IN", "ta-IN", "te-IN", "ml-IN", "kn-IN"]

LANGUAGE_NAMES = {
    "en-IN": "Indian English", "hi-IN": "Hindi", "ta-IN": "Tamil",
    "te-IN": "Telugu", "ml-IN": "Malayalam", "kn-IN": "Kannada",
}

PREVIEW_REPLIES = {
    "en-IN": "Review the order preview and use its approval control when you’re ready.",
    "hi-IN": "ऑर्डर का पूर्वावलोकन देखें। तैयार होने पर पुष्टि बटन दबाएँ।",
    "ta-IN": "ஆர்டரின் முன்னோட்டத்தைப் பாருங்கள். தயாரானதும் உறுதிப்படுத்தும் பொத்தானை அழுத்துங்கள்.",
    "te-IN": "ఆర్డర్ ముందస్తు వివరాలను చూడండి. సిద్ధమైనప్పుడు నిర్ధారణ బటన్ నొక్కండి.",
    "ml-IN": "ഓർഡറിന്റെ പ്രിവ്യൂ പരിശോധിക്കുക. തയ്യാറാകുമ്പോൾ സ്ഥിരീകരണ ബട്ടൺ അമർത്തുക.",
    "kn-IN": "ಆರ್ಡರ್‌ನ ಪೂರ್ವವೀಕ್ಷಣೆಯನ್ನು ನೋಡಿ. ಸಿದ್ಧವಾದಾಗ ದೃಢೀಕರಣ ಬಟನ್ ಒತ್ತಿ.",
}

ORDER_REPLIES = {
    "en-IN": "Simulated order #{id} placed for ₹{total}.",
    "hi-IN": "₹{total} का सिम्युलेटेड ऑर्डर #{id} दर्ज हो गया है।",
    "ta-IN": "₹{total} மதிப்புள்ள மாதிரி ஆர்டர் #{id} பதிவு செய்யப்பட்டது.",
    "te-IN": "₹{total} విలువైన అనుకరణ ఆర్డర్ #{id} నమోదైంది.",
    "ml-IN": "₹{total} വിലയുള്ള അനുകരണ ഓർഡർ #{id} രേഖപ്പെടുത്തി.",
    "kn-IN": "₹{total} ಮೊತ್ತದ ಅನುಕರಣ ಆರ್ಡರ್ #{id} ದಾಖಲಾಗಿದೆ.",
}
