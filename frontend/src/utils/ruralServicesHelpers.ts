/**
 * AgroPulse-AI — Phase 2 Stage 2.6: Rural Services & Kisan Suvidha Domain Engine
 * Pure TypeScript module (zero React, JSX, DOM, network, storage, or database dependencies).
 *
 * Strict Non-Fabrication & Epistemic Rules:
 * - Never fabricates agro-input dealers, soil labs, WDRA/NHB cold storages, KVKs, or vet clinics.
 * - Never presents statutory PMFBY farmer-share ceilings (2%, 1.5%, 5%) as exact payable premiums.
 * - Never performs or implies live government DBT, e-KYC, policy, or claim-status operations.
 * - Never includes pesticide dosage prescriptions or veterinary medical prescriptions.
 * - Distinguishes user-entered facility notes cleanly from verified official government records.
 */

export type CapabilityClassification =
  | 'VERIFIED_STATIC_REFERENCE'
  | 'LOCAL_UTILITY'
  | 'STATUTORY_ESTIMATOR'
  | 'WORKFLOW_LINK'
  | 'LOCALIZED_UI_HELPER'
  | 'UNAVAILABLE_LIVE_DIRECTORY'
  | 'EXTERNAL_OFFICIAL_PORTAL'
  | 'STATIC_KNOWLEDGE_REFERENCE'
  | 'SAFE_TRIAGE_REFERENCE'
  | 'PREPARATION_WORKFLOW'
  | 'EXTERNAL_INTEGRATION'
  | 'AUTHORIZED_GOVERNMENT_OPERATION'
  | 'UNAVAILABLE';

export type ServiceAvailabilityStatus =
  | 'AVAILABLE_LOCAL_UTILITY'
  | 'AVAILABLE_STATIC_REFERENCE'
  | 'AVAILABLE_WORKFLOW_LINK'
  | 'EXTERNAL_PORTAL_ONLY'
  | 'UNAVAILABLE_LIVE_DIRECTORY'
  | 'UNAVAILABLE_GOVERNMENT_OPERATION'
  | 'NEEDS_REVIEW';

export type DataClassification =
  | 'USER_ENTERED_DATA'
  | 'VERIFIED_OFFICIAL_REFERENCE'
  | 'EXTERNAL_PORTAL_NAVIGATION'
  | 'UNAVAILABLE_LIVE_DATA';

export type VerificationReviewStatus = 'VERIFIED' | 'NEEDS_REVIEW' | 'UNAVAILABLE';

export type HelperOperationStatus =
  | 'success'
  | 'insufficient_information'
  | 'invalid_input'
  | 'needs_review'
  | 'unavailable';

export type KisanSuvidhaCategoryGroup =
  | 'INDEPENDENT_UTILITY'
  | 'DIRECTORY_OR_KNOWLEDGE'
  | 'CONSENT_OR_INTEGRATION_WORKFLOW';

export type KisanSuvidhaCategoryId =
  | 'kcc-helpline-hub'
  | 'pmfby-estimator-loss-prep'
  | 'post-harvest-pre-mandi-checklist'
  | 'bilingual-field-glossary'
  | 'input-dealers-directory'
  | 'soil-testing-labs-directory'
  | 'cold-storage-wdra-directory'
  | 'kvk-extension-directory'
  | 'veterinary-livestock-care'
  | 'govt-schemes-navigator'
  | 'consent-gated-call-composer'
  | 'pmfby-claim-readiness-handoff'
  | 'facility-notes-vs-verified-gate';

export interface SourceProvenance {
  sourceTitle: string;
  officialUrl?: string;
  verificationDate: string;
  reviewStatus: VerificationReviewStatus;
  note?: string;
}

export interface KisanSuvidhaCategoryDefinition {
  id: KisanSuvidhaCategoryId;
  order: number;
  title: string;
  shortTitle: string;
  description: string;
  group: KisanSuvidhaCategoryGroup;
  primaryClassification: CapabilityClassification;
  classifications: readonly CapabilityClassification[];
  availabilityStatus: ServiceAvailabilityStatus;
  dataClassification: DataClassification;
  usableWithoutSignIn: boolean;
  requiresUserInput: boolean;
  opensExternalPortal: boolean;
  officialPortalUrl?: string;
  internalRoute?: string;
  isLiveDirectory: boolean;
  isOfficialGovernmentOperation: boolean;
  warnings: readonly string[];
  limitations: readonly string[];
  source?: SourceProvenance;
}

export const STAGE_2_6_VERIFICATION_DATE = '2026-12-31';

