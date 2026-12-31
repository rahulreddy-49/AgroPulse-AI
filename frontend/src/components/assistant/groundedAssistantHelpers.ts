import type {
  AssistantConsentScopes,
  GapStatus,
  GroundedChatResponse,
  ReviewFlagStatus,
  SupportedAssistantLanguage,
  VerificationStatus,
  VerifiedDataFact,
} from '../../api/assistantService';
import type { BadgeTone } from '../ui';

export type ConsentScopeKey = keyof AssistantConsentScopes;

export interface ConsentScopeMeta {
  key: ConsentScopeKey;
  labelKey: string;
  descriptionKey: string;
  dependencyNoteKey?: string;
}

export interface SuggestedPromptCategory {
  id:
    | 'markets'
    | 'crop-soil'
    | 'weather'
    | 'economics'
    | 'schemes'
    | 'decision-support';
  titleKey: string;
  recommendedConsent: Partial<AssistantConsentScopes>;
  prompt: Record<SupportedAssistantLanguage, string>;
}

export interface AssistantConversationTurn {
  id: string;
  timestampIso: string;
  question: string;
  language: SupportedAssistantLanguage;
  consentSnapshot: AssistantConsentScopes;
  status: 'loading' | 'success' | 'error';
  response?: GroundedChatResponse;
  errorMessage?: string;
  errorKind?: string;
}

export function createDefaultAssistantConsent(): AssistantConsentScopes {
  return {
    crop_context: false,
    location_context: false,
    weather_context: false,
    soil_context: false,
    economics_context: false,
    market_context: false,
    scheme_context: false,
  };
}

export function countEnabledConsentScopes(consent: AssistantConsentScopes): number {
  return (Object.values(consent) as boolean[]).filter(Boolean).length;
}

export const CONSENT_SCOPE_METADATA: readonly ConsentScopeMeta[] = [
  {
    key: 'crop_context',
    labelKey: 'scope_crop_label',
    descriptionKey: 'scope_crop_desc',
  },
  {
    key: 'location_context',
    labelKey: 'scope_location_label',
    descriptionKey: 'scope_location_desc',
  },
  {
    key: 'market_context',
    labelKey: 'scope_market_label',
    descriptionKey: 'scope_market_desc',
    dependencyNoteKey: 'scope_market_dep',
  },
  {
    key: 'weather_context',
    labelKey: 'scope_weather_label',
    descriptionKey: 'scope_weather_desc',
    dependencyNoteKey: 'scope_weather_dep',
  },
  {
    key: 'soil_context',
    labelKey: 'scope_soil_label',
    descriptionKey: 'scope_soil_desc',
  },
  {
    key: 'economics_context',
    labelKey: 'scope_econ_label',
    descriptionKey: 'scope_econ_desc',
  },
  {
    key: 'scheme_context',
    labelKey: 'scope_scheme_label',
    descriptionKey: 'scope_scheme_desc',
  },
] as const;

