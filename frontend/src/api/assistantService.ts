import axios from 'axios';
import api from './service';

export type SupportedAssistantLanguage = 'en' | 'hi' | 'te';

export type VerificationStatus =
  | 'VERIFIED_OFFICIAL'
  | 'LIVE_EXTERNAL_FORECAST'
  | 'GRIDDED_CLIMATOLOGY'
  | 'VERIFIED_STATIC_REFERENCE'
  | 'NEEDS_REVIEW';

export type VerifiedCategory =
  | 'market_price'
  | 'statistical_forecast'
  | 'weather_live'
  | 'climate_history'
  | 'crop_registry'
  | 'scheme_reference'
  | 'international_benchmark';

export type GapStatus =
  | 'MISSING_RECORDS'
  | 'UNAVAILABLE_INTEGRATION'
  | 'STALE_DATA'
  | 'INSUFFICIENT_COVERAGE'
  | 'MISSING_USER_INPUT'
  | 'UNVERIFIED_REQUIREMENT'
  | 'UNCONSENTED_SCOPE';

export type ReviewFlagStatus = 'VERIFIED' | 'NEEDS_REVIEW' | 'UNAVAILABLE';

export interface AssistantConsentScopes {
  crop_context: boolean;
  location_context: boolean;
  weather_context: boolean;
  soil_context: boolean;
  economics_context: boolean;
  market_context: boolean;
  scheme_context: boolean;
}

export interface CropContextInput {
  crop_name: string;
  variety?: string;
  grade?: string;
}

export interface LocationContextInput {
  country?: string;
  state?: string;
  district?: string;
  market_name?: string;
  canonical_market_id?: string;
}

export interface SoilContextInput {
  nitrogen_kg_ha?: number;
  phosphorus_value?: number;
  phosphorus_unit?: 'elemental_P_kg_ha' | 'P2O5_kg_ha';
  potassium_value?: number;
  potassium_unit?: 'elemental_K_kg_ha' | 'K2O_kg_ha';
  soil_ph?: number;
  organic_carbon_pct?: number;
  area_value?: number;
  area_unit?: 'acre' | 'hectare';
  target_n_kg_ha?: number;
  target_p2o5_kg_ha?: number;
  target_k2o_kg_ha?: number;
  phosphorus_source?: 'SSP_16' | 'DAP_18_46';
}

export interface EconomicsContextInput {
  currency?: 'INR';
  area_acres?: number;
  expected_yield_qtl_per_acre?: number;
  total_cultivation_cost_inr?: number;
  expected_selling_cost_inr?: number;
  expected_price_inr_per_qtl?: number;
}

export interface GroundedChatRequest {
  question: string;
  language: SupportedAssistantLanguage;
  consent: AssistantConsentScopes;
  crop?: CropContextInput;
  location?: LocationContextInput;
  soil?: SoilContextInput;
  economics?: EconomicsContextInput;
}

export interface VerifiedDataFact {
  fact_id: string;
  category: VerifiedCategory;
  label: string;
  value: string;
  unit?: string | null;
  source_name: string;
  source_type: string;
  source_reference?: string | null;
  observed_at?: string | null;
  retrieved_at?: string | null;
  as_of_date?: string | null;
  geographic_scope?: string | null;
  verification_status: VerificationStatus;
  variety?: string | null;
  grade?: string | null;
  data_classification?: string | null;
  is_direct_station_measurement?: boolean | null;
  is_fresh?: boolean | null;
  scheme_id?: string | null;
  portal_review_status?: ReviewFlagStatus | null;
  eligibility_review_status?: ReviewFlagStatus | null;
  required_documents_review_status?: ReviewFlagStatus | null;
  live_status_lookup_available?: boolean | null;
}

export interface UserInputAndDerivedItem {
  item_id: string;
  label: string;
  value: string;
  unit?: string | null;
  is_user_provided: boolean;
  provenance_label: 'USER_ENTERED_DATA' | 'DETERMINISTIC_CALCULATION';
  calculation_basis?: string | null;
  disclosures: string[];
}

export interface AiExplanationSection {
  summary: string;
  bullet_points: string[];
  cited_fact_ids: string[];
  is_ai_generated: boolean;
  explanation_mode: 'groq' | 'gemini' | 'deterministic_local_fallback';
  safety_disclosures: string[];
}

export interface UnknownGapItem {
  gap_id: string;
  category: string;
  reason: string;
  status: GapStatus;
  next_step: string;
}

export interface GroundedChatSections {
  verified_data: VerifiedDataFact[];
  user_inputs_and_derived: UserInputAndDerivedItem[];
  ai_explanation: AiExplanationSection;
  unknown_gaps_and_next_steps: UnknownGapItem[];
}

export interface GroundedChatMetadata {
  provider: 'groq' | 'gemini' | 'rule_based_fallback';
  fallback_used: boolean;
  grounding_mode: 'evidence_backed' | 'evidence_sparse' | 'no_evidence_fallback';
  as_of_dates: Record<string, string>;
  context_scopes_used: string[];
  context_scopes_excluded: string[];
  language: SupportedAssistantLanguage;
  context_char_count: number;
  pii_redacted_count: number;
}