export const KISAN_SUVIDHA_CATEGORIES: readonly KisanSuvidhaCategoryDefinition[] = [
  {
    id: 'kcc-helpline-hub',
    order: 1,
    title: 'KCC Helpline & Call-Prep Hub',
    shortTitle: 'KCC Helpline',
    description:
      'Static toll-free Kisan Call Centre reference (1800-180-1551) with a user-initiated plain-text call preparation helper.',
    group: 'INDEPENDENT_UTILITY',
    primaryClassification: 'VERIFIED_STATIC_REFERENCE',
    classifications: ['VERIFIED_STATIC_REFERENCE', 'LOCAL_UTILITY'],
    availabilityStatus: 'AVAILABLE_STATIC_REFERENCE',
    dataClassification: 'VERIFIED_OFFICIAL_REFERENCE',
    usableWithoutSignIn: true,
    requiresUserInput: false,
    opensExternalPortal: false,
    officialPortalUrl: 'https://krishivistar.gov.in/',
    isLiveDirectory: false,
    isOfficialGovernmentOperation: false,
    warnings: [
      'Telephone call initiation occurs only if the user chooses a standard tel: link on their own device.',
      'AgroPulse-AI does not place calls, transmit call logs, or register government support tickets.',
    ],
    limitations: [
      'Regional language routing depends on the caller telecom circle and KCC desk availability.',
    ],
    source: {
      sourceTitle: 'Ministry of Agriculture & Farmers Welfare — Kisan Call Centre / Krishi Vistar',
      officialUrl: 'https://krishivistar.gov.in/',
      verificationDate: STAGE_2_6_VERIFICATION_DATE,
      reviewStatus: 'VERIFIED',
    },
  },
  {
    id: 'pmfby-estimator-loss-prep',
    order: 2,
    title: 'PMFBY Premium Estimator & Loss-Intimation Preparation',
    shortTitle: 'PMFBY Estimator',
    description:
      'Indicative maximum farmer premium-share ceiling calculator (2% Kharif, 1.5% Rabi, 5% Annual Commercial/Horticultural) and loss-intimation prep aid.',
    group: 'INDEPENDENT_UTILITY',
    primaryClassification: 'STATUTORY_ESTIMATOR',
    classifications: ['STATUTORY_ESTIMATOR', 'PREPARATION_WORKFLOW'],
    availabilityStatus: 'AVAILABLE_LOCAL_UTILITY',
    dataClassification: 'VERIFIED_OFFICIAL_REFERENCE',
    usableWithoutSignIn: true,
    requiresUserInput: true,
    opensExternalPortal: false,
    officialPortalUrl: 'https://pmfby.gov.in/',
    isLiveDirectory: false,
    isOfficialGovernmentOperation: false,
    warnings: [
      'Output is a statutory maximum farmer-share ceiling estimate only, NOT an exact payable premium quote.',
      'Actual payable farmer premium depends on the state/district notified actuarial rate and may be lower.',
      'Does NOT verify notified Insurance Unit (IU), Scale of Finance, enrollment, or live claim status.',
    ],
    limitations: [
      'Zero live PMFBY API integration or actuarial rate table lookup.',
    ],
    source: {
      sourceTitle: 'Pradhan Mantri Fasal Bima Yojana (PMFBY) & PIB Premium Guidelines',
      officialUrl: 'https://pmfby.gov.in/',
      verificationDate: STAGE_2_6_VERIFICATION_DATE,
      reviewStatus: 'VERIFIED',
    },
  },
  {
    id: 'post-harvest-pre-mandi-checklist',
    order: 3,
    title: 'Post-Harvest & Pre-Mandi Operational Checklist',
    shortTitle: 'Pre-Mandi Prep',
    description:
      'Structured preparation workflow linking into AgroPulse-AI internal pre-mandi lots, dispatch notes, warehouse notes, and weather windows.',
    group: 'INDEPENDENT_UTILITY',
    primaryClassification: 'WORKFLOW_LINK',
    classifications: ['WORKFLOW_LINK', 'PREPARATION_WORKFLOW'],
    availabilityStatus: 'AVAILABLE_WORKFLOW_LINK',
    dataClassification: 'USER_ENTERED_DATA',
    usableWithoutSignIn: true,
    requiresUserInput: false,
    opensExternalPortal: false,
    internalRoute: '/marketplace',
    isLiveDirectory: false,
    isOfficialGovernmentOperation: false,
    warnings: [
      'Links to AgroPulse internal pre-mandi planning (/marketplace) — NOT official e-NAM auction bidding or settlement.',
    ],
    limitations: [
      'Requires user authentication only when saving persistent workspace or marketplace preparation records.',
    ],
  },
  {
    id: 'bilingual-field-glossary',
    order: 4,
    title: 'Bilingual Field Glossary & Farmer Quick Mode',
    shortTitle: 'EN / HI / TE UI',
    description:
      'Curated English, Hindi, and Telugu UI labels, category titles, and short glossary definitions with deterministic English fallback.',
    group: 'INDEPENDENT_UTILITY',
    primaryClassification: 'LOCALIZED_UI_HELPER',
    classifications: ['LOCALIZED_UI_HELPER'],
    availabilityStatus: 'AVAILABLE_LOCAL_UTILITY',
    dataClassification: 'VERIFIED_OFFICIAL_REFERENCE',
    usableWithoutSignIn: true,
    requiresUserInput: false,
    opensExternalPortal: false,
    isLiveDirectory: false,
    isOfficialGovernmentOperation: false,
    warnings: [
      'Scope is strictly limited to curated static UI labels, category headings, action buttons, and short glossary entries.',
      'Does NOT translate live API market rows, weather bulletins, or external government scheme PDFs.',
    ],
    limitations: [
      'Missing or unverified translation keys fall back safely to English.',
    ],
  },
  {
    id: 'input-dealers-directory',
    order: 5,
    title: 'Input Dealers — Seeds, Fertilizers & Pesticides',
    shortTitle: 'Input Dealers',
    description:
      'Disclosure-first status panel for licensed seed, fertilizer, and pesticide dealer verification portals and buyer inspection steps.',
    group: 'DIRECTORY_OR_KNOWLEDGE',
    primaryClassification: 'UNAVAILABLE_LIVE_DIRECTORY',
    classifications: ['UNAVAILABLE_LIVE_DIRECTORY', 'EXTERNAL_OFFICIAL_PORTAL'],
    availabilityStatus: 'UNAVAILABLE_LIVE_DIRECTORY',
    dataClassification: 'UNAVAILABLE_LIVE_DATA',
    usableWithoutSignIn: true,
    requiresUserInput: false,
    opensExternalPortal: true,
    officialPortalUrl: 'https://agricoop.nic.in/',
    isLiveDirectory: false,
    isOfficialGovernmentOperation: false,
    warnings: [
      'LIVE DIRECTORY UNAVAILABLE: Zero verified seed, fertilizer, or pesticide dealer records are present in AgroPulse-AI databases.',
      'No dealer phone numbers, stock availability, local retail prices, or license statuses are displayed.',
      'Does NOT prescribe agrochemicals, brands, or pesticide dosages.',
    ],
    limitations: [
      'Requires an approved official state/central licensing dataset integration before directory lookup can be enabled.',
    ],
  },
  {
    id: 'soil-testing-labs-directory',
    order: 6,
    title: 'Soil Testing Labs',
    shortTitle: 'Soil Labs',
    description:
      'Unavailable live soil-lab directory disclosure paired with official Soil Health Card portal links, ICAR soil sampling prep, and /crop-soil calculator handoff.',
    group: 'DIRECTORY_OR_KNOWLEDGE',
    primaryClassification: 'UNAVAILABLE_LIVE_DIRECTORY',
    classifications: ['UNAVAILABLE_LIVE_DIRECTORY', 'EXTERNAL_OFFICIAL_PORTAL', 'WORKFLOW_LINK'],
    availabilityStatus: 'UNAVAILABLE_LIVE_DIRECTORY',
    dataClassification: 'UNAVAILABLE_LIVE_DATA',
    usableWithoutSignIn: true,
    requiresUserInput: false,
    opensExternalPortal: true,
    officialPortalUrl: 'https://soilhealth.dac.gov.in/',
    internalRoute: '/crop-soil',
    isLiveDirectory: false,
    isOfficialGovernmentOperation: false,
    warnings: [
      'LIVE DIRECTORY UNAVAILABLE: Zero verified soil testing laboratory addresses, accreditation statuses, or booking slots are ingested.',
      'AgroPulse-AI does not book lab appointments or claim laboratory NABL accreditation.',
    ],
    limitations: [
      'Existing Soil Health Card interpreter on /crop-soil relies on user-entered lab results only.',
    ],
    source: {
      sourceTitle: 'Department of Agriculture & Farmers Welfare — National Soil Health Card Portal',
      officialUrl: 'https://soilhealth.dac.gov.in/',
      verificationDate: STAGE_2_6_VERIFICATION_DATE,
      reviewStatus: 'VERIFIED',
    },
  },
  {
    id: 'cold-storage-wdra-directory',
    order: 7,
    title: 'Cold Storages & WDRA Warehouses',
    shortTitle: 'Cold Storage',
    description:
      'Unavailable live warehouse/cold-storage directory disclosure with official WDRA e-NWR portal navigation and internal /marketplace warehouse notes handoff.',
    group: 'DIRECTORY_OR_KNOWLEDGE',
    primaryClassification: 'UNAVAILABLE_LIVE_DIRECTORY',
    classifications: ['UNAVAILABLE_LIVE_DIRECTORY', 'EXTERNAL_OFFICIAL_PORTAL', 'WORKFLOW_LINK'],
    availabilityStatus: 'UNAVAILABLE_LIVE_DIRECTORY',
    dataClassification: 'UNAVAILABLE_LIVE_DATA',
    usableWithoutSignIn: true,
    requiresUserInput: false,
    opensExternalPortal: true,
    officialPortalUrl: 'https://wdra.gov.in/',
    internalRoute: '/marketplace',
    isLiveDirectory: false,
    isOfficialGovernmentOperation: false,
    warnings: [
      'LIVE DIRECTORY UNAVAILABLE: Zero WDRA or NHB cold-storage directory, vacancy, or storage-tariff records exist in AgroPulse-AI.',
      'User-recorded warehouse entries inside /marketplace are strictly tagged USER_ENTERED_NOT_WDRA_VERIFIED_DIRECTORY.',
    ],
    limitations: [
      'Check registered warehouses and e-NWR eligibility directly on wdra.gov.in.',
    ],
    source: {
      sourceTitle: 'Warehousing Development and Regulatory Authority (WDRA)',
      officialUrl: 'https://wdra.gov.in/',
      verificationDate: STAGE_2_6_VERIFICATION_DATE,
      reviewStatus: 'VERIFIED',
    },
  },
  {
    id: 'kvk-extension-directory',
    order: 8,
    title: 'KVK & Agricultural Extension Centres',
    shortTitle: 'KVK Centres',
    description:
      'Unavailable live KVK directory disclosure linking to the official ICAR KVK portal alongside AgroPulse weather and crop intelligence tools.',
    group: 'DIRECTORY_OR_KNOWLEDGE',
    primaryClassification: 'UNAVAILABLE_LIVE_DIRECTORY',
    classifications: ['UNAVAILABLE_LIVE_DIRECTORY', 'EXTERNAL_OFFICIAL_PORTAL', 'WORKFLOW_LINK'],
    availabilityStatus: 'UNAVAILABLE_LIVE_DIRECTORY',
    dataClassification: 'UNAVAILABLE_LIVE_DATA',
    usableWithoutSignIn: true,
    requiresUserInput: false,
    opensExternalPortal: true,
    officialPortalUrl: 'https://kvk.icar.gov.in/',
    internalRoute: '/crop-soil',
    isLiveDirectory: false,
    isOfficialGovernmentOperation: false,
    warnings: [
      'LIVE DIRECTORY UNAVAILABLE: Zero district KVK scientist contacts, training schedules, or clinic addresses are stored locally.',
    ],
    limitations: [
      'Use kvk.icar.gov.in for official district Krishi Vigyan Kendra contact information.',
    ],
    source: {
      sourceTitle: 'Indian Council of Agricultural Research (ICAR) — KVK Portal',
      officialUrl: 'https://kvk.icar.gov.in/',
      verificationDate: STAGE_2_6_VERIFICATION_DATE,
      reviewStatus: 'VERIFIED',
    },
  },
  {
    id: 'veterinary-livestock-care',
    order: 9,
    title: 'Veterinary Services & Livestock Care',
    shortTitle: 'Livestock Care',
    description:
      'Unavailable live veterinary clinic roster disclosure plus verified 1962 Mobile Veterinary Unit helpline reference and non-clinical shelter prep checklist.',
    group: 'DIRECTORY_OR_KNOWLEDGE',
    primaryClassification: 'UNAVAILABLE_LIVE_DIRECTORY',
    classifications: ['UNAVAILABLE_LIVE_DIRECTORY', 'SAFE_TRIAGE_REFERENCE', 'VERIFIED_STATIC_REFERENCE'],
    availabilityStatus: 'UNAVAILABLE_LIVE_DIRECTORY',
    dataClassification: 'UNAVAILABLE_LIVE_DATA',
    usableWithoutSignIn: true,
    requiresUserInput: false,
    opensExternalPortal: false,
    isLiveDirectory: false,
    isOfficialGovernmentOperation: false,
    warnings: [
      'LIVE DIRECTORY UNAVAILABLE: Zero veterinary clinic, hospital, or doctor contact rosters are stored locally.',
      'Does NOT diagnose animal illness or prescribe veterinary medicines or dosages.',
    ],
    limitations: [
      'Dial 1962 (Department of Animal Husbandry & Dairying MVU toll-free helpline) or contact a qualified local veterinarian.',
    ],
    source: {
      sourceTitle: 'Department of Animal Husbandry & Dairying (DAHD) / PIB — 1962 Mobile Veterinary Units',
      officialUrl: 'https://pib.gov.in/',
      verificationDate: STAGE_2_6_VERIFICATION_DATE,
      reviewStatus: 'VERIFIED',
    },
  },
  {
    id: 'govt-schemes-navigator',
    order: 10,
    title: 'Government Agricultural Schemes Navigator',
    shortTitle: 'Govt Schemes',
    description:
      'Curated reference cards for 7 flagship central agricultural portals with explicit verification dates, review status tags, and outbound .gov.in links.',
    group: 'DIRECTORY_OR_KNOWLEDGE',
    primaryClassification: 'STATIC_KNOWLEDGE_REFERENCE',
    classifications: ['STATIC_KNOWLEDGE_REFERENCE', 'EXTERNAL_OFFICIAL_PORTAL'],
    availabilityStatus: 'EXTERNAL_PORTAL_ONLY',
    dataClassification: 'VERIFIED_OFFICIAL_REFERENCE',
    usableWithoutSignIn: true,
    requiresUserInput: false,
    opensExternalPortal: true,
    isLiveDirectory: false,
    isOfficialGovernmentOperation: false,
    warnings: [
      'Informational reference only — does NOT perform live PM-KISAN DBT status, e-KYC, loan sanction, or subsidy tracking.',
      'State-specific eligibility add-ons, cut-off dates, and financial norms vary and are marked NEEDS_REVIEW where not verified directly.',
    ],
    limitations: [
      'Users must verify live application eligibility and submit applications on official government portals.',
    ],
  },
  {
    id: 'consent-gated-call-composer',
    order: 11,
    title: 'Consent-Gated Call-Context Composer',
    shortTitle: 'Call Composer',
    description:
      'Opt-in preparation workflow allowing farmers to explicitly choose which context items to format into a plain-text helpline brief.',
    group: 'CONSENT_OR_INTEGRATION_WORKFLOW',
    primaryClassification: 'PREPARATION_WORKFLOW',
    classifications: ['PREPARATION_WORKFLOW', 'LOCAL_UTILITY'],
    availabilityStatus: 'AVAILABLE_LOCAL_UTILITY',
    dataClassification: 'USER_ENTERED_DATA',
    usableWithoutSignIn: true,
    requiresUserInput: true,
    opensExternalPortal: false,
    isLiveDirectory: false,
    isOfficialGovernmentOperation: false,
    warnings: [
      'Zero silent inclusion of saved workspace crops, locations, weather, or personal identifiers.',
      'Requires explicit user opt-in consent before attaching optional context fields.',
    ],
    limitations: [
      'Produces local plain text only; transmits zero network requests.',
    ],
  },
  {
    id: 'pmfby-claim-readiness-handoff',
    order: 12,
    title: 'PMFBY Claim Readiness Pack & External Portal Handoff',
    shortTitle: 'Loss Intimation',
    description:
      'Loss-intimation checklist and external portal navigation (Crop Insurance App, pmfby.gov.in, 14447) with explicit reporting-category caveats.',
    group: 'CONSENT_OR_INTEGRATION_WORKFLOW',
    primaryClassification: 'PREPARATION_WORKFLOW',
    classifications: ['PREPARATION_WORKFLOW', 'EXTERNAL_OFFICIAL_PORTAL'],
    availabilityStatus: 'EXTERNAL_PORTAL_ONLY',
    dataClassification: 'EXTERNAL_PORTAL_NAVIGATION',
    usableWithoutSignIn: true,
    requiresUserInput: false,
    opensExternalPortal: true,
    officialPortalUrl: 'https://pmfby.gov.in/',
    isLiveDirectory: false,
    isOfficialGovernmentOperation: false,
    warnings: [
      'Completing a local checklist does NOT submit a crop-loss intimation or register a claim.',
      'Reporting requirements depend on loss category (localized calamities / post-harvest vs area-wide CCE assessment) and official notifications.',
    ],
    limitations: [
      'Use Crop Insurance App, pmfby.gov.in, helpline 14447, or your bank/insurer directly for official loss intimation.',
    ],
    source: {
      sourceTitle: 'PMFBY National Crop Insurance Portal & Krishi Rakshak Helpline 14447',
      officialUrl: 'https://pmfby.gov.in/',
      verificationDate: STAGE_2_6_VERIFICATION_DATE,
      reviewStatus: 'VERIFIED',
    },
  },
  {
    id: 'facility-notes-vs-verified-gate',
    order: 13,
    title: 'User-Entered Facility Notes vs Verified Government Directories',
    shortTitle: 'Notes vs Verified',
    description:
      'Epistemic boundary model ensuring personal facility contacts or warehouse notes are never displayed or treated as verified government directories.',
    group: 'CONSENT_OR_INTEGRATION_WORKFLOW',
    primaryClassification: 'PREPARATION_WORKFLOW',
    classifications: ['PREPARATION_WORKFLOW'],
    availabilityStatus: 'AVAILABLE_LOCAL_UTILITY',
    dataClassification: 'USER_ENTERED_DATA',
    usableWithoutSignIn: true,
    requiresUserInput: true,
    opensExternalPortal: false,
    isLiveDirectory: false,
    isOfficialGovernmentOperation: false,
    warnings: [
      'Any user-entered dealer, warehouse, vet, or lab note is permanently classified as USER_ENTERED_DATA and unverified.',
    ],
    limitations: [
      'Cannot promote user-supplied facility notes into official verified directory status.',
    ],
  },
] as const;