export const SUGGESTED_PROMPT_CATEGORIES: readonly SuggestedPromptCategory[] = [
  {
    id: 'markets',
    titleKey: 'cat_markets',
    recommendedConsent: { crop_context: true, location_context: true, market_context: true },
    prompt: {
      en: 'Check verified AGMARKNET modal prices and statistical forecast baselines for Turmeric in Nizamabad APMC.',
      hi: 'निज़ामाबाद APMC में हल्दी के सत्यापित AGMARKNET भाव और सांख्यिकीय पूर्वानुमान देखें।',
      te: 'నిజామాబాద్ APMC లో పసుపు ధృవీకరించబడిన AGMARKNET ధరలు మరియు గణాంక అంచనాలను చూడండి.',
    },
  },
  {
    id: 'crop-soil',
    titleKey: 'cat_crop_soil',
    recommendedConsent: { crop_context: true, soil_context: true },
    prompt: {
      en: 'Explain how to interpret my Soil Health Card pH/NPK readings and urea/DAP carrier equivalents safely.',
      hi: 'मेरे मृदा स्वास्थ्य कार्ड (SHC) के pH/NPK मान और यूरिया/DAP मात्रा को सुरक्षित रूप से समझाएं।',
      te: 'నా సాయిల్ హెల్త్ కార్డ్ pH/NPK రీడింగ్స్ మరియు యూరియా/DAP లెక్కలను సురక్షితంగా వివరించండి.',
    },
  },
  {
    id: 'weather',
    titleKey: 'cat_weather',
    recommendedConsent: { location_context: true, weather_context: true },
    prompt: {
      en: 'Compare live Open-Meteo weather outlook against NASA POWER gridded climate history for this region.',
      hi: 'इस क्षेत्र के लाइव Open-Meteo मौसम और NASA POWER ऐतिहासिक जलवायु डेटा की तुलना करें।',
      te: 'ఈ ప్రాంతానికి లైవ్ Open-Meteo వాతావరణం మరియు NASA POWER చారిత్రక డేటాను పోల్చండి.',
    },
  },
  {
    id: 'economics',
    titleKey: 'cat_economics',
    recommendedConsent: { crop_context: true, economics_context: true },
    prompt: {
      en: 'Calculate break-even price per quintal and pre-tax margin from my entered acreage and cultivation costs.',
      hi: 'मेरे दर्ज रकबे और खेती की लागत से प्रति क्विंटल ब्रेक-ईवन मूल्य और अनुमानित मार्जिन बताएं।',
      te: 'నేను ఇచ్చిన ఎకరాలు మరియు సాగు ఖర్చుల ఆధారంగా క్వింటాల్‌కు బ్రేక్-ఈవెన్ ధర లెక్కించండి.',
    },
  },
  {
    id: 'schemes',
    titleKey: 'cat_schemes',
    recommendedConsent: { scheme_context: true },
    prompt: {
      en: 'Summarize PMFBY statutory farmer premium ceilings, KCC 1800-180-1551 hours, and official portal review limits.',
      hi: 'PMFBY अधिकतम किसान प्रीमियम सीमा, KCC 1800-180-1551 समय और आधिकारिक पोर्टल सीमाएँ बताएं।',
      te: 'PMFBY గరిష్ట రైతు ప్రీమియం పరిమితులు, KCC 1800-180-1551 వివరాలు మరియు పోర్టల్ పరిమితులు చెప్పండి.',
    },
  },
  {
    id: 'decision-support',
    titleKey: 'cat_decision',
    recommendedConsent: { crop_context: true, location_context: true, market_context: true, weather_context: true },
    prompt: {
      en: 'Combine verified crop metadata, market observations, and live rain outlook to highlight what data is confirmed vs missing.',
      hi: 'सत्यापित फसल, मंडी और बारिश की जानकारी जोड़कर बताएं कि कौन सा डेटा उपलब्ध है और क्या अनुपलब्ध है।',
      te: 'ధృవీకరించబడిన పంట, మార్కెట్ మరియు వర్ష సూచనను కలిపి ఏ డేటా ఉందో, ఏమి లేదో చూపండి.',
    },
  },
] as const;

