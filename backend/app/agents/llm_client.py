import json
import re
from typing import Any, Dict, List, Optional
from app.config import get_settings

LANGUAGE_NAMES: Dict[str, str] = {
    "en": "English",
    "ta": "Tamil",
    "te": "Telugu",
    "ml": "Malayalam",
    "hi": "Hindi",
    "gu": "Gujarati",
    "mr": "Marathi",
    "kn": "Kannada",
    "or": "Odia",
    "bn": "Bengali",
}

SCRIPT_RANGES = [
    ("ta", 0x0B80, 0x0BFF),
    ("te", 0x0C00, 0x0C7F),
    ("ml", 0x0D00, 0x0D7F),
    ("kn", 0x0C80, 0x0CFF),
    ("gu", 0x0A80, 0x0AFF),
    ("or", 0x0B00, 0x0B7F),
    ("bn", 0x0980, 0x09FF),
    ("hi", 0x0900, 0x097F),  # Devanagari (Hindi / Marathi)
]

VERDICT_L10N: Dict[str, Dict[str, str]] = {
    "SAFE": {
        "ta": "பாதுகாப்பு (SAFE)", "te": "సురక్షితం (SAFE)", "ml": "സുരക്ഷിതം (SAFE)",
        "hi": "सुरक्षित (SAFE)", "gu": "સુરક્ષિત (SAFE)", "mr": "सुरक्षित (SAFE)",
        "kn": "ಸುರಕ್ಷಿತ (SAFE)", "or": "ନିରାପଦ (SAFE)", "bn": "নিরাপদ (SAFE)",
    },
    "CAUTION": {
        "ta": "எச்சரிக்கை (CAUTION)", "te": "జాగ్రత్త (CAUTION)", "ml": "ജാഗ്രത (CAUTION)",
        "hi": "सावधानी (CAUTION)", "gu": "સાવચેતી (CAUTION)", "mr": "सावधानता (CAUTION)",
        "kn": "ಎಚ್ಚರಿಕೆ (CAUTION)", "or": "ସତର୍କତା (CAUTION)", "bn": "সতর্কতা (CAUTION)",
    },
    "NO-GO": {
        "ta": "தடை / ஆபத்து (NO-GO)", "te": "ప్రమాదం / వెళ్లవద్దు (NO-GO)", "ml": "അപകടം / പോകരുത് (NO-GO)",
        "hi": "खतरा / न जाएं (NO-GO)", "gu": "જોખમ / બંધ (NO-GO)", "mr": "धोका / बंदी (NO-GO)",
        "kn": "ಅಪಾಯ / ನಿಷೇಧ (NO-GO)", "or": "ବିପଦ / ବାରଣ (NO-GO)", "bn": "বিপদ / নিষেধ (NO-GO)",
    },
}