export function getKisanSuvidhaCategoryById(
  id: string
): KisanSuvidhaCategoryDefinition | undefined {
  return KISAN_SUVIDHA_CATEGORIES.find((cat) => cat.id === id);
}

export function getUnavailableDirectoryCategories(): readonly KisanSuvidhaCategoryDefinition[] {
  return KISAN_SUVIDHA_CATEGORIES.filter(
    (cat) => cat.availabilityStatus === 'UNAVAILABLE_LIVE_DIRECTORY'
  );
}

export interface KisanSuvidhaMatrixSummary {
  totalCategories: number;
  independentUtilitiesCount: number;
  directoryOrKnowledgeCount: number;
  consentOrIntegrationCount: number;
  unavailableLiveDirectoriesCount: number;
  officialGovernmentOperationsCount: number;
}

export function summarizeKisanSuvidhaCategories(): KisanSuvidhaMatrixSummary {
  return {
    totalCategories: KISAN_SUVIDHA_CATEGORIES.length,
    independentUtilitiesCount: KISAN_SUVIDHA_CATEGORIES.filter(
      (c) => c.group === 'INDEPENDENT_UTILITY'
    ).length,
    directoryOrKnowledgeCount: KISAN_SUVIDHA_CATEGORIES.filter(
      (c) => c.group === 'DIRECTORY_OR_KNOWLEDGE'
    ).length,
    consentOrIntegrationCount: KISAN_SUVIDHA_CATEGORIES.filter(
      (c) => c.group === 'CONSENT_OR_INTEGRATION_WORKFLOW'
    ).length,
    unavailableLiveDirectoriesCount: getUnavailableDirectoryCategories().length,
    officialGovernmentOperationsCount: KISAN_SUVIDHA_CATEGORIES.filter(
      (c) => c.isOfficialGovernmentOperation
    ).length,
  };
}

// ---------------------------------------------------------------------------
// Category 13: User-Entered Facility Notes vs Verified Government Records Gate
// ---------------------------------------------------------------------------

export interface UserFacilityNoteInput {
  facilityName: string;
  facilityType: 'INPUT_DEALER' | 'SOIL_LAB' | 'COLD_STORAGE' | 'KVK' | 'VETERINARY' | 'OTHER';
  locationText?: string;
  contactText?: string;
  notes?: string;
}

export interface ClassifiedUserFacilityNote {
  status: HelperOperationStatus;
  dataClassification: 'USER_ENTERED_DATA';
  verificationBadge: 'USER_ENTERED_NOT_VERIFIED_DIRECTORY';
  isVerifiedGovernmentRecord: false;
  isWdbaOrGovernmentAccredited: false;
  normalizedNote: {
    facilityName: string;
    facilityType: UserFacilityNoteInput['facilityType'];
    locationText: string;
    contactText: string;
    notes: string;
  } | null;
  warning: string;
}

function normalizeText(value: unknown, maxLen = 280): string {
  if (typeof value !== 'string') return '';
  return value.replace(/\s+/g, ' ').trim().slice(0, maxLen);
}

export function classifyUserFacilityNote(
  input: Partial<UserFacilityNoteInput> | null | undefined
): ClassifiedUserFacilityNote {
  const facilityName = normalizeText(input?.facilityName, 140);
  if (!facilityName) {
    return {
      status: 'insufficient_information',
      dataClassification: 'USER_ENTERED_DATA',
      verificationBadge: 'USER_ENTERED_NOT_VERIFIED_DIRECTORY',
      isVerifiedGovernmentRecord: false,
      isWdbaOrGovernmentAccredited: false,
      normalizedNote: null,
      warning: 'Provide a facility name to record an unverified personal note.',
    };
  }
  const allowedTypes: ReadonlySet<UserFacilityNoteInput['facilityType']> = new Set([
    'INPUT_DEALER',
    'SOIL_LAB',
    'COLD_STORAGE',
    'KVK',
    'VETERINARY',
    'OTHER',
  ]);
  const facilityType =
    input?.facilityType && allowedTypes.has(input.facilityType) ? input.facilityType : 'OTHER';

  return {
    status: 'success',
    dataClassification: 'USER_ENTERED_DATA',
    verificationBadge: 'USER_ENTERED_NOT_VERIFIED_DIRECTORY',
    isVerifiedGovernmentRecord: false,
    isWdbaOrGovernmentAccredited: false,
    normalizedNote: {
      facilityName,
      facilityType,
      locationText: normalizeText(input?.locationText, 140),
      contactText: normalizeText(input?.contactText, 80),
      notes: normalizeText(input?.notes, 320),
    },
    warning:
      'User-entered personal note only. Not independently verified against government licensing, WDRA, or NABL registries.',
  };
}

// ---------------------------------------------------------------------------
// Category 1 & 9 Helplines & KCC Call-Prep Engine
// ---------------------------------------------------------------------------

export interface HelplineReference {
  id: string;
  name: string;
  tollFreeNumber: string;
  telHref: string;
  userInitiatedOnly: true;
  operatingHours: string;
  languagesNote: string;
  routingCaveat: string;
  source: SourceProvenance;
}

export const KCC_HELPLINE_REFERENCE: HelplineReference = {
  id: 'kcc-national',
  name: 'Kisan Call Centre (KCC)',
  tollFreeNumber: '1800-180-1551',
  telHref: 'tel:18001801551',
  userInitiatedOnly: true,
  operatingHours: '6:00 AM to 10:00 PM (7 days a week, including Sundays and public holidays)',
  languagesNote: '22 local/official languages routed by caller region and telecom circle',
  routingCaveat:
    'Requires manual caller dialing on a voice-capable device; AgroPulse-AI never places automatic calls.',
  source: {
    sourceTitle: 'Ministry of Agriculture & Farmers Welfare — Kisan Call Centre / Krishi Vistar',
    officialUrl: 'https://krishivistar.gov.in/',
    verificationDate: STAGE_2_6_VERIFICATION_DATE,
    reviewStatus: 'VERIFIED',
  },
};

export const PMFBY_HELPLINE_REFERENCE: HelplineReference = {
  id: 'pmfby-krishi-rakshak',
  name: 'PMFBY Krishi Rakshak Helpline',
  tollFreeNumber: '14447',
  telHref: 'tel:14447',
  userInitiatedOnly: true,
  operatingHours: 'Check current state/insurer helpline hours on pmfby.gov.in (NEEDS_REVIEW)',
  languagesNote: 'Regional crop-insurance support routed via PMFBY / participating insurer desks',
  routingCaveat:
    'Obtain and retain a Docket ID / Reference Number when reporting crop loss through official channels.',
  source: {
    sourceTitle: 'Pradhan Mantri Fasal Bima Yojana (PMFBY) National Crop Insurance Portal',
    officialUrl: 'https://pmfby.gov.in/',
    verificationDate: STAGE_2_6_VERIFICATION_DATE,
    reviewStatus: 'VERIFIED',
  },
};

export const MVU_VET_HELPLINE_REFERENCE: HelplineReference = {
  id: 'dahd-mvu-1962',
  name: 'Animal Husbandry Mobile Veterinary Unit (MVU) Helpline',
  tollFreeNumber: '1962',
  telHref: 'tel:1962',
  userInitiatedOnly: true,
  operatingHours: 'State/UT call-centre operating hours vary by jurisdiction (NEEDS_REVIEW)',
  languagesNote: 'State/UT veterinary call-centre routing',
  routingCaveat:
    'Doorstep MVU availability varies by state/UT coverage norm; AgroPulse-AI does not dispatch ambulances or prescribe veterinary treatment.',
  source: {
    sourceTitle: 'Department of Animal Husbandry & Dairying (DAHD) / PIB — 1962 MVU Programme',
    officialUrl: 'https://pib.gov.in/',
    verificationDate: STAGE_2_6_VERIFICATION_DATE,
    reviewStatus: 'VERIFIED',
  },
};

export interface KccCallPrepInput {
  crop?: string;
  stateOrDistrict?: string;
  growthStage?: string;
  questionOrIssue?: string;
  weatherContext?: string;
}

export interface KccCallPrepResult {
  status: HelperOperationStatus;
  hasUserContext: boolean;
  normalizedInput: {
    crop: string;
    stateOrDistrict: string;
    growthStage: string;
    questionOrIssue: string;
    weatherContext: string;
  };
  briefText: string;
  dataClassification: 'USER_ENTERED_DATA';
  transmitted: false;
  autoDialTriggered: false;
  savedWorkspaceRead: false;
  officialHelplineNumber: string;
  source: SourceProvenance;
  warnings: readonly string[];
}