export interface GroundedChatResponse {
  sections: GroundedChatSections;
  metadata: GroundedChatMetadata;
  disclaimers: string[];
}

/**
 * Assemble a strict `POST /chat/grounded` request payload.
 * Guarantees disabled consent scopes NEVER leak optional context objects over the wire.
 */
export function buildGroundedChatPayload(input: {
  question: string;
  language: SupportedAssistantLanguage;
  consent: AssistantConsentScopes;
  crop?: CropContextInput;
  location?: LocationContextInput;
  soil?: SoilContextInput;
  economics?: EconomicsContextInput;
}): GroundedChatRequest {
  const cleanQuestion = input.question.trim();
  if (!cleanQuestion) {
    throw new Error('Please enter a non-empty agricultural question.');
  }

  const consent: AssistantConsentScopes = {
    crop_context: Boolean(input.consent.crop_context),
    location_context: Boolean(input.consent.location_context),
    weather_context: Boolean(input.consent.weather_context),
    soil_context: Boolean(input.consent.soil_context),
    economics_context: Boolean(input.consent.economics_context),
    market_context: Boolean(input.consent.market_context),
    scheme_context: Boolean(input.consent.scheme_context),
  };

  const payload: GroundedChatRequest = {
    question: cleanQuestion,
    language: input.language,
    consent,
  };

  if (consent.crop_context && input.crop?.crop_name?.trim()) {
    const cleanCrop: CropContextInput = {
      crop_name: input.crop.crop_name.trim(),
    };
    if (input.crop.variety?.trim()) cleanCrop.variety = input.crop.variety.trim();
    if (input.crop.grade?.trim()) cleanCrop.grade = input.crop.grade.trim();
    payload.crop = cleanCrop;
  }

  if (consent.location_context && input.location) {
    const cleanLoc: LocationContextInput = {};
    if (input.location.country?.trim()) cleanLoc.country = input.location.country.trim();
    if (input.location.state?.trim()) cleanLoc.state = input.location.state.trim();
    if (input.location.district?.trim()) cleanLoc.district = input.location.district.trim();
    if (input.location.market_name?.trim()) cleanLoc.market_name = input.location.market_name.trim();
    if (input.location.canonical_market_id?.trim()) {
      cleanLoc.canonical_market_id = input.location.canonical_market_id.trim();
    }
    if (
      cleanLoc.state ||
      cleanLoc.district ||
      cleanLoc.market_name ||
      cleanLoc.canonical_market_id
    ) {
      cleanLoc.country = cleanLoc.country || 'India';
      payload.location = cleanLoc;
    }
  }

  if (consent.soil_context && input.soil) {
    const s = input.soil;
    const cleanSoil: SoilContextInput = {};
    if (typeof s.nitrogen_kg_ha === 'number' && Number.isFinite(s.nitrogen_kg_ha)) {
      cleanSoil.nitrogen_kg_ha = s.nitrogen_kg_ha;
    }
    if (typeof s.phosphorus_value === 'number' && Number.isFinite(s.phosphorus_value)) {
      cleanSoil.phosphorus_value = s.phosphorus_value;
      cleanSoil.phosphorus_unit = s.phosphorus_unit ?? 'elemental_P_kg_ha';
    }
    if (typeof s.potassium_value === 'number' && Number.isFinite(s.potassium_value)) {
      cleanSoil.potassium_value = s.potassium_value;
      cleanSoil.potassium_unit = s.potassium_unit ?? 'elemental_K_kg_ha';
    }
    if (typeof s.soil_ph === 'number' && Number.isFinite(s.soil_ph)) {
      cleanSoil.soil_ph = s.soil_ph;
    }
    if (typeof s.organic_carbon_pct === 'number' && Number.isFinite(s.organic_carbon_pct)) {
      cleanSoil.organic_carbon_pct = s.organic_carbon_pct;
    }
    if (typeof s.area_value === 'number' && Number.isFinite(s.area_value) && s.area_value > 0) {
      cleanSoil.area_value = s.area_value;
      cleanSoil.area_unit = s.area_unit ?? 'acre';
    }
    if (typeof s.target_n_kg_ha === 'number' && Number.isFinite(s.target_n_kg_ha)) {
      cleanSoil.target_n_kg_ha = s.target_n_kg_ha;
    }
    if (typeof s.target_p2o5_kg_ha === 'number' && Number.isFinite(s.target_p2o5_kg_ha)) {
      cleanSoil.target_p2o5_kg_ha = s.target_p2o5_kg_ha;
    }
    if (typeof s.target_k2o_kg_ha === 'number' && Number.isFinite(s.target_k2o_kg_ha)) {
      cleanSoil.target_k2o_kg_ha = s.target_k2o_kg_ha;
    }
    if (s.phosphorus_source) {
      cleanSoil.phosphorus_source = s.phosphorus_source;
    }
    if (Object.keys(cleanSoil).length > 0) {
      payload.soil = cleanSoil;
    }
  }

  if (consent.economics_context && input.economics) {
    const e = input.economics;
    const cleanEcon: EconomicsContextInput = { currency: 'INR' };
    let hasValue = false;
    if (typeof e.area_acres === 'number' && Number.isFinite(e.area_acres) && e.area_acres > 0) {
      cleanEcon.area_acres = e.area_acres;
      hasValue = true;
    }
    if (
      typeof e.expected_yield_qtl_per_acre === 'number' &&
      Number.isFinite(e.expected_yield_qtl_per_acre) &&
      e.expected_yield_qtl_per_acre > 0
    ) {
      cleanEcon.expected_yield_qtl_per_acre = e.expected_yield_qtl_per_acre;
      hasValue = true;
    }
    if (
      typeof e.total_cultivation_cost_inr === 'number' &&
      Number.isFinite(e.total_cultivation_cost_inr) &&
      e.total_cultivation_cost_inr >= 0
    ) {
      cleanEcon.total_cultivation_cost_inr = e.total_cultivation_cost_inr;
      hasValue = true;
    }
    if (
      typeof e.expected_selling_cost_inr === 'number' &&
      Number.isFinite(e.expected_selling_cost_inr) &&
      e.expected_selling_cost_inr >= 0
    ) {
      cleanEcon.expected_selling_cost_inr = e.expected_selling_cost_inr;
    }
    if (
      typeof e.expected_price_inr_per_qtl === 'number' &&
      Number.isFinite(e.expected_price_inr_per_qtl) &&
      e.expected_price_inr_per_qtl > 0
    ) {
      cleanEcon.expected_price_inr_per_qtl = e.expected_price_inr_per_qtl;
      hasValue = true;
    }
    if (hasValue) {
      payload.economics = cleanEcon;
    }
  }

  return payload;
}