const COPY_DICTIONARY: Record<SupportedAssistantLanguage, Record<string, string>> = {
  en: {
    promise: 'Your agricultural decisions, backed by verified data.',
    title: 'AI Agricultural Assistant',
    subtitle: 'Source-grounded agronomy & market synthesis across 4 strict epistemic layers',
    grounding_badge: 'Source-Grounded · Consent-First',
    new_session: 'New Session',
    consent_title: 'Explicit Context Permissions',
    consent_subtitle: 'All scopes start OFF by default. Zero workspace profile or history is ever auto-attached.',
    disable_all: 'Disable All Scopes',
    scope_crop_label: 'Crop Context',
    scope_crop_desc: 'Resolves canonical crop & optional variety/grade metadata without guessing.',
    scope_location_label: 'Location Context',
    scope_location_desc: 'Uses minimum district/mandi granularity only (no street address or exact GPS PII).',
    scope_market_label: 'Market & Forecasts Context',
    scope_market_desc: 'Retrieves verified AGMARKNET prices, statistical baselines & benchmarks (zero synthetic fallback).',
    scope_market_dep: 'Requires Crop Context; uses Location Context if also enabled.',
    scope_weather_label: 'Weather & Climate Context',
    scope_weather_desc: 'Separates Open-Meteo live outlook from NASA POWER gridded 0.5° historical climatology.',
    scope_weather_dep: 'Requires Location Context.',
    scope_soil_label: 'Soil Health & NPK Context',
    scope_soil_desc: 'Evaluates your entered pH/NPK numbers & Urea/DAP/SSP/MOP bag math without claiming lab tests.',
    scope_econ_label: 'Farm Economics Context',
    scope_econ_desc: 'Computes break-even & pre-tax margins strictly from your entered assumptions.',
    scope_scheme_label: 'Govt Schemes & Services Context',
    scope_scheme_desc: 'Retrieves all 7 curated Stage 2.6 schemes, KCC 1800-180-1551 & PMFBY caps with NEEDS_REVIEW flags.',
    welcome_heading: 'Ask verified questions grounded in AgroPulse-AI platform records',
    welcome_intro:
      'Every answer separates retrieved platform evidence from your assumptions, AI synthesis, and missing/unavailable data. Sessions run strictly in browser memory with zero conversation persistence.',
    can_do_title: 'Supported Grounded Capabilities',
    cannot_do_title: 'Explicitly Unsupported / Unavailable',
    can_item_1: 'Exact variety/grade AGMARKNET spot series & causal walk-forward baselines (h=1,3,7)',
    can_item_2: 'Live Open-Meteo weather separated cleanly from NASA POWER gridded climatology',
    can_item_3: 'User-entered Soil Health Card math, Farm Economics break-even & Stage 2.6 KCC/PMFBY references',
    cannot_item_1: 'Voice STT/TTS (Bhashini) & photo plant-disease prescriptions remain unavailable',
    cannot_item_2: 'No live PM-KISAN DBT/e-KYC checks, PMFBY claim filing, or e-NAM live auctions',
    cannot_item_3: 'No live local directories for dealers, soil labs, cold storages, KVKs, or vet clinics',
    cat_markets: 'Market Prices & Comparison',
    cat_crop_soil: 'Crop & Soil Intelligence',
    cat_weather: 'Weather & Climate',
    cat_economics: 'Farm Economics',
    cat_schemes: 'Govt Schemes & Services',
    cat_decision: 'Integrated Decision Support',
    sec_verified: '1. Verified Data',
    sec_user: '2. User Inputs & Derived Calculations',
    sec_ai: '3. AI Explanation (Synthesis Only)',
    sec_gaps: '4. Unknown Gaps & Next Steps',
    ask_placeholder: 'Ask a crop, market, weather, economics, or scheme question...',
    send: 'Ask Assistant',
    sending: 'Grounding evidence...',
    copy_response: 'Copy Answer',
    copied: 'Copied',
    retry: 'Retry',
    privacy_active_note: 'Private default: 0 context scopes enabled. Enable specific toggles to retrieve local data.',
  },
  hi: {
    promise: 'आपके कृषि निर्णय, सत्यापित डेटा पर आधारित।',
    title: 'एआई कृषि सहायक (AI Assistant)',
    subtitle: '4 स्पष्ट ज्ञान-स्तरों में विभाजित स्रोत-आधारित कृषि एवं मंडी विश्लेषण',
    grounding_badge: 'स्रोत-आधारित · सहमति-प्रथम',
    new_session: 'नया सत्र',
    consent_title: 'स्पष्ट संदर्भ अनुमतियाँ (Consent)',
    consent_subtitle: 'सभी विकल्प डिफ़ॉल्ट रूप से बंद (OFF) हैं। कोई व्यक्तिगत डेटा या इतिहास स्वतः नहीं जोड़ा जाता।',
    disable_all: 'सभी बंद करें',
    scope_crop_label: 'फ़सल संदर्भ',
    scope_crop_desc: 'बिना अनुमान के प्रामाणिक फ़सल व किस्म मेटाडेटा जोड़ता है।',
    scope_location_label: 'स्थान संदर्भ (ज़िला/मंडी)',
    scope_location_desc: 'केवल न्यूनतम ज़िला/मंडी स्तर उपयोग करता है (कोई सटीक पता या फोन नहीं)।',
    scope_market_label: 'मंडी व पूर्वानुमान संदर्भ',
    scope_market_desc: 'सत्यापित AGMARKNET भाव व सांख्यिकीय पूर्वानुमान लाता है (कोई नकली भाव नहीं)।',
    scope_market_dep: 'फ़सल संदर्भ आवश्यक है; स्थान सक्षम होने पर मंडी जुड़ती है।',
    scope_weather_label: 'मौसम व जलवायु संदर्भ',
    scope_weather_desc: 'लाइव Open-Meteo पूर्वानुमान को NASA POWER ग्रिडेड इतिहास से अलग रखता है।',
    scope_weather_dep: 'स्थान संदर्भ आवश्यक है।',
    scope_soil_label: 'मृदा स्वास्थ्य व NPK संदर्भ',
    scope_soil_desc: 'लैब परीक्षण का दावा किए बिना आपके दर्ज pH/NPK व खाद गणना दिखाता है।',
    scope_econ_label: 'कृषि अर्थशास्त्र संदर्भ',
    scope_econ_desc: 'केवल आपके दर्ज खर्च व उपज अनुमानों से ब्रेक-ईवन गणना करता है।',
    scope_scheme_label: 'सरकारी योजना व सेवा संदर्भ',
    scope_scheme_desc: '7 क्यूरेटेड योजनाएँ, KCC 1800-180-1551 और PMFBY सीमाएँ NEEDS_REVIEW स्थिति सहित लाता है।',
    welcome_heading: 'AgroPulse-AI के सत्यापित डेटा से जुड़े प्रश्न पूछें',
    welcome_intro:
      'हर उत्तर सत्यापित तथ्य, उपयोगकर्ता अनुमान, AI व्याख्या और अनुपलब्ध जानकारी को अलग दिखाता है। चैट केवल वर्तमान ब्राउज़र सत्र मेमोरी में रहती है।',
    can_do_title: 'उपलब्ध क्षमताएँ',
    cannot_do_title: 'असमर्थित / अनुपलब्ध सेवाएँ',
    can_item_1: 'सटीक किस्म/ग्रेड AGMARKNET भाव एवं सांख्यिकीय पूर्वानुमान (h=1,3,7)',
    can_item_2: 'लाइव Open-Meteo मौसम बनाम NASA POWER ग्रिडेड जलवायु अंतर',
    can_item_3: 'उपयोगकर्ता-दर्ज SHC खाद गणना, कृषि ब्रेक-ईवन एवं KCC/PMFBY संदर्भ',
    cannot_item_1: 'वॉइस STT/TTS (Bhashini) और पत्ती फोटो रोग-निदान उपलब्ध नहीं हैं',
    cannot_item_2: 'लाइव PM-KISAN DBT/e-KYC, PMFBY दावा या e-NAM बोली उपलब्ध नहीं हैं',
    cannot_item_3: 'डीलर, मृदा लैब, कोल्ड स्टोरेज, KVK या पशु चिकित्सालय निर्देशिका अनुपलब्ध है',
    cat_markets: 'मंडी भाव व तुलना',
    cat_crop_soil: 'फ़सल व मृदा विज्ञान',
    cat_weather: 'मौसम व जलवायु',
    cat_economics: 'कृषि अर्थशास्त्र',
    cat_schemes: 'योजनाएँ व किसान सेवाएँ',
    cat_decision: 'समेकित निर्णय सहायता',
    sec_verified: '1. सत्यापित डेटा (Verified Data)',
    sec_user: '2. उपयोगकर्ता इनपुट व गणनाएँ',
    sec_ai: '3. AI व्याख्या (केवल संश्लेषण)',
    sec_gaps: '4. अज्ञात अंतर व अगले कदम',
    ask_placeholder: 'फ़सल, मंडी, मौसम, लागत या योजना से जुड़ा प्रश्न लिखें...',
    send: 'सलाह पूछें',
    sending: 'सत्यापित डेटा जोड़ा जा रहा है...',
    copy_response: 'उत्तर कॉपी करें',
    copied: 'कॉपी हुआ',
    retry: 'पुनः प्रयास करें',
    privacy_active_note: 'निजी डिफ़ॉल्ट: 0 अनुमतियाँ सक्रिय। डेटा-आधारित उत्तर के लिए आवश्यक विकल्प चुनें।',
  },
  te: {
    promise: 'మీ వ్యవసాయ నిర్ణయాలు, ధృవీకరించబడిన డేటా ఆధారంగా.',
    title: 'AI వ్యవసాయ సహాయకుడు (AI Assistant)',
    subtitle: '4 స్పష్టమైన ఎపిస్టెమిక్ విభాగాలతో మూల-ఆధారిత వ్యవసాయ మార్గదర్శనం',
    grounding_badge: 'డేటా-ఆధారిత · సమ్మతి-మొదట',
    new_session: 'కొత్త సెషన్',
    consent_title: 'స్పష్టమైన డేటా సమ్మతి (Consent)',
    consent_subtitle: 'అన్నీ డిఫాల్ట్‌గా OFF లో ఉంటాయి. సేవ్ చేసిన ప్రొఫైల్ లేదా చరిత్ర ఆటోమేటిక్‌గా పంపబడదు.',
    disable_all: 'అన్నీ ఆఫ్ చేయండి',
    scope_crop_label: 'పంట వివరాలు',
    scope_crop_desc: 'ఊహించకుండా ప్రామాణిక పంట & రకం మెటాడేటాను అందిస్తుంది.',
    scope_location_label: 'ప్రాంతం (జిల్లా/మార్కెట్)',
    scope_location_desc: 'కనీస జిల్లా/మండీ స్థాయిని మాత్రమే ఉపయోగిస్తుంది (వ్యక్తిగత చిరునామా లేదు).',
    scope_market_label: 'మార్కెట్ & అంచనాలు',
    scope_market_desc: 'ధృవీకరించబడిన AGMARKNET ధరలు & గణాంక అంచనాలను అందిస్తుంది (కృత్రిమ ధరలు లేవు).',
    scope_market_dep: 'పంట సమ్మతి అవసరం; ప్రాంతం ఇస్తే ఖచ్చిత మండీ జతవుతుంది.',
    scope_weather_label: 'వాతావరణం & శీతోష్ణస్థితి',
    scope_weather_desc: 'లైవ్ Open-Meteo అంచనాలను NASA POWER గ్రిడ్ చరిత్ర నుండి వేరుగా చూపుతుంది.',
    scope_weather_dep: 'ప్రాంత సమ్మతి అవసరం.',
    scope_soil_label: 'నేల ఆరోగ్యం & NPK లెక్కలు',
    scope_soil_desc: 'ల్యాబ్ పరీక్ష అని క్లెయిమ్ చేయకుండా మీరు ఇచ్చిన pH/NPK & ఎరువుల లెక్కలను ఇస్తుంది.',
    scope_econ_label: 'వ్యవసాయ ఆర్థిక అంశాలు',
    scope_econ_desc: 'మీరు ఇచ్చిన ఖర్చు & దిగుబడి అంచనాలతో బ్రేక్-ఈవెన్ లెక్కిస్తుంది.',
    scope_scheme_label: 'ప్రభుత్వ పథకాలు & సేవలు',
    scope_scheme_desc: '7 ప్రభుత్వ పథకాలు, KCC 1800-180-1551 & PMFBY పరిమితులను NEEDS_REVIEW తో చూపుతుంది.',
    welcome_heading: 'AgroPulse-AI ధృవీకరించబడిన డేటాపై ఆధారిత ప్రశ్నలు అడగండి',
    welcome_intro:
      'ప్రతి సమాధానం ధృవీకరించబడిన డేటా, మీ అంచనాలు, AI వివరణ మరియు లేని సమాచారాన్ని వేరుగా చూపుతుంది. సంభాషణ కేవలం ప్రస్తుత బ్రౌజర్ మెమరీలో మాత్రమే ఉంటుంది.',
    can_do_title: 'అందుబాటులో ఉన్న సామర్థ్యాలు',
    cannot_do_title: 'అందుబాటులో లేని / మినహాయించినవి',
    can_item_1: 'ఖచ్చిత రకం/గ్రేడ్ AGMARKNET ధరలు & గణాంక అంచనాలు (h=1,3,7)',
    can_item_2: 'లైవ్ Open-Meteo వాతావరణం మరియు NASA POWER చారిత్రక తేడా',
    can_item_3: 'వినియోగదారు SHC లెక్కలు, ఆర్థిక బ్రేక్-ఈవెన్ & KCC/PMFBY వివరాలు',
    cannot_item_1: 'వాయిస్ STT/TTS (భాషిణి) మరియు ఆకు ఫోటో వ్యాధి నిర్ధారణ అందుబాటులో లేవు',
    cannot_item_2: 'లైవ్ PM-KISAN DBT/e-KYC, PMFBY క్లెయిమ్ లేదా e-NAM వేలం లేవు',
    cannot_item_3: 'డీలర్లు, సాయిల్ ల్యాబ్‌లు, కోల్డ్ స్టోరేజ్, KVK లేదా పశువైద్య డైరెక్టరీలు లేవు',
    cat_markets: 'మార్కెట్ ధరలు & పోలిక',
    cat_crop_soil: 'పంట & నేల విజ్ఞానం',
    cat_weather: 'వాతావరణం & శీతోష్ణస్థితి',
    cat_economics: 'వ్యవసాయ ఆర్థికం',
    cat_schemes: 'ప్రభుత్వ పథకాలు & సేవలు',
    cat_decision: 'సమీకృత నిర్ణయ సహాయం',
    sec_verified: '1. ధృవీకరించబడిన డేటా',
    sec_user: '2. మీ అంచనాలు & లెక్కలు',
    sec_ai: '3. AI వివరణ (సంశ్లేషణ మాత్రమే)',
    sec_gaps: '4. లోటుపాట్లు & తదుపరి చర్యలు',
    ask_placeholder: 'పంట, మార్కెట్, వాతావరణం, ఖర్చు లేదా పథకం గురించి అడగండి...',
    send: 'సహాయకుడిని అడగండి',
    sending: 'ధృవీకరించిన డేటా సేకరిస్తోంది...',
    copy_response: 'సమాధానం కాపీ',
    copied: 'కాపీ అయింది',
    retry: 'మళ్లీ ప్రయత్నించండి',
    privacy_active_note: 'ప్రైవేట్ డిఫాల్ట్: 0 అనుమతులు ఆన్‌లో ఉన్నాయి. డేటా-ఆధారిత సమాధానం కోసం కావలసినవి ఎంచుకోండి.',
  },
};