export function formatKccCallBrief(
  input?: Partial<KccCallPrepInput> | null
): KccCallPrepResult {
  const normalized = {
    crop: normalizeText(input?.crop, 80),
    stateOrDistrict: normalizeText(input?.stateOrDistrict, 100),
    growthStage: normalizeText(input?.growthStage, 80),
    questionOrIssue: normalizeText(input?.questionOrIssue, 400),
    weatherContext: normalizeText(input?.weatherContext, 160),
  };

  const hasAny =
    normalized.crop.length > 0 ||
    normalized.stateOrDistrict.length > 0 ||
    normalized.growthStage.length > 0 ||
    normalized.questionOrIssue.length > 0 ||
    normalized.weatherContext.length > 0;

  const lines = [
    `KISAN CALL CENTRE (${KCC_HELPLINE_REFERENCE.tollFreeNumber}) — USER-PREPARED CALL BRIEF`,
    `Location (District / State): ${normalized.stateOrDistrict || '[Not provided]'}`,
    `Crop: ${normalized.crop || '[Not provided]'}`,
    `Crop Stage: ${normalized.growthStage || '[Not provided]'}`,
    `Weather Note (User-Supplied): ${normalized.weatherContext || '[Not provided]'}`,
    `Question / Issue: ${normalized.questionOrIssue || '[Describe symptom, input verification, or scheme query]'}`,
    'Note: Local plain-text preparation sheet only. No call placed or government ticket created.',
  ];

  return {
    status: hasAny ? 'success' : 'insufficient_information',
    hasUserContext: hasAny,
    normalizedInput: normalized,
    briefText: lines.join('\n'),
    dataClassification: 'USER_ENTERED_DATA',
    transmitted: false,
    autoDialTriggered: false,
    savedWorkspaceRead: false,
    officialHelplineNumber: KCC_HELPLINE_REFERENCE.tollFreeNumber,
    source: KCC_HELPLINE_REFERENCE.source,
    warnings: hasAny
      ? [
          'This brief contains user-entered notes only and was not sent externally.',
          'Tap the helpline link only when ready to dial 1800-180-1551 from your device.',
        ]
      : [
          'No crop, location, or question was supplied yet; template fields remain blank until filled.',
          'This brief contains user-entered notes only and was not sent externally.',
        ],
  };
}

// ---------------------------------------------------------------------------
// Category 2 & 12: PMFBY Statutory Farmer-Share Ceiling & Loss-Intimation Kit
// ---------------------------------------------------------------------------

export type PmfbyCropCategory =
  | 'KHARIF_FOOD_OILSEED'
  | 'RABI_FOOD_OILSEED'
  | 'ANNUAL_COMMERCIAL_HORTICULTURAL';

export interface PmfbyCategorySpec {
  id: PmfbyCropCategory;
  label: string;
  seasonSummary: string;
  maxFarmerSharePercent: number;
  source: SourceProvenance;
}

export const PMFBY_STATUTORY_CEILINGS: Readonly<Record<PmfbyCropCategory, PmfbyCategorySpec>> = {
  KHARIF_FOOD_OILSEED: {
    id: 'KHARIF_FOOD_OILSEED',
    label: 'Kharif Food & Oilseed Crops',
    seasonSummary: 'Kharif foodgrains, pulses & oilseeds (subject to state/district notification)',
    maxFarmerSharePercent: 2.0,
    source: {
      sourceTitle: 'PMFBY Operational Guidelines / PIB — Statutory Farmer Share Ceiling',
      officialUrl: 'https://pmfby.gov.in/',
      verificationDate: STAGE_2_6_VERIFICATION_DATE,
      reviewStatus: 'VERIFIED',
    },
  },
  RABI_FOOD_OILSEED: {
    id: 'RABI_FOOD_OILSEED',
    label: 'Rabi Food & Oilseed Crops',
    seasonSummary: 'Rabi foodgrains, pulses & oilseeds (subject to state/district notification)',
    maxFarmerSharePercent: 1.5,
    source: {
      sourceTitle: 'PMFBY Operational Guidelines / PIB — Statutory Farmer Share Ceiling',
      officialUrl: 'https://pmfby.gov.in/',
      verificationDate: STAGE_2_6_VERIFICATION_DATE,
      reviewStatus: 'VERIFIED',
    },
  },
  ANNUAL_COMMERCIAL_HORTICULTURAL: {
    id: 'ANNUAL_COMMERCIAL_HORTICULTURAL',
    label: 'Annual Commercial & Horticultural Crops',
    seasonSummary: 'Annual commercial and horticultural crops (subject to state/district notification)',
    maxFarmerSharePercent: 5.0,
    source: {
      sourceTitle: 'PMFBY Operational Guidelines / PIB — Statutory Farmer Share Ceiling',
      officialUrl: 'https://pmfby.gov.in/',
      verificationDate: STAGE_2_6_VERIFICATION_DATE,
      reviewStatus: 'VERIFIED',
    },
  },
};

export interface PmfbyEstimateInput {
  cropCategory?: string;
  sumInsuredInr?: unknown;
  cropName?: string;
  stateName?: string;
}

export interface PmfbyEstimateResult {
  status: HelperOperationStatus;
  errorMessage?: string;
  cropCategory: PmfbyCropCategory | null;
  categoryLabel: string | null;
  statutoryCapPercent: number | null;
  sumInsuredInr: number | null;
  maxIndicativeFarmerCeilingInr: number | null;
  isExactPayablePremium: false;
  isMaximumIndicativeCeiling: boolean;
  actuarialRateInrPercent: null;
  actuarialRateStatus: 'UNAVAILABLE_REQUIRES_OFFICIAL_NOTIFICATION';
  coverageConfirmed: false;
  enrollmentConfirmed: false;
  assumptions: readonly string[];
  disclosures: readonly string[];
  source: SourceProvenance;
}

const VALID_PMFBY_CATEGORIES: ReadonlySet<string> = new Set(
  Object.keys(PMFBY_STATUTORY_CEILINGS)
);

export function estimatePmfbyFarmerPremiumCeiling(
  input?: Partial<PmfbyEstimateInput> | null
): PmfbyEstimateResult {
  const baseSource = PMFBY_STATUTORY_CEILINGS.KHARIF_FOOD_OILSEED.source;
  const rawCategory = typeof input?.cropCategory === 'string' ? input.cropCategory.trim().toUpperCase() : '';
  const hasCategoryInput = rawCategory.length > 0;
  const hasSumInput =
    input !== null &&
    input !== undefined &&
    input.sumInsuredInr !== undefined &&
    input.sumInsuredInr !== null &&
    String(input.sumInsuredInr).trim() !== '';

  if (!hasCategoryInput || !hasSumInput) {
    return {
      status: 'insufficient_information',
      errorMessage:
        'Select a valid PMFBY crop/season category and enter a positive Sum Insured (INR) to compute the maximum indicative ceiling.',
      cropCategory: hasCategoryInput && VALID_PMFBY_CATEGORIES.has(rawCategory) ? (rawCategory as PmfbyCropCategory) : null,
      categoryLabel: null,
      statutoryCapPercent: null,
      sumInsuredInr: null,
      maxIndicativeFarmerCeilingInr: null,
      isExactPayablePremium: false,
      isMaximumIndicativeCeiling: false,
      actuarialRateInrPercent: null,
      actuarialRateStatus: 'UNAVAILABLE_REQUIRES_OFFICIAL_NOTIFICATION',
      coverageConfirmed: false,
      enrollmentConfirmed: false,
      assumptions: [],
      disclosures: [
        'Requires valid statutory category (KHARIF_FOOD_OILSEED, RABI_FOOD_OILSEED, or ANNUAL_COMMERCIAL_HORTICULTURAL) and positive Sum Insured.',
      ],
      source: baseSource,
    };
  }

  if (!VALID_PMFBY_CATEGORIES.has(rawCategory)) {
    return {
      status: 'invalid_input',
      errorMessage: `Unsupported or ambiguous PMFBY crop/season category '${rawCategory}'. Select Kharif Food/Oilseed (2%), Rabi Food/Oilseed (1.5%), or Annual Commercial/Horticultural (5%).`,
      cropCategory: null,
      categoryLabel: null,
      statutoryCapPercent: null,
      sumInsuredInr: null,
      maxIndicativeFarmerCeilingInr: null,
      isExactPayablePremium: false,
      isMaximumIndicativeCeiling: false,
      actuarialRateInrPercent: null,
      actuarialRateStatus: 'UNAVAILABLE_REQUIRES_OFFICIAL_NOTIFICATION',
      coverageConfirmed: false,
      enrollmentConfirmed: false,
      assumptions: [],
      disclosures: [
        'Ambiguous or unrecognized crop/season combinations are rejected instead of guessing a rate.',
      ],
      source: baseSource,
    };
  }

  const parsedSum =
    typeof input?.sumInsuredInr === 'number'
      ? input.sumInsuredInr
      : Number(String(input?.sumInsuredInr).trim());

  if (!Number.isFinite(parsedSum) || parsedSum <= 0) {
    return {
      status: 'invalid_input',
      errorMessage: 'Sum Insured must be a finite positive number greater than 0 INR.',
      cropCategory: rawCategory as PmfbyCropCategory,
      categoryLabel: PMFBY_STATUTORY_CEILINGS[rawCategory as PmfbyCropCategory].label,
      statutoryCapPercent:
        PMFBY_STATUTORY_CEILINGS[rawCategory as PmfbyCropCategory].maxFarmerSharePercent,
      sumInsuredInr: null,
      maxIndicativeFarmerCeilingInr: null,
      isExactPayablePremium: false,
      isMaximumIndicativeCeiling: false,
      actuarialRateInrPercent: null,
      actuarialRateStatus: 'UNAVAILABLE_REQUIRES_OFFICIAL_NOTIFICATION',
      coverageConfirmed: false,
      enrollmentConfirmed: false,
      assumptions: [],
      disclosures: [
        'Negative, zero, NaN, and infinite Sum Insured values are rejected.',
      ],
      source: PMFBY_STATUTORY_CEILINGS[rawCategory as PmfbyCropCategory].source,
    };
  }

  const spec = PMFBY_STATUTORY_CEILINGS[rawCategory as PmfbyCropCategory];
  const maxCeiling = Math.round(parsedSum * (spec.maxFarmerSharePercent / 100) * 100) / 100;

  return {
    status: 'success',
    cropCategory: spec.id,
    categoryLabel: spec.label,
    statutoryCapPercent: spec.maxFarmerSharePercent,
    sumInsuredInr: Math.round(parsedSum * 100) / 100,
    maxIndicativeFarmerCeilingInr: maxCeiling,
    isExactPayablePremium: false,
    isMaximumIndicativeCeiling: true,
    actuarialRateInrPercent: null,
    actuarialRateStatus: 'UNAVAILABLE_REQUIRES_OFFICIAL_NOTIFICATION',
    coverageConfirmed: false,
    enrollmentConfirmed: false,
    assumptions: [
      `Category applied: ${spec.label} (${spec.seasonSummary}).`,
      `Statutory maximum farmer-share ceiling applied: ${spec.maxFarmerSharePercent}% of user-supplied Sum Insured.`,
      'Actual payable farmer premium may be lower if the district/crop bidded actuarial rate is below the statutory cap.',
      'Notified crop eligibility, Insurance Unit (IU), Scale of Finance, cut-off dates, and state notifications determine official liability.',
    ],
    disclosures: [
      'Maximum indicative farmer-share ceiling only — NOT a guaranteed or exact payable premium quote.',
      'No actuarial rate or District Scale of Finance was fabricated.',
      'This calculation does NOT confirm policy issuance, enrollment, or insurance coverage.',
    ],
    source: spec.source,
  };
}