SPECIES_L10N: Dict[str, Dict[str, str]] = {
    "Yellowfin Tuna": {
        "ta": "மஞ்சள் சூரை (Soorai)", "te": "యెల్లోఫిన్ ట్యూనా (Tuna)", "ml": "മഞ്ഞച്ചിറകൻ ചൂര (Choora)",
        "hi": "पीलापन ट्यूना (Tuna)", "gu": "ટ્યૂના માછલી (Tuna)", "mr": "कुप्या / ट्यूना (Tuna)",
        "kn": "ಟ್ಯೂನಾ ಮೀನು (Tuna)", "or": "ଟୁନା ମାଛ (Tuna)", "bn": "টুনা মাছ (Tuna)",
    },
    "King Seer / Vanjaram": {
        "ta": "வஞ்சிரம் (Vanjaram)", "te": "వంజరం (Vanjaram)", "ml": "നെയ്മീൻ / അയക്കൂറ (Neymeen)",
        "hi": "सुरमई (Surmai)", "gu": "સુરમઈ (Surmai)", "mr": "सुरमई (Surmai)",
        "kn": "ಅಂಜಲ್ / ಸುರ್ಮೈ (Anjal)", "or": "କୋଣୀ / ସୁରମଇ (Surmai)", "bn": "সুরমাই (Surmai)",
    },
    "Indian Oil Sardine": {
        "ta": "மத்தி மீன் (Mathi)", "te": "నెత్తళ్లు / కవ్వాలు (Sardine)", "ml": "മത്തി / ചാള (Mathi)",
        "hi": "तारली / सार्डिन (Tarli)", "gu": "તારલી (Tarli)", "mr": "तारली (Tarli)",
        "kn": "ಬೂತಾಯಿ / ಮத்தி (Boothai)", "or": "କବଳା ମାଛ (Sardine)", "bn": "খয়রা / সার্ডিন",
    },
    "Indian Mackerel": {
        "ta": "அயிலை (Ayilai)", "te": "కానాగడత (Kanagadatha)", "ml": "അയല (Ayila)",
        "hi": "बांगड़ा (Bangda)", "gu": "બાંગડા (Bangda)", "mr": "बांगडा (Bangda)",
        "kn": "ಬಾಂಗುಡೆ (Bangude)", "or": "ବାଙ୍ଗଡା / କାଣାଗୁଡୁ", "bn": "বাংদা মাছ (Mackerel)",
    },
    "Tiger Prawn": {
        "ta": "கருப்பு இறால் (Eral)", "te": "పులి రొయ్య (Royya)", "ml": "കാരച്ചെമ്മീൻ (Chemmeen)",
        "hi": "बाघ झींगा (Jhinga)", "gu": "ઝીંગા (Jhinga)", "mr": "वाघ कोळंबी (Kolambi)",
        "kn": "ಸೀಗಡಿ (Sigadi)", "or": "ବାଘ ଚିଙ୍ଗୁଡ଼ି (Chingudi)", "bn": "বাগদা চিংড়ি (Chingri)",
    },
    "Silver Pomfret": {
        "ta": "வெள்ளை வாவல் (Vaval)", "te": "తెల్ల చందువ (Chanduva)", "ml": "വെള്ള ആവോലി (Avoli)",
        "hi": "सफेद पापलेट (Paplet)", "gu": "સફેદ પાપલેટ (Paplet)", "mr": "पांढरा पापलेट (Paplet)",
        "kn": "ಬೆಳ್ಳಿ ಮಾಂಜಿ (Manji)", "or": "ଧଳା ପାପଲେଟ୍ (Pomfret)", "bn": "সাদা পমফ্রেট / রূপচাঁদা",
    },
}

TIDE_PHASE_L10N: Dict[str, Dict[str, str]] = {
    "Flood": {
        "ta": "உயரும் அலை", "te": "ఆటు (పెరుగుతోంది)", "ml": "വേലിയേറ്റം (ഉയരുന്നു)",
        "hi": "उच्च ज्वार (बढ़ता हुआ)", "gu": "ભરતી (વધતી)", "mr": "भरती (वाढणारी)",
        "kn": "ಉಬ್ಬರ (ಏರುತ್ತಿದೆ)", "or": "ଜୁଆର (ବଢୁଛି)", "bn": "জোয়ার (বাড়ছে)",
    },
    "Ebb": {
        "ta": "இறங்கும் அலை", "te": "పోటు (తగ్గుతోంది)", "ml": "വേലിയിറക്കം (താഴുന്നു)",
        "hi": "भाटा (उतरता हुआ)", "gu": "ઓટ (ઘટતી)", "mr": "ओहोटी (उतरणारी)",
        "kn": "ಇಳಿತ (ಇಳಿಯುತ್ತಿದೆ)", "or": "ଭଟ୍ଟା (କମୁଛି)", "bn": "ভাটা (কমছে)",
    },
    "Slack": {
        "ta": "சமநிலை அலை", "te": "నిశ్చల పోటు", "ml": "നിശ്ചല ജലം",
        "hi": "स्थिर जल", "gu": "શાંત ભરતી", "mr": "स्थिर पाणी",
        "kn": "ಸಮಸ್ಥಿತಿ", "or": "ସ୍ଥିର ଜଳ", "bn": "স্থির জল",
    },
}