/**
 * Strictly validate response structure returned from `/chat/grounded`.
 * Rejects malformed or incomplete envelopes rather than rendering silent fallbacks.
 */
export function validateGroundedResponseShape(raw: unknown): GroundedChatResponse {
  if (!raw || typeof raw !== 'object') {
    throw new Error('Malformed advisor response: expected a structured JSON envelope.');
  }
  const obj = raw as Record<string, unknown>;
  const sections = obj.sections as Record<string, unknown> | undefined;
  const metadata = obj.metadata as Record<string, unknown> | undefined;
  if (!sections || typeof sections !== 'object' || !metadata || typeof metadata !== 'object') {
    throw new Error('Malformed advisor response: missing epistemic sections or metadata.');
  }
  const aiExp = sections.ai_explanation as Record<string, unknown> | undefined;
  if (
    !Array.isArray(sections.verified_data) ||
    !Array.isArray(sections.user_inputs_and_derived) ||
    !aiExp ||
    typeof aiExp.summary !== 'string' ||
    !Array.isArray(sections.unknown_gaps_and_next_steps) ||
    typeof metadata.provider !== 'string'
  ) {
    throw new Error('Malformed advisor response: incomplete 4-part grounded schema.');
  }
  return obj as unknown as GroundedChatResponse;
}

export function normalizeGroundedApiError(error: unknown): {
  kind: 'cancelled' | 'rate_limit' | 'validation' | 'timeout' | 'network' | 'unavailable';
  message: string;
} {
  if (axios.isCancel(error) || (error as { name?: string })?.name === 'AbortError') {
    return { kind: 'cancelled', message: 'Request cancelled.' };
  }
  if (axios.isAxiosError(error)) {
    const status = error.response?.status;
    if (status === 429) {
      return {
        kind: 'rate_limit',
        message: 'Rate limit reached for grounded assistant requests. Wait a minute before retrying.',
      };
    }
    if (status === 400 || status === 413 || status === 422) {
      const detail = (error.response?.data as { detail?: unknown })?.detail;
      const detailMsg =
        typeof detail === 'string'
          ? detail
          : 'Input values or question format failed backend schema validation.';
      return { kind: 'validation', message: detailMsg };
    }
    if (status === 503) {
      return {
        kind: 'unavailable',
        message: 'Grounded agricultural advisor service is temporarily unavailable (HTTP 503).',
      };
    }
    if (error.code === 'ECONNABORTED' || String(error.message).toLowerCase().includes('timeout')) {
      return {
        kind: 'timeout',
        message: 'The request timed out before the advisor responded. Check backend status and retry.',
      };
    }
    if (!error.response) {
      return {
        kind: 'network',
        message: 'Unable to reach the AgroPulse backend API. Verify the server is running and retry.',
      };
    }
  }
  if (error instanceof Error && error.message) {
    return { kind: 'unavailable', message: error.message };
  }
  return {
    kind: 'unavailable',
    message: 'Unexpected error communicating with the grounded advisor endpoint.',
  };
}

export async function sendGroundedQuestion(
  request: GroundedChatRequest,
  options?: { signal?: AbortSignal }
): Promise<GroundedChatResponse> {
  const response = await api.post('/chat/grounded', request, {
    signal: options?.signal,
    timeout: 25000,
  });
  return validateGroundedResponseShape(response.data);
}