export interface PmfbyLossPrepInput {
  lossCategory?: 'LOCALIZED_CALAMITY' | 'POST_HARVEST_DRYING' | 'WIDESPREAD_AREA_YIELD' | 'UNSPECIFIED';
  lossDate?: string;
  lossTime?: string;
  crop?: string;
  affectedAreaText?: string;
  locationText?: string;
  hasGeotaggedPhotos?: boolean;
  existingApplicationReference?: string;
  insurerOrBankContact?: string;
}

export interface PmfbyLossChecklistItem {
  id: string;
  label: string;
  completed: boolean;
  reviewStatus: VerificationReviewStatus;
  guidanceNote: string;
}

export interface PmfbyLossPrepResult {
  status: HelperOperationStatus;
  errorMessage?: string;
  lossCategory: NonNullable<PmfbyLossPrepInput['lossCategory']>;
  deadlineCaveat: string;
  submitsOfficialClaim: false;
  satisfiesOfficialReportingRequirement: false;
  tracksClaimStatus: false;
  officialChannels: readonly {
    label: string;
    detail: string;
    officialUrl?: string;
    telHref?: string;
  }[];
  checklistItems: readonly PmfbyLossChecklistItem[];
  source: SourceProvenance;
}

export function buildPmfbyLossIntimationChecklist(
  input?: Partial<PmfbyLossPrepInput> | null
): PmfbyLossPrepResult {
  const rawDate = normalizeText(input?.lossDate, 20);
  if (rawDate && !/^\d{4}-\d{2}-\d{2}$/.test(rawDate)) {
    return {
      status: 'invalid_input',
      errorMessage: 'lossDate must use YYYY-MM-DD format when supplied.',
      lossCategory: 'UNSPECIFIED',
      deadlineCaveat:
        'Applicable crop-loss reporting timelines depend on the loss category and current official PMFBY operational guidelines.',
      submitsOfficialClaim: false,
      satisfiesOfficialReportingRequirement: false,
      tracksClaimStatus: false,
      officialChannels: [],
      checklistItems: [],
      source: PMFBY_HELPLINE_REFERENCE.source,
    };
  }

  const lossCategory = input?.lossCategory || 'UNSPECIFIED';
  const crop = normalizeText(input?.crop, 80);
  const affectedAreaText = normalizeText(input?.affectedAreaText, 80);
  const locationText = normalizeText(input?.locationText, 140);
  const lossTime = normalizeText(input?.lossTime, 20);
  const appRef = normalizeText(input?.existingApplicationReference, 60);
  const bankContact = normalizeText(input?.insurerOrBankContact, 100);

  const items: PmfbyLossChecklistItem[] = [
    {
      id: 'loss-date-time',
      label: 'Loss date & approximate occurrence time noted',
      completed: Boolean(rawDate),
      reviewStatus: 'VERIFIED',
      guidanceNote: rawDate
        ? `Recorded locally: ${rawDate}${lossTime ? ` ${lossTime}` : ''}.`
        : 'Record when the weather/loss event occurred before contacting official channels.',
    },
    {
      id: 'crop-affected-area',
      label: 'Crop name & affected area prepared',
      completed: Boolean(crop && affectedAreaText),
      reviewStatus: 'VERIFIED',
      guidanceNote:
        crop || affectedAreaText
          ? `Recorded locally: ${crop || 'Crop not entered'} | ${affectedAreaText || 'Area not entered'}.`
          : 'Note the insured crop and approximate damaged parcel area.',
    },
    {
      id: 'user-location-details',
      label: 'Village / Block / District location details ready',
      completed: Boolean(locationText),
      reviewStatus: 'VERIFIED',
      guidanceNote: locationText || 'Enter village/taluka/district to match your notified Insurance Unit.',
    },
    {
      id: 'evidence-photos',
      label: 'Geotagged damage photos or field evidence collected',
      completed: Boolean(input?.hasGeotaggedPhotos),
      reviewStatus: 'VERIFIED',
      guidanceNote:
        'Official Crop Insurance App workflows accept geo-tagged plot damage photos for individual loss assessment.',
    },
    {
      id: 'existing-policy-ref',
      label: 'Existing PMFBY policy / application reference ready (if held by user)',
      completed: Boolean(appRef),
      reviewStatus: 'NEEDS_REVIEW',
      guidanceNote: appRef
        ? 'Reference present in user checklist (kept local only; masked from general call briefs).'
        : 'Optional helper: have your bank receipt / NCIP application reference handy when contacting official portals.',
    },
    {
      id: 'bank-insurer-prep',
      label: 'Financing bank / insurance company / agriculture officer contact identified',
      completed: Boolean(bankContact),
      reviewStatus: 'VERIFIED',
      guidanceNote:
        bankContact || 'Verify your crop insurer or bank branch contact from your enrollment receipt or pmfby.gov.in.',
    },
    {
      id: 'official-channel-navigation',
      label: 'Official reporting channel selected & Docket ID saved after filing',
      completed: false,
      reviewStatus: 'VERIFIED',
      guidanceNote:
        'This local checklist never submits a claim; submit through the official Crop Insurance App, pmfby.gov.in, 14447, bank, insurer, or local agriculture official.',
    },
  ];

  const caveatByType: Record<NonNullable<PmfbyLossPrepInput['lossCategory']>, string> = {
    LOCALIZED_CALAMITY:
      'Individual farm localized calamities (e.g., hailstorm, landslide, inundation, cloudburst, lightning fire) typically follow the 72-hour intimation guideline, subject to current official PMFBY operational rules and state notifications.',
    POST_HARVEST_DRYING:
      'Post-harvest losses (crops kept in cut-and-spread/bundled state up to 14 days from harvest against notified perils like cyclone/unseasonal rain) typically require 72-hour intimation; check current official PMFBY guidelines for state conditions.',
    WIDESPREAD_AREA_YIELD:
      'Widespread area-level losses (e.g., regional drought/excess rain) are generally assessed on an area basis (such as Crop Cutting Experiments) rather than 72-hour individual loss intimation; verify current PMFBY guidelines.',
    UNSPECIFIED:
      'Reporting deadlines vary by loss category: individual localized calamities and covered post-harvest losses (cut-and-spread up to 14 days) follow 72-hour intimation norms, while widespread area calamities are assessed differently. Check current official PMFBY guidelines.',
  };

  return {
    status: 'success',
    lossCategory,
    deadlineCaveat: `${caveatByType[lossCategory]} Completing this checklist does NOT constitute official intimation or claim submission.`,
    submitsOfficialClaim: false,
    satisfiesOfficialReportingRequirement: false,
    tracksClaimStatus: false,
    officialChannels: [
      {
        label: 'National Crop Insurance Portal (NCIP)',
        detail: 'Official loss intimation & farmer portal',
        officialUrl: 'https://pmfby.gov.in/',
      },
      {
        label: 'Krishi Rakshak Helpline (PMFBY)',
        detail: 'Toll-free 14447 (retain Docket ID after filing)',
        telHref: 'tel:14447',
      },
      {
        label: 'Financing Bank / Insurer / Local Agriculture Office',
        detail: 'Submit written intimation & retain acknowledgement',
      },
    ],
    checklistItems: items,
    source: PMFBY_HELPLINE_REFERENCE.source,
  };
}

// ---------------------------------------------------------------------------
// Category 10: Government Scheme Reference Catalog (7 Curated Official Entries)
// ---------------------------------------------------------------------------

export interface GovernmentSchemeReference {
  id:
    | 'pm-kisan'
    | 'pmfby'
    | 'kcc-miss'
    | 'soil-health-card'
    | 'e-nam'
    | 'pm-kusum'
    | 'agriculture-infrastructure-fund';
  schemeName: string;
  shortName: string;
  conciseDescription: string;
  officialUrl: string;
  sourceTitle: string;
  verificationDate: string;
  reviewStatus: VerificationReviewStatus;
  generalEligibilitySummary: string;
  eligibilityReviewStatus: VerificationReviewStatus;
  requiredDocumentReference: {
    summary: string;
    reviewStatus: VerificationReviewStatus;
  };
  liveStatusLookupAvailable: false;
  warnings: readonly string[];
  limitations: readonly string[];
}