class LLMHelper:
    """Optional Gemini wrapper (google-genai) with fast deterministic fallbacks."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._client = None
        if self.settings.gemini_api_key:
            try:
                from google import genai
                from google.genai import types as genai_types
                self._client = genai.Client(
                    api_key=self.settings.gemini_api_key,
                    http_options=genai_types.HttpOptions(timeout=20_000),
                )
            except Exception:
                self._client = None

    @property
    def is_available(self) -> bool:
        return self._client is not None

    def detect_language(self, text: str, requested_language: str = "auto") -> str:
        """
        Automatic Language Identification (LID):
          - If user explicitly picked a language (!= 'auto'), honor it unless clear Indic script overrides.
          - Detects native Unicode scripts deterministically in <1ms.
          - Uses Gemini (if available) to identify Romanized Indic text when requested_language == 'auto'.
        """
        for ch in text:
            cp = ord(ch)
            for code, start, end in SCRIPT_RANGES:
                if start <= cp <= end:
                    # Distinguish Marathi-specific words on Devanagari
                    if code == "hi" and any(w in text for w in ["आहे", "आहेत", "मासे", "नाही", "होडी", "मासेमारी"]):
                        return "mr"
                    return code

        if requested_language != "auto":
            return requested_language

        # Fast heuristic for Romanized Indic vs plain English
        q = text.lower()
        if any(w in q for w in ["eppo", "epdi", "meen", "kadal", "naalai", "paathukaapu"]):
            return "ta"
        if any(w in q for w in ["samudram", "chepalu", "repu", "ela"]):
            return "te"
        if any(w in q for w in ["kadal", "matsyam", "naale", "surakshitham"]):
            return "ml"
        if any(w in q for w in ["machli", "samundar", "mausam", "kya", "surakshit"]):
            return "hi"
        if text.isascii() and any(w in q.split() for w in ["where", "what", "is", "are", "which", "why", "how", "safe", "tide", "wave", "route", "fish", "tuna", "tomorrow", "today", "show"]):
            return "en"

        if self._client is not None and len(text.strip()) > 3:
            try:
                resp = self._client.models.generate_content(
                    model=self.settings.gemini_model,
                    contents=(
                        "Identify the ISO 639-1 language code of this marine query from ONLY: "
                        "en, ta, te, ml, hi, gu, mr, kn, or, bn. Reply with ONLY the 2-letter code.\n"
                        f"Query: {text}"
                    ),
                )
                code = (resp.text or "en").strip().lower()[:2]
                if code in LANGUAGE_NAMES:
                    return code
            except Exception:
                pass

        return "en"

    def translate_advisory(
        self,
        english_advisory: str,
        target_lang: str,
        facts: Dict[str, Any],
    ) -> str:
        """
        Translates/localizes computed English advisory into Indian coastal language
        while strictly preserving numerical values, bearings, and Go/No-Go verdicts.
        """
        if target_lang == "en":
            return english_advisory

        lang_name = LANGUAGE_NAMES.get(target_lang, "Hindi")
        if self._client is not None:
            try:
                prompt = (
                    f"Translate and adapt this marine safety advisory into clear, natural {lang_name} "
                    "for coastal stakeholders. Preserve EVERY number, wave height, distance (km), compass bearing, "
                    "tide time, and SAFE/CAUTION/NO-GO status accurately without inventing extra data.\n\n"
                    f"Advisory:\n{english_advisory}"
                )
                resp = self._client.models.generate_content(
                    model=self.settings.gemini_model,
                    contents=prompt,
                )
                text = (resp.text or "").strip()
                if text:
                    return text
            except Exception:
                pass

        # Deterministic dynamic-fact template fallback (never hardcoded dummy numbers)
        return self._deterministic_template(target_lang, facts)

    def _localize_facts(self, lang: str, f: Dict[str, Any]) -> Dict[str, Any]:
        raw_verdict = f.get("verdict", "CAUTION")
        verdict = VERDICT_L10N.get(raw_verdict, {}).get(lang, raw_verdict)

        sp_list = f.get("species_list")
        if sp_list:
            species = ", ".join(SPECIES_L10N.get(s, {}).get(lang, s) for s in sp_list[:3])
        else:
            raw_sp = str(f.get("species", "Pelagic Fish"))
            parts = [p.strip() for p in raw_sp.split(",") if p.strip()]
            species = ", ".join(SPECIES_L10N.get(s, {}).get(lang, s) for s in parts) or raw_sp

        raw_phase = str(f.get("tide_phase", ""))
        if raw_phase and f.get("next_high_time"):
            phase_key = "Flood" if "Flood" in raw_phase else ("Ebb" if "Ebb" in raw_phase else "Slack")
            phase_loc = TIDE_PHASE_L10N.get(phase_key, {}).get(lang, raw_phase)
            hi_t = f.get("next_high_time", "N/A")
            hi_m = f.get("next_high_m", 0.0)
            lo_t = f.get("next_low_time", "N/A")
            lo_m = f.get("next_low_m", 0.0)
            tide_str = f"{phase_loc} | ↑ {hi_t} ({hi_m}m), ↓ {lo_t} ({lo_m}m)"
        else:
            tide_str = f.get("tide_note", "")

        return {**f, "verdict": verdict, "species": species, "tide_note": tide_str}

    def _deterministic_template(self, lang: str, f: Dict[str, Any]) -> str:
        f = self._localize_facts(lang, f)
        verdict = f.get("verdict", "CAUTION")
        harbor = f.get("harbor", "Harbor")
        landmark = f.get("landmark", "Lighthouse")
        dist = f.get("distance_km", 0.0)
        bearing = f.get("bearing", "N/A")
        wave = f.get("wave_hs_m", 0.0)
        wind = f.get("wind_kt", 0.0)
        species = f.get("species", "Pelagic Fish")
        tide = f.get("tide_note", "")

        if lang == "ta":
            return (
                f"**மீனவர் கடல் பாதுகாப்பு & மீன்பிடி ஆலோசனை (தமிழ்):**\n"
                f"- **நிலை:** **{verdict}** ({harbor})\n"
                f"- **வழித்தடம்:** {landmark} இலிருந்து **{dist} கி.மீ** தொலைவில், **{bearing}** திசையில் செல்லவும்.\n"
                f"- **கடல் நிலை:** அலை உயரம் **{wave} மீ**, காற்று **{wind} நாட்ஸ்**.\n"
                f"- **மீன் வகைகள்:** {species}.\n"
                f"- **அலை/ஓதம்:** {tide}"
            )
        if lang == "te":
            return (
                f"**మత్స్యకారుల సముద్ర సలహా (తెలుగు):**\n"
                f"- **స్థితి:** **{verdict}** ({harbor})\n"
                f"- **మార్గం:** {landmark} నుండి **{dist} కి.మీ** దూరంలో **{bearing}** దిశలో వెళ్లండి.\n"
                f"- **సముద్ర పరిస్థితి:** అలల ఎత్తు **{wave} మీ**, గాలి **{wind} నాట్స్**.\n"
                f"- **చేపలు:** {species}.\n"
                f"- **పోటు-పాటు:** {tide}"
            )
        if lang == "ml":
            return (
                f"**മത്സ്യത്തൊഴിലാളി കടൽ മുന്നറിയിപ്പ് (മലയാളം):**\n"
                f"- **നില:** **{verdict}** ({harbor})\n"
                f"- **ദിശ:** {landmark}-ൽ നിന്ന് **{dist} കി.മീ** അകലെ **{bearing}** ദിശയിലേക്ക്.\n"
                f"- **കടൽ അവസ്ഥ:** തിരമാല **{wave} മീ**, കാറ്റ് **{wind} നോട്സ്**.\n"
                f"- **മത്സ്യം:** {species}.\n"
                f"- **വേലിയേറ്റം:** {tide}"
            )
        if lang == "hi":
            return (
                f"**समुद्री सुरक्षा एवं मत्स्य परामर्श (हिन्दी):**\n"
                f"- **स्थिति:** **{verdict}** ({harbor})\n"
                f"- **मार्ग:** {landmark} से **{dist} किमी** दूरी पर **{bearing}** दिशा में जाएँ।\n"
                f"- **समुद्री स्थिति:** लहर की ऊँचाई **{wave} मी**, हवा **{wind} नॉट्स**।\n"
                f"- **प्रमुख मछलियाँ:** {species}।\n"
                f"- **ज्वार-भाटा:** {tide}"
            )
        if lang == "gu":
            return (
                f"**માછીમાર દરિયાઈ સલાહ (ગુજરાતી):**\n"
                f"- **સ્થિતિ:** **{verdict}** ({harbor})\n"
                f"- **દિશા અને અંતર:** {landmark} થી **{dist} કિ.મી.** દૂર **{bearing}** દિશામાં જાઓ.\n"
                f"- **દરિયાઈ સ્થિતિ:** મોજાંની ઊંચાઈ **{wave} મી**, પવન **{wind} નોટ્સ**.\n"
                f"- **મુખ્ય માછલીઓ:** {species}.\n"
                f"- **ભરતી-ઓટ:** {tide}"
            )
        if lang == "mr":
            return (
                f"**मच्छीमार सागरी सुरक्षा सल्ला (मराठी):**\n"
                f"- **स्थिती:** **{verdict}** ({harbor})\n"
                f"- **दिशा व अंतर:** {landmark} पासून **{dist} कि.मी.** अंतरावर **{bearing}** दिशेने जावे.\n"
                f"- **समुद्र स्थिती:** लाटांची उंची **{wave} मी**, वारा **{wind} नॉट्स**.\n"
                f"- **प्रमुख मासे:** {species}.\n"
                f"- **भरती-ओहोटी:** {tide}"
            )
        if lang == "kn":
            return (
                f"**ಮೀನುಗಾರರ ಸಮುದ್ರ ಸಲಹೆ (ಕನ್ನಡ):**\n"
                f"- **ಸ್ಥಿತಿ:** **{verdict}** ({harbor})\n"
                f"- **ಮಾರ್ಗ:** {landmark} ನಿಂದ **{dist} ಕಿ.ಮೀ** ದೂರದಲ್ಲಿ **{bearing}** ದಿಕ್ಕಿನಲ್ಲಿ ಸಾಗಿರಿ.\n"
                f"- **ಸಮುದ್ರ ಸ್ಥಿತಿ:** ಅಲೆ ಎತ್ತರ **{wave} ಮೀ**, ಗಾಳಿ **{wind} ನಾಟ್ಸ್**.\n"
                f"- **ಪ್ರಮುಖ ಮೀನುಗಳು:** {species}.\n"
                f"- **ಉಬ್ಬರವಿಳಿತ:** {tide}"
            )
        if lang == "or":
            return (
                f"**ମତ୍ସ୍ୟଜୀବୀ ସାମୁଦ୍ରିକ ସତର୍କତା (ଓଡ଼ିଆ):**\n"
                f"- **ସ୍ଥିତି:** **{verdict}** ({harbor})\n"
                f"- **ଦିଗ ଓ ଦୂରତା:** {landmark} ଠାରୁ **{dist} କି.ମି.** ଦୂର **{bearing}** ଦିଗରେ ଯାଆନ୍ତୁ।\n"
                f"- **ସମୁଦ୍ର ଅବସ୍ଥା:** ଜୁଆର/ତରଙ୍ଗ ଉଚ୍ଚତା **{wave} ମି.**, ପବନ **{wind} ନଟ୍**।\n"
                f"- **ପ୍ରମୁଖ ମାଛ:** {species}।\n"
                f"- **ଜୁଆର-ଭଟ୍ଟା:** {tide}"
            )
        if lang == "bn":
            return (
                f"**মৎস্যজীবী সামুদ্রিক পরামর্শ (বাংলা):**\n"
                f"- **অবস্থা:** **{verdict}** ({harbor})\n"
                f"- **দিক ও দূরত্ব:** {landmark} থেকে **{dist} কিমি** দূরে **{bearing}** দিকে যান।\n"
                f"- **সমুদ্রের অবস্থা:** ঢেউয়ের উচ্চতা **{wave} মি**, বাতাস **{wind} নট**।\n"
                f"- **প্রধান মাছ:** {species}।\n"
                f"- **জোয়ার-ভাটা:** {tide}"
            )
        return f"[{LANGUAGE_NAMES.get(lang, lang)}] Status: {verdict} | {harbor}: {dist} km {bearing} from {landmark}, Wave {wave}m, Wind {wind} kt. {tide}"

    # ------------------------------------------------------------------
    # Grounded generation (RAG): the LLM only sees computed facts + retrieved
    # passages and is instructed never to contradict the safety verdict.
    # ------------------------------------------------------------------
    def _generate(self, prompt: str) -> Optional[str]:
        if self._client is None:
            return None
        try:
            resp = self._client.models.generate_content(model=self.settings.gemini_model, contents=prompt)
            text = (resp.text or "").strip()
            return text or None
        except Exception:
            return None

    def grounded_answer(
        self,
        query: str,
        persona: str,
        language: str,
        facts: Dict[str, Any],
        passages: List[Dict[str, Any]],
        knowledge_only: bool = False,
    ) -> Optional[str]:
        """LLM narrative grounded strictly in computed facts and cited knowledge passages."""
        if self._client is None or not self.settings.llm_grounded_answers:
            return None
        lang_name = LANGUAGE_NAMES.get(language, "English")
        kb = "\n".join(f"[K{i + 1}] {p['title']} ({p['source']}): {p['text']}" for i, p in enumerate(passages))
        audience = {
            "fisherman": "a small-scale fisherman. Use short, plain sentences, practical directions and no jargon",
            "authority": "a port / fisheries authority officer. Be precise and operational",
            "researcher": "a marine scientist. Be technical and mention methods and uncertainty",
        }.get(persona, "a coastal stakeholder")
        task = (
            "Answer the question from the KNOWLEDGE passages. Use the LIVE FACTS only if they are relevant."
            if knowledge_only
            else "Summarise what the LIVE FACTS mean for the user's question, adding context from KNOWLEDGE where useful."
        )
        prompt = (
            "You are ORCA-Agents, an advisory-only marine decision-support assistant for Indian coastal waters.\n"
            f"Audience: {audience}. Write in {lang_name}. At most 110 words. Markdown bold allowed, no headings.\n"
            f"{task}\n"
            "RULES: (1) Use ONLY the facts and passages below; if something is not covered say you do not have that data. "
            "(2) Never change any number, distance, bearing, time or the verdict. "
            "(3) If verdict is NO-GO you must clearly say to stay in harbor and must not suggest any trip. "
            "(4) Cite knowledge passages inline as [K1], [K2]. "
            "(5) End by reminding to check official INCOIS / IMD advisories.\n\n"
            f"QUESTION: {query}\n\nLIVE FACTS (computed by verified tools):\n"
            f"{json.dumps(facts, ensure_ascii=False, default=str)}\n\n"
            f"KNOWLEDGE:\n{kb or '(none retrieved)'}"
        )
        return self._generate(prompt)

    @staticmethod
    def extractive_knowledge_answer(query: str, passages: List[Dict[str, Any]], max_sentences: int = 3) -> str:
        """Deterministic, citation-preserving answer when no LLM is configured."""
        if not passages:
            return (
                "I could not find this topic in the ORCA marine knowledge base. Try asking about fishing bans, "
                "IMBL boundaries, MPAs, sea state, cyclones, tides, PFZ methods or fish species."
            )
        stop = {
            "what", "which", "when", "where", "why", "how", "the", "and", "are", "for", "does", "with", "about",
            "explain", "tell", "define", "describe", "meaning", "rules", "india", "indian", "this", "that",
        }
        q_terms = {w for w in re.findall(r"[a-z0-9]+", query.lower()) if len(w) > 2 and w not in stop}
        scored = []
        for pi, p in enumerate(passages[:3]):
            for si, sent in enumerate(re.split(r"(?<=[.!?])\s+", p["text"])):
                overlap = len(q_terms & set(re.findall(r"[a-z0-9]+", sent.lower())))
                # Top passage is always eligible; secondary passages only when strongly on-topic.
                if pi > 0 and overlap < 3:
                    continue
                scored.append((overlap + (1.0 if pi == 0 else 0) - si * 0.05, pi, si, sent))
        scored.sort(key=lambda x: -x[0])
        picked = sorted(scored[:max_sentences], key=lambda x: (x[1], x[2]))
        body = " ".join(f"{s} [K{pi + 1}]" for _, pi, _, s in picked)
        return f"**From the ORCA marine knowledge base:** {body}"


llm_helper = LLMHelper()