export function translateAssistantText(
  lang: SupportedAssistantLanguage,
  key: string
): string {
  return COPY_DICTIONARY[lang]?.[key] ?? COPY_DICTIONARY.en[key] ?? key;
}

export function badgeForVerificationStatus(status: VerificationStatus): {
  tone: BadgeTone;
  label: string;
} {
  if (status === 'VERIFIED_OFFICIAL') return { tone: 'verified', label: 'Verified Official' };
  if (status === 'LIVE_EXTERNAL_FORECAST') return { tone: 'live', label: 'Live External API' };
  if (status === 'GRIDDED_CLIMATOLOGY') return { tone: 'forecast', label: 'Gridded 0.5° Model' };
  if (status === 'VERIFIED_STATIC_REFERENCE') return { tone: 'info', label: 'Curated Static Ref' };
  return { tone: 'warning', label: 'Needs Review' };
}

export function badgeForReviewFlag(status: ReviewFlagStatus | null | undefined, prefix: string): {
  tone: BadgeTone;
  label: string;
} | null {
  if (!status) return null;
  if (status === 'VERIFIED') return { tone: 'verified', label: `${prefix}: Verified` };
  if (status === 'NEEDS_REVIEW') return { tone: 'warning', label: `${prefix}: Needs Review` };
  return { tone: 'blocked', label: `${prefix}: Unavailable` };
}