export const GOVERNMENT_SCHEMES_CATALOG: readonly GovernmentSchemeReference[] = [
  {
    id: 'pm-kisan',
    schemeName: 'Pradhan Mantri Kisan Samman Nidhi (PM-KISAN)',
    shortName: 'PM-KISAN',
    conciseDescription:
      'Central income support scheme for eligible landholding farmer families managed by the Ministry of Agriculture & Farmers Welfare.',
    officialUrl: 'https://pmkisan.gov.in/',
    sourceTitle: 'PM-KISAN Official Government Portal',
    verificationDate: STAGE_2_6_VERIFICATION_DATE,
    reviewStatus: 'VERIFIED',
    generalEligibilitySummary:
      'General farmer-family income support scope; detailed exclusion rules, state land-record seeding, and current installment norms must be verified on pmkisan.gov.in.',
    eligibilityReviewStatus: 'NEEDS_REVIEW',
    requiredDocumentReference: {
      summary:
        'State land-record and e-KYC document requirements must be checked directly on pmkisan.gov.in (NEEDS_REVIEW).',
      reviewStatus: 'NEEDS_REVIEW',
    },
    liveStatusLookupAvailable: false,
    warnings: [
      'No live DBT beneficiary status, installment ledger, or e-KYC lookup exists in AgroPulse-AI.',
    ],
    limitations: [
      'Informational reference only; official portal navigation required.',
    ],
  },
  {
    id: 'pmfby',
    schemeName: 'Pradhan Mantri Fasal Bima Yojana (PMFBY)',
    shortName: 'PMFBY',
    conciseDescription:
      'National crop insurance scheme providing subsidized risk coverage for notified crops across insured areas.',
    officialUrl: 'https://pmfby.gov.in/',
    sourceTitle: 'National Crop Insurance Portal (NCIP) / PIB',
    verificationDate: STAGE_2_6_VERIFICATION_DATE,
    reviewStatus: 'VERIFIED',
    generalEligibilitySummary:
      'Statutory farmer premium share capped at 2% (Kharif food/oilseeds), 1.5% (Rabi food/oilseeds), and 5% (annual commercial/horticultural crops); notified crops, cut-off dates, and state notifications must be verified on pmfby.gov.in.',
    eligibilityReviewStatus: 'VERIFIED',
    requiredDocumentReference: {
      summary:
        'State-specific tenant/sharecropper/loanee document lists vary by season notification — verify exact list on pmfby.gov.in (NEEDS_REVIEW).',
      reviewStatus: 'NEEDS_REVIEW',
    },
    liveStatusLookupAvailable: false,
    warnings: [
      'No live policy lookup, Scale of Finance feed, or claim submission API exists in AgroPulse-AI.',
    ],
    limitations: [
      'Indicative ceiling calculator here never guarantees enrollment or payable claim amount.',
    ],
  },
  {
    id: 'kcc-miss',
    schemeName: 'Kisan Credit Card (KCC) / Modified Interest Subvention Scheme',
    shortName: 'KCC / Kisan Rin',
    conciseDescription:
      'Institutional agricultural credit and short-term crop/allied working-capital portal reference.',
    officialUrl: 'https://fasalrin.gov.in/',
    sourceTitle: 'Kisan Rin Portal (fasalrin.gov.in / kisanrinportal.in)',
    verificationDate: STAGE_2_6_VERIFICATION_DATE,
    reviewStatus: 'VERIFIED',
    generalEligibilitySummary:
      'Covers agricultural & allied working capital credit frameworks; current interest subvention ceilings, prompt-repayment terms, and bank KYC norms must be confirmed via official bank / Kisan Rin guidelines.',
    eligibilityReviewStatus: 'NEEDS_REVIEW',
    requiredDocumentReference: {
      summary:
        'Participating bank KYC and land/cropping documents vary by lender — verify via bank branch or fasalrin.gov.in (NEEDS_REVIEW).',
      reviewStatus: 'NEEDS_REVIEW',
    },
    liveStatusLookupAvailable: false,
    warnings: [
      'No live bank credit eligibility, KCC balance, or interest-subvention tracking exists in AgroPulse-AI.',
    ],
    limitations: [
      'Informational reference only; consult participating banks or official Kisan Rin portal.',
    ],
  },
  {
    id: 'soil-health-card',
    schemeName: 'Soil Health Card (SHC) Scheme',
    shortName: 'Soil Health Card',
    conciseDescription:
      'National soil nutrient testing and Soil Health Card generation program under the Ministry of Agriculture & Farmers Welfare.',
    officialUrl: 'https://soilhealth.dac.gov.in/',
    sourceTitle: 'National Soil Health Card Portal (DAC&FW)',
    verificationDate: STAGE_2_6_VERIFICATION_DATE,
    reviewStatus: 'VERIFIED',
    generalEligibilitySummary:
      'Supports soil sample testing across India with standardized sampling guidelines (0–15 cm for field crops; 30–60 cm for deeper-rooted crops/orchards). State lab schedules and fee policies vary.',
    eligibilityReviewStatus: 'VERIFIED',
    requiredDocumentReference: {
      summary:
        'Soil sample labeling and plot registration requirements must be confirmed on soilhealth.dac.gov.in (NEEDS_REVIEW).',
      reviewStatus: 'NEEDS_REVIEW',
    },
    liveStatusLookupAvailable: false,
    warnings: [
      'No live soil testing laboratory directory or online sample booking exists in AgroPulse-AI.',
    ],
    limitations: [
      'AgroPulse /crop-soil interprets user-entered SHC numbers only.',
    ],
  },
  {
    id: 'e-nam',
    schemeName: 'National Agriculture Market (e-NAM)',
    shortName: 'e-NAM',
    conciseDescription:
      'Pan-India electronic trading portal networking regulated APMC mandis for transparent price discovery.',
    officialUrl: 'https://enam.gov.in/',
    sourceTitle: 'SFAC / Ministry of Agriculture & Farmers Welfare — e-NAM Portal',
    verificationDate: STAGE_2_6_VERIFICATION_DATE,
    reviewStatus: 'VERIFIED',
    generalEligibilitySummary:
      'Applies to integrated APMCs, registered farmers, FPOs, and licensed traders/commission agents; trader licensing and state integration rules vary.',
    eligibilityReviewStatus: 'NEEDS_REVIEW',
    requiredDocumentReference: {
      summary:
        'APMC registration and bank settlement onboarding documents must be checked directly on enam.gov.in (NEEDS_REVIEW).',
      reviewStatus: 'NEEDS_REVIEW',
    },
    liveStatusLookupAvailable: false,
    warnings: [
      'AgroPulse /marketplace provides internal pre-mandi preparation ONLY — NOT official e-NAM bidding or settlement.',
    ],
    limitations: [
      'Zero authenticated e-NAM financial operations or mandi slot booking.',
    ],
  },
  {
    id: 'pm-kusum',
    schemeName: 'Pradhan Mantri Kisan Urja Suraksha evam Utthaan Mahabhiyaan (PM-KUSUM)',
    shortName: 'PM-KUSUM',
    conciseDescription:
      'Central Ministry of New and Renewable Energy (MNRE) initiative for solar agricultural pumps and decentralized grid/off-grid solar power on farm land.',
    officialUrl: 'https://pmkusum.mnre.gov.in/',
    sourceTitle: 'Ministry of New and Renewable Energy — PM-KUSUM Portal',
    verificationDate: STAGE_2_6_VERIFICATION_DATE,
    reviewStatus: 'VERIFIED',
    generalEligibilitySummary:
      'Targets solarization of irrigation pumps and farm-linked renewable generation; state-wise tender windows, subsidy splits, and pump HP norms must be checked with state nodal agencies.',
    eligibilityReviewStatus: 'NEEDS_REVIEW',
    requiredDocumentReference: {
      summary:
        'State nodal agency (SNA) tender forms, pump capacity specs, and land documents require direct state portal verification (NEEDS_REVIEW).',
      reviewStatus: 'NEEDS_REVIEW',
    },
    liveStatusLookupAvailable: false,
    warnings: [
      'No live state quota, vendor empanelment check, or application portal integration exists.',
    ],
    limitations: [
      'Verify active state tender windows only through pmkusum.mnre.gov.in or your State Nodal Agency.',
    ],
  },
  {
    id: 'agriculture-infrastructure-fund',
    schemeName: 'Agriculture Infrastructure Fund (AIF)',
    shortName: 'Agri Infra Fund',
    conciseDescription:
      'Medium-to-long-term debt financing facility portal for viable post-harvest management infrastructure and community farming assets.',
    officialUrl: 'https://agriinfra.dac.gov.in/',
    sourceTitle: 'Department of Agriculture & Farmers Welfare — AIF Portal',
    verificationDate: STAGE_2_6_VERIFICATION_DATE,
    reviewStatus: 'VERIFIED',
    generalEligibilitySummary:
      'Covers eligible post-harvest and community farm infrastructure projects (such as warehouses, cold chains, primary processing); exact interest subvention caps, loan limits, and DPR rules must be checked on agriinfra.dac.gov.in.',
    eligibilityReviewStatus: 'NEEDS_REVIEW',
    requiredDocumentReference: {
      summary:
        'Detailed Project Report (DPR) and bank lending appraisal requirements must be verified on agriinfra.dac.gov.in (NEEDS_REVIEW).',
      reviewStatus: 'NEEDS_REVIEW',
    },
    liveStatusLookupAvailable: false,
    warnings: [
      'No live loan sanction, CGTMSE guarantee calculation, or DPR approval workflow exists in AgroPulse-AI.',
    ],
    limitations: [
      'Informational reference and official portal link only.',
    ],
  },
] as const;

export function getSchemeById(id: string): GovernmentSchemeReference | undefined {
  return GOVERNMENT_SCHEMES_CATALOG.find((s) => s.id === id);
}

// ---------------------------------------------------------------------------
// Section 8: Educational Checklists & Safe Knowledge References (7 Families)
// ---------------------------------------------------------------------------

export type ChecklistFamilyId =
  | 'input-buyer-verification'
  | 'soil-sampling-prep'
  | 'cold-storage-warehouse-enquiry'
  | 'kvk-extension-enquiry'
  | 'livestock-emergency-safety'
  | 'pmfby-claim-document-readiness'
  | 'post-harvest-pre-mandi-prep';

export interface SafeChecklistItem {
  id: string;
  instruction: string;
  verificationStatus: VerificationReviewStatus;
  source: SourceProvenance | null;
}

export interface EducationalChecklistFamily {
  id: ChecklistFamilyId;
  title: string;
  purpose: string;
  overallReviewStatus: VerificationReviewStatus;
  containsPesticideDosageOrPrescription: false;
  containsVeterinaryDiagnosisOrMedication: false;
  guaranteesFacilityLicenseOrAvailability: false;
  items: readonly SafeChecklistItem[];
  limitations: readonly string[];
}

const DAC_SHC_SOURCE: SourceProvenance = {
  sourceTitle: 'Department of Agriculture & Farmers Welfare — Soil Health Card Sampling Guidelines',
  officialUrl: 'https://soilhealth.dac.gov.in/',
  verificationDate: STAGE_2_6_VERIFICATION_DATE,
  reviewStatus: 'VERIFIED',
};

export const EDUCATIONAL_CHECKLIST_FAMILIES: readonly EducationalChecklistFamily[] = [
  {
    id: 'input-buyer-verification',
    title: 'Input-Product Buyer Verification Checklist',
    purpose: 'Preparation reminders when inspecting seed, fertilizer, or agri-input purchases locally.',
    overallReviewStatus: 'NEEDS_REVIEW',
    containsPesticideDosageOrPrescription: false,
    containsVeterinaryDiagnosisOrMedication: false,
    guaranteesFacilityLicenseOrAvailability: false,
    items: [
      {
        id: 'buyer-batch-expiry',
        instruction:
          'Check sealed bag/container label, batch or lot number, manufacturing/expiry date, and printed MRP before payment.',
        verificationStatus: 'NEEDS_REVIEW',
        source: null,
      },
      {
        id: 'buyer-bill-receipt',
        instruction:
          'Request a printed cash/GST/e-POS bill showing dealer name, product name, batch number, and quantity.',
        verificationStatus: 'NEEDS_REVIEW',
        source: null,
      },
      {
        id: 'buyer-state-portal',
        instruction:
          'Verify state agricultural dealer licensing or input authenticity via your State Agriculture Department or KCC (1800-180-1551).',
        verificationStatus: 'VERIFIED',
        source: KCC_HELPLINE_REFERENCE.source,
      },
    ],
    limitations: [
      'No dealer registry or batch verification API is integrated; never implies a dealer is licensed or stock is authentic.',
      'Does NOT recommend agrochemical brands, chemicals, or dosages.',
    ],
  },
  {
    id: 'soil-sampling-prep',
    title: 'Soil Sampling Preparation SOP',
    purpose: 'ICAR/DAC&FW field sampling steps before submitting soil to a recognized lab or entering results in /crop-soil.',
    overallReviewStatus: 'VERIFIED',
    containsPesticideDosageOrPrescription: false,
    containsVeterinaryDiagnosisOrMedication: false,
    guaranteesFacilityLicenseOrAvailability: false,
    items: [
      {
        id: 'soil-timing',
        instruction:
          'Collect samples during fallow periods between harvest and sowing, before applying fertilizers.',
        verificationStatus: 'VERIFIED',
        source: DAC_SHC_SOURCE,
      },
      {
        id: 'soil-depth',
        instruction:
          'Use 0–15 cm depth for most annual/field crops (e.g., rice, wheat, cotton, vegetables) and 30–60 cm (or 0–30 / 30–60 cm increments) for deeper-rooted crops or orchards.',
        verificationStatus: 'VERIFIED',
        source: DAC_SHC_SOURCE,
      },
      {
        id: 'soil-vpit-zigzag',
        instruction:
          'Clear surface litter without scraping topsoil, dig a V-shaped pit to target depth, cut a uniform 1–2 cm slice from top to bottom across 10–20 random zig-zag spots.',
        verificationStatus: 'VERIFIED',
        source: DAC_SHC_SOURCE,
      },
      {
        id: 'soil-quartering',
        instruction:
          'Avoid bunds, manure heaps, tree shade, water channels, and fertilizer storage spots; mix cleanly and reduce via quartering to ~500 g composite sample.',
        verificationStatus: 'VERIFIED',
        source: DAC_SHC_SOURCE,
      },
      {
        id: 'soil-lab-drop',
        instruction:
          'Confirm current state soil lab drop-off procedures or sample fees directly via soilhealth.dac.gov.in or your KVK.',
        verificationStatus: 'NEEDS_REVIEW',
        source: null,
      },
    ],
    limitations: [
      'AgroPulse-AI does not provide lab booking or verify local lab NABL accreditation.',
    ],
  },
  {
    id: 'cold-storage-warehouse-enquiry',
    title: 'Cold-Storage & Warehouse Enquiry Preparation',
    purpose: 'Questions to confirm when evaluating off-farm storage or e-NWR warehousing directly.',
    overallReviewStatus: 'NEEDS_REVIEW',
    containsPesticideDosageOrPrescription: false,
    containsVeterinaryDiagnosisOrMedication: false,
    guaranteesFacilityLicenseOrAvailability: false,
    items: [
      {
        id: 'wh-wdra-check',
        instruction:
          'Confirm active registration directly in the official WDRA registered warehouse search (wdra.gov.in) if e-NWR pledge finance is needed.',
        verificationStatus: 'VERIFIED',
        source: {
          sourceTitle: 'Warehousing Development and Regulatory Authority (WDRA)',
          officialUrl: 'https://wdra.gov.in/',
          verificationDate: STAGE_2_6_VERIFICATION_DATE,
          reviewStatus: 'VERIFIED',
        },
      },
      {
        id: 'wh-tariff-questions',
        instruction:
          'Ask the facility directly for per-quintal monthly tariff, insurance responsibility, moisture/grading tolerance, and handling charges.',
        verificationStatus: 'NEEDS_REVIEW',
        source: null,
      },
    ],
    limitations: [
      'Never guarantees cold-storage vacancy, temperature maintenance, or WDRA registration status.',
    ],
  },
  {
    id: 'kvk-extension-enquiry',
    title: 'KVK / Agricultural Extension Enquiry Preparation',
    purpose: 'Preparation notes before visiting or contacting an ICAR Krishi Vigyan Kendra.',
    overallReviewStatus: 'NEEDS_REVIEW',
    containsPesticideDosageOrPrescription: false,
    containsVeterinaryDiagnosisOrMedication: false,
    guaranteesFacilityLicenseOrAvailability: false,
    items: [
      {
        id: 'kvk-portal-check',
        instruction:
          'Look up your district Krishi Vigyan Kendra address and phone contact through the official portal kvk.icar.gov.in.',
        verificationStatus: 'VERIFIED',
        source: {
          sourceTitle: 'ICAR Krishi Vigyan Kendra Portal',
          officialUrl: 'https://kvk.icar.gov.in/',
          verificationDate: STAGE_2_6_VERIFICATION_DATE,
          reviewStatus: 'VERIFIED',
        },
      },
      {
        id: 'kvk-prep-notes',
        instruction:
          'Carry crop sowing date, variety name, soil test values (if available), and clear field symptom descriptions when seeking training or advisory.',
        verificationStatus: 'NEEDS_REVIEW',
        source: null,
      },
    ],
    limitations: [
      'Local KVK staffing, training calendars, and helpline hours require confirmation on kvk.icar.gov.in.',
    ],
  },
  {
    id: 'livestock-emergency-safety',
    title: 'Livestock Emergency Safety Preparation',
    purpose: 'Non-clinical emergency readiness & 1962 MVU contact preparation during heat, flood, or sudden illness.',
    overallReviewStatus: 'NEEDS_REVIEW',
    containsPesticideDosageOrPrescription: false,
    containsVeterinaryDiagnosisOrMedication: false,
    guaranteesFacilityLicenseOrAvailability: false,
    items: [
      {
        id: 'vet-helpline-1962',
        instruction:
          'For urgent livestock care, dial the official toll-free 1962 Animal Husbandry Mobile Veterinary Unit helpline or contact your nearest government veterinary hospital.',
        verificationStatus: 'VERIFIED',
        source: MVU_VET_HELPLINE_REFERENCE.source,
      },
      {
        id: 'vet-safety-isolation',
        instruction:
          'Move distressed animals to clean shade/dry shelter with clean drinking water and avoid unprescribed home chemical or drug administration before a veterinarian inspects them.',
        verificationStatus: 'NEEDS_REVIEW',
        source: null,
      },
    ],
    limitations: [
      'Strictly non-clinical: NEVER diagnoses animal disease or prescribes veterinary medication or dosage.',
    ],
  },
  {
    id: 'pmfby-claim-document-readiness',
    title: 'PMFBY Claim-Document Readiness Checklist',
    purpose: 'Document organization steps before submitting official crop-loss intimation on PMFBY portals or bank/insurer offices.',
    overallReviewStatus: 'NEEDS_REVIEW',
    containsPesticideDosageOrPrescription: false,
    containsVeterinaryDiagnosisOrMedication: false,
    guaranteesFacilityLicenseOrAvailability: false,
    items: [
      {
        id: 'pmfby-doc-portal',
        instruction:
          'Review current state/season claim documentation and reporting mode directly via pmfby.gov.in or Krishi Rakshak Helpline 14447.',
        verificationStatus: 'VERIFIED',
        source: PMFBY_HELPLINE_REFERENCE.source,
      },
      {
        id: 'pmfby-doc-pack',
        instruction:
          'Organize enrollment/policy receipt, land/tenancy proof, bank details, and timestamped/geotagged field loss photos prior to contacting the insurer or bank.',
        verificationStatus: 'NEEDS_REVIEW',
        source: null,
      },
    ],
    limitations: [
      'Exact mandatory document sets vary by state notification and loanee/non-loanee status (NEEDS_REVIEW).',
    ],
  },
  {
    id: 'post-harvest-pre-mandi-prep',
    title: 'Post-Harvest & Pre-Mandi Preparation Checklist',
    purpose: 'Workflow readiness linking moisture/weather checks, grading, dispatch notes, and cost estimation before mandi arrival.',
    overallReviewStatus: 'NEEDS_REVIEW',
    containsPesticideDosageOrPrescription: false,
    containsVeterinaryDiagnosisOrMedication: false,
    guaranteesFacilityLicenseOrAvailability: false,
    items: [
      {
        id: 'ph-weather-check',
        instruction:
          'Check live 7-day weather forecasts on /weather before scheduling open-yard threshing, drying, or uncovered transit.',
        verificationStatus: 'NEEDS_REVIEW',
        source: null,
      },
      {
        id: 'ph-marketplace-log',
        instruction:
          'Record produce lot weight, dispatch details, and personal warehouse cost notes cleanly in /marketplace before mandi comparison.',
        verificationStatus: 'NEEDS_REVIEW',
        source: null,
      },
    ],
    limitations: [
      'Internal AgroPulse workflow preparation only — never acts as official e-NAM quality assaying or auction registration.',
    ],
  },
] as const;

export function getChecklistFamilyById(
  id: string
): EducationalChecklistFamily | undefined {
  return EDUCATIONAL_CHECKLIST_FAMILIES.find((f) => f.id === id);
}

// ---------------------------------------------------------------------------
// Section 9: EN / HI / TE Curated UI Glossary Helper
// ---------------------------------------------------------------------------

export type SupportedServiceLocale = 'en' | 'hi' | 'te';

export interface GlossaryEntry {
  key: string;
  scope: 'UI_LABEL' | 'CATEGORY_TITLE' | 'ACTION_TITLE' | 'GLOSSARY_TERM';
  en: string;
  hi: string;
  te: string;
}

export const SERVICE_LOCALIZATION_SCOPE_DISCLOSURE =
  'Localized EN/HI/TE text is strictly limited to curated UI labels, category headings, action titles, and short glossary definitions. It does NOT translate dynamic external market/weather feeds or full government scheme documents.';