export function badgeForGapStatus(status: GapStatus): { tone: BadgeTone; label: string } {
  if (status === 'UNAVAILABLE_INTEGRATION') return { tone: 'blocked', label: 'Unavailable' };
  if (status === 'STALE_DATA') return { tone: 'warning', label: 'Stale Data' };
  if (status === 'UNCONSENTED_SCOPE') return { tone: 'neutral', label: 'Consent Off' };
  if (status === 'MISSING_USER_INPUT') return { tone: 'info', label: 'Input Needed' };
  if (status === 'UNVERIFIED_REQUIREMENT') return { tone: 'warning', label: 'Needs Official Verification' };
  if (status === 'INSUFFICIENT_COVERAGE') return { tone: 'warning', label: 'Limited Coverage' };
  return { tone: 'warning', label: 'No Verified Records' };
}

export function badgeForProvider(provider: 'groq' | 'gemini' | 'rule_based_fallback'): {
  tone: BadgeTone;
  label: string;
} {
  if (provider === 'groq') return { tone: 'info', label: 'Runtime Telemetry: Groq' };
  if (provider === 'gemini') return { tone: 'info', label: 'Runtime Telemetry: Gemini' };
  return { tone: 'neutral', label: 'Runtime Telemetry: Deterministic Local Fallback' };
}