export const CURATED_SERVICE_GLOSSARY: readonly GlossaryEntry[] = [
  {
    key: 'page.title',
    scope: 'UI_LABEL',
    en: 'Rural Services & Kisan Suvidha',
    hi: 'ग्रामीण सेवाएं और किसान सुविधा',
    te: 'గ్రామీణ సేవలు మరియు కిసాన్ సువిధ',
  },
  {
    key: 'page.subtitle',
    scope: 'UI_LABEL',
    en: 'Helpline prep, PMFBY ceiling estimator, scheme links & honest directory boundaries',
    hi: 'हेल्पलाइन तैयारी, पीएमएफबीवाई सीमा अनुमान, योजना लिंक और स्पष्ट निर्देशिका स्थिति',
    te: 'హెల్ప్‌లైన్ సిద్ధత, పిఎంఎఫ్‌బివై గరిష్ట అంచనా, పథకాల లింకులు & స్పష్టమైన డైరెక్టరీ స్థితి',
  },
  {
    key: 'category.kcc',
    scope: 'CATEGORY_TITLE',
    en: 'KCC Helpline & Call Prep',
    hi: 'किसान कॉल सेंटर (KCC) हेल्पलाइन',
    te: 'కిసాన్ కాల్ సెంటర్ (KCC) హెల్ప్‌లైన్',
  },
  {
    key: 'category.pmfby',
    scope: 'CATEGORY_TITLE',
    en: 'PMFBY Premium Ceiling & Loss Prep',
    hi: 'पीएमएफबीवाई प्रीमियम सीमा और नुकसान तैयारी',
    te: 'పిఎంఎఫ్‌బివై ప్రీమియం పరిమితి & నష్ట సిద్ధత',
  },
  {
    key: 'category.schemes',
    scope: 'CATEGORY_TITLE',
    en: 'Government Schemes Guide',
    hi: 'सरकारी कृषि योजनाएं मार्गदर्शिका',
    te: 'ప్రభుత్వ వ్యవసాయ పథకాల మార్గదర్శిని',
  },
  {
    key: 'category.directoriesUnavailable',
    scope: 'CATEGORY_TITLE',
    en: 'Unavailable Live Facility Directories',
    hi: 'लाइव सुविधा निर्देशिका उपलब्ध नहीं है',
    te: 'లైవ్ సౌకర్యాల డైరెక్టరీ అందుబాటులో లేదు',
  },
  {
    key: 'action.callKcc',
    scope: 'ACTION_TITLE',
    en: 'Dial KCC 1800-180-1551',
    hi: 'किसान कॉल सेंटर 1800-180-1551 पर कॉल करें',
    te: 'కిసాన్ కాల్ సెంటర్ 1800-180-1551కు కాల్ చేయండి',
  },
  {
    key: 'action.calculateCeiling',
    scope: 'ACTION_TITLE',
    en: 'Estimate Max Farmer Share',
    hi: 'अधिकतम किसान प्रीमियम सीमा गणना करें',
    te: 'గరిష్ట రైతు ప్రీమియం వాటా లెక్కించండి',
  },
  {
    key: 'action.openOfficialPortal',
    scope: 'ACTION_TITLE',
    en: 'Open Official Govt Portal',
    hi: 'आधिकारिक सरकारी पोर्टल खोलें',
    te: 'అధికారిక ప్రభుత్వ పోర్టల్ తెరవండి',
  },
  {
    key: 'glossary.sumInsured',
    scope: 'GLOSSARY_TERM',
    en: 'Sum Insured: Notified per-hectare Scale of Finance / insured crop coverage limit set by state authorities.',
    hi: 'बीमित राशि: राज्य प्राधिकरण द्वारा निर्धारित अधिसूचित प्रति हेक्टेयर फसल बीमा सीमा।',
    te: 'బీమా మొత్తం: రాష్ట్ర అధికారులు నోటిఫై చేసిన హెక్టారుకు గరిష్ట పంట బీమా పరిమితి.',
  },
  {
    key: 'glossary.enwr',
    scope: 'GLOSSARY_TERM',
    en: 'e-NWR: Electronic Negotiable Warehouse Receipt issued only by WDRA-registered warehouses.',
    hi: 'ई-एनडब्ल्यूआर: केवल WDRA-पंजीकृत गोदामों द्वारा जारी इलेक्ट्रॉनिक परक्राम्य भंडारण रसीद।',
    te: 'ఇ-ఎన్‌డబ్ల్యూఆర్: WDRA నమోదైన గిడ్డంగులు మాత్రమే జారీ చేసే ఎలక్ట్రానిక్ నిల్వ రసీదు.',
  },
  {
    key: 'status.unavailableLiveDirectory',
    scope: 'UI_LABEL',
    en: 'Live Directory Unavailable (No Verified Records)',
    hi: 'लाइव निर्देशिका उपलब्ध नहीं (कोई सत्यापित रिकॉर्ड नहीं)',
    te: 'లైవ్ డైరెక్టరీ అందుబాటులో లేదు (ధృవీకరించబడిన రికార్డులు లేవు)',
  },
] as const;

export function translateServiceLabel(
  key: string,
  locale: SupportedServiceLocale = 'en'
): {
  text: string;
  resolvedLocale: SupportedServiceLocale;
  usedFallback: boolean;
  scopeDisclosure: string;
} {
  const cleanKey = normalizeText(key, 120);
  const entry = CURATED_SERVICE_GLOSSARY.find((item) => item.key === cleanKey);
  if (!entry) {
    return {
      text: cleanKey || 'Service Information',
      resolvedLocale: 'en',
      usedFallback: true,
      scopeDisclosure: SERVICE_LOCALIZATION_SCOPE_DISCLOSURE,
    };
  }
  const localized = normalizeText(entry[locale], 300);
  if (localized) {
    return {
      text: localized,
      resolvedLocale: locale,
      usedFallback: false,
      scopeDisclosure: SERVICE_LOCALIZATION_SCOPE_DISCLOSURE,
    };
  }
  return {
    text: entry.en,
    resolvedLocale: 'en',
    usedFallback: true,
    scopeDisclosure: SERVICE_LOCALIZATION_SCOPE_DISCLOSURE,
  };
}

// ---------------------------------------------------------------------------
// Section 10: Consent & Privacy Helpers (Explicit Opt-In Only)
// ---------------------------------------------------------------------------

export interface CallContextConsentState {
  hasExplicitUserConsent: boolean;
  includeCrop: boolean;
  includeLocation: boolean;
  includeGrowthStage: boolean;
  includeWeatherSummary: boolean;
  excludePersonalIdentifiers: boolean;
}

export interface WorkspaceCandidateContext {
  crop?: string;
  location?: string;
  growthStage?: string;
  weatherSummary?: string;
  personalIdentifiersOrPolicyIds?: string;
}

export interface ConsentedCallBriefResult {
  status: HelperOperationStatus;
  consentGranted: boolean;
  includedUserFields: readonly string[];
  excludedFields: readonly string[];
  strippedPersonalIdentifiers: boolean;
  transmitted: false;
  accessedSavedWorkspaceDirectly: false;
  dataClassificationBySegment: {
    callBriefContent: 'USER_ENTERED_DATA';
    helplineReference: 'VERIFIED_OFFICIAL_REFERENCE';
  };
  callPrepResult: KccCallPrepResult | null;
  warnings: readonly string[];
}

export function createDefaultCallContextConsent(): CallContextConsentState {
  return {
    hasExplicitUserConsent: false,
    includeCrop: false,
    includeLocation: false,
    includeGrowthStage: false,
    includeWeatherSummary: false,
    excludePersonalIdentifiers: true,
  };
}

export function composeConsentedCallBrief(
  consent: Partial<CallContextConsentState> | null | undefined,
  candidateContext: Partial<WorkspaceCandidateContext> | null | undefined,
  questionOrIssue?: string
): ConsentedCallBriefResult {
  const effectiveConsent: CallContextConsentState = {
    hasExplicitUserConsent: consent?.hasExplicitUserConsent === true,
    includeCrop: consent?.includeCrop === true,
    includeLocation: consent?.includeLocation === true,
    includeGrowthStage: consent?.includeGrowthStage === true,
    includeWeatherSummary: consent?.includeWeatherSummary === true,
    excludePersonalIdentifiers: consent?.excludePersonalIdentifiers !== false,
  };

  const excluded: string[] = [];
  const included: string[] = [];

  // Sensitive personal identifiers or insurance IDs are NEVER added to general KCC call briefs.
  const hasSensitiveInput = Boolean(normalizeText(candidateContext?.personalIdentifiersOrPolicyIds, 100));
  if (hasSensitiveInput) {
    excluded.push('personalIdentifiersOrPolicyIds');
  }

  if (!effectiveConsent.hasExplicitUserConsent) {
    if (normalizeText(candidateContext?.crop, 80)) excluded.push('crop');
    if (normalizeText(candidateContext?.location, 100)) excluded.push('location');
    if (normalizeText(candidateContext?.growthStage, 80)) excluded.push('growthStage');
    if (normalizeText(candidateContext?.weatherSummary, 160)) excluded.push('weatherSummary');

    const questionOnly = normalizeText(questionOrIssue, 400);
    const callPrepResult = questionOnly
      ? formatKccCallBrief({ questionOrIssue: questionOnly })
      : null;

    return {
      status: questionOnly ? 'success' : 'insufficient_information',
      consentGranted: false,
      includedUserFields: [],
      excludedFields: excluded,
      strippedPersonalIdentifiers: hasSensitiveInput,
      transmitted: false,
      accessedSavedWorkspaceDirectly: false,
      dataClassificationBySegment: {
        callBriefContent: 'USER_ENTERED_DATA',
        helplineReference: 'VERIFIED_OFFICIAL_REFERENCE',
      },
      callPrepResult,
      warnings: [
        'Explicit user consent is required before pulling optional crop, location, stage, or weather context into the call brief.',
        ...(hasSensitiveInput
          ? ['Personal identifiers and insurance IDs were automatically excluded from the general call summary.']
          : []),
      ],
    };
  }

  const crop = effectiveConsent.includeCrop ? normalizeText(candidateContext?.crop, 80) : '';
  const stateOrDistrict = effectiveConsent.includeLocation
    ? normalizeText(candidateContext?.location, 100)
    : '';
  const growthStage = effectiveConsent.includeGrowthStage
    ? normalizeText(candidateContext?.growthStage, 80)
    : '';
  const weatherContext = effectiveConsent.includeWeatherSummary
    ? normalizeText(candidateContext?.weatherSummary, 160)
    : '';

  if (crop) included.push('crop');
  else if (normalizeText(candidateContext?.crop, 80)) excluded.push('crop');

  if (stateOrDistrict) included.push('location');
  else if (normalizeText(candidateContext?.location, 100)) excluded.push('location');

  if (growthStage) included.push('growthStage');
  else if (normalizeText(candidateContext?.growthStage, 80)) excluded.push('growthStage');

  if (weatherContext) included.push('weatherSummary');
  else if (normalizeText(candidateContext?.weatherSummary, 160)) excluded.push('weatherSummary');

  const prep = formatKccCallBrief({
    crop,
    stateOrDistrict,
    growthStage,
    weatherContext,
    questionOrIssue: normalizeText(questionOrIssue, 400),
  });

  return {
    status: prep.hasUserContext ? 'success' : 'insufficient_information',
    consentGranted: true,
    includedUserFields: included,
    excludedFields: excluded,
    strippedPersonalIdentifiers: hasSensitiveInput,
    transmitted: false,
    accessedSavedWorkspaceDirectly: false,
    dataClassificationBySegment: {
      callBriefContent: 'USER_ENTERED_DATA',
      helplineReference: 'VERIFIED_OFFICIAL_REFERENCE',
    },
    callPrepResult: prep,
    warnings: [
      'Only explicitly consented user fields were included. Zero external transmission occurred.',
      ...(hasSensitiveInput
        ? ['Personal identifiers and insurance IDs are excluded from general call summaries by default.']
        : []),
    ],
  };
}