export function formatFactSourceKindLabel(fact: VerifiedDataFact): string {
  if (fact.category === 'scheme_reference') return 'Curated Static Official Reference';
  if (fact.category === 'weather_live') return 'Live External Forecast (Open-Meteo)';
  if (fact.category === 'climate_history') {
    return 'Gridded Satellite/Reanalysis Climatology (NOT Local Field Sensor)';
  }
  if (fact.category === 'market_price') return 'Verified SQLite AGMARKNET Observation';
  if (fact.category === 'statistical_forecast') return 'Causal Walk-Forward Statistical Baseline';
  if (fact.category === 'international_benchmark') return 'International Reference Benchmark';
  return 'Canonical Registry Reference';
}

export function deriveGroundedFollowups(
  resp: GroundedChatResponse,
  lang: SupportedAssistantLanguage
): string[] {
  const used = new Set(resp.metadata.context_scopes_used);
  const gapIds = new Set(resp.sections.unknown_gaps_and_next_steps.map((g) => g.gap_id));
  const out: string[] = [];

  if (used.has('market_context') && gapIds.has('gap_market_series_disambiguation')) {
    out.push(
      lang === 'hi'
        ? 'कृपया सटीक किस्म और ग्रेड के साथ अलग-अलग मंडी श्रृंखला की तुलना समझाएं।'
        : lang === 'te'
          ? 'దయచేసి ఖచ్చితమైన రకం మరియు గ్రేడ్ ప్రకారం మండీ ధరల తేడాను వివరించండి.'
          : 'Explain how variety and grade isolation affect exact mandi spread comparisons.'
    );
  }
  if (used.has('weather_context')) {
    out.push(
      lang === 'hi'
        ? 'वर्तमान मौसम और ऐतिहासिक जलवायु के बीच अंतर से सिंचाई योजना कैसे बनाएं?'
        : lang === 'te'
          ? 'ప్రస్తుత వాతావరణం మరియు చారిత్రక గ్రిడ్ డేటా తేడాను నీటిపారుదల ప్రణాళికలో ఎలా వాడాలి?'
          : 'How should I separate live Open-Meteo rain windows from NASA POWER long-term climatology?'
    );
  }
  if (used.has('scheme_context')) {
    out.push(
      lang === 'hi'
        ? 'PMFBY फसल नुकसान सूचना की समय-सीमा और आवश्यक दस्तावेज़ जांच सूची बताएं।'
        : lang === 'te'
          ? 'PMFBY పంట నష్ట సమాచారం మరియు అధికారిక పోర్టల్‌లో తనిఖీ చేయాల్సిన పత్రాలు చెప్పండి.'
          : 'List official channels and NEEDS_REVIEW document checks required before PMFBY loss intimation.'
    );
  }
  if (out.length === 0) {
    out.push(
      lang === 'hi'
        ? 'सत्यापित AGMARKNET मंडी भाव और अनुमान देखने के लिए मुझे कौन से अनुमति विकल्प चुनने चाहिए?'
        : lang === 'te'
          ? 'ధృవీకరించబడిన AGMARKNET ధరలు మరియు అంచనాలు చూడటానికి ఏ సమ్మతి ఎంపికలు ఆన్ చేయాలి?'
          : 'Which consent toggles should I enable to review verified AGMARKNET crop prices and forecasts?'
    );
  }
  return out.slice(0, 3);
}

export function formatGroundedAnswerForClipboard(
  turn: AssistantConversationTurn
): string {
  if (!turn.response) return '';
  const r = turn.response;
  const parts: string[] = [
    `Question (${turn.language.toUpperCase()}): ${turn.question}`,
    `Provider Telemetry (not agricultural proof): ${r.metadata.provider} | Grounding: ${r.metadata.grounding_mode}`,
    '',
    '1. VERIFIED DATA:',
    ...(r.sections.verified_data.length > 0
      ? r.sections.verified_data.map((f) => `- [${f.fact_id}] ${f.label}: ${f.value} (${f.source_name})`)
      : ['- None retrieved for active consent settings.']),
    '',
    '2. USER INPUTS & DERIVED CALCULATIONS:',
    ...(r.sections.user_inputs_and_derived.length > 0
      ? r.sections.user_inputs_and_derived.map((u) => `- [${u.provenance_label}] ${u.label}: ${u.value}`)
      : ['- None supplied.']),
    '',
    '3. AI EXPLANATION (SYNTHESIS ONLY):',
    r.sections.ai_explanation.summary,
    ...r.sections.ai_explanation.bullet_points.map((b) => `- ${b}`),
    '',
    '4. UNKNOWN GAPS & NEXT STEPS:',
    ...(r.sections.unknown_gaps_and_next_steps.length > 0
      ? r.sections.unknown_gaps_and_next_steps.map((g) => `- [${g.status}] ${g.reason} -> ${g.next_step}`)
      : ['- No explicit gaps reported.']),
  ];
  return parts.join('\n');
}
