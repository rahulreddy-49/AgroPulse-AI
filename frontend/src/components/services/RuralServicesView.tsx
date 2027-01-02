import React, { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowUpRight,
  BookOpen,
  Calculator,
  Check,
  CheckCircle2,
  ClipboardCheck,
  ClipboardCopy,
  FileWarning,
  Globe,
  HelpCircle,
  Languages,
  Lock,
  Phone,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  Sprout,
  Warehouse,
} from 'lucide-react';
import { formatInrCurrency } from '../../utils/formatters';
import {
  buildPmfbyLossIntimationChecklist,
  classifyUserFacilityNote,
  composeConsentedCallBrief,
  createDefaultCallContextConsent,
  CURATED_SERVICE_GLOSSARY,
  EDUCATIONAL_CHECKLIST_FAMILIES,
  estimatePmfbyFarmerPremiumCeiling,
  getUnavailableDirectoryCategories,
  GOVERNMENT_SCHEMES_CATALOG,
  KCC_HELPLINE_REFERENCE,
  KISAN_SUVIDHA_CATEGORIES,
  MVU_VET_HELPLINE_REFERENCE,
  PMFBY_STATUTORY_CEILINGS,
  SERVICE_LOCALIZATION_SCOPE_DISCLOSURE,
  summarizeKisanSuvidhaCategories,
  translateServiceLabel,
  type CallContextConsentState,
  type ChecklistFamilyId,
  type KisanSuvidhaCategoryDefinition,
  type PmfbyLossPrepInput,
  type SupportedServiceLocale,
  type UserFacilityNoteInput,
  type VerificationReviewStatus,
  type WorkspaceCandidateContext,
} from '../../utils/ruralServicesHelpers';
import {
  CROSS_MODULE_HANDOFF_CONTRACTS,
  FARMER_NAVIGATION_JOURNEYS,
  type InternalDestinationId,
} from './servicesNavigationMeta';
import {
  AgriVisualAsset,
  Badge,
  Button,
  Card,
  DataStateBanner,
  DetailSheet,
  EmptyState,
  FilterBar,
  FormField,
  KpiCard,
  PageHeader,
  SelectControl,
  TabBar,
  type BadgeTone,
} from '../ui';

type ServicesSectionTab = 'all' | 'pmfby' | 'schemes' | 'directories' | 'guides';
type SchemeGroupFilter = 'all' | 'income_credit' | 'insurance_soil' | 'market_infra';

const REVIEW_BADGE_MAP: Record<VerificationReviewStatus, { tone: BadgeTone; label: string }> = {
  VERIFIED: { tone: 'verified', label: 'Verified Ref' },
  NEEDS_REVIEW: { tone: 'warning', label: 'Needs Review' },
  UNAVAILABLE: { tone: 'blocked', label: 'Unavailable' },
};

const SCHEME_FILTER_GROUPS: Record<string, SchemeGroupFilter> = {
  'pm-kisan': 'income_credit',
  'kcc-miss': 'income_credit',
  pmfby: 'insurance_soil',
  'soil-health-card': 'insurance_soil',
  'e-nam': 'market_infra',
  'pm-kusum': 'market_infra',
  'agriculture-infrastructure-fund': 'market_infra',
};

const LOCALE_OPTIONS: readonly { id: SupportedServiceLocale; label: string; nativeLabel: string }[] = [
  { id: 'en', label: 'English', nativeLabel: 'English' },
  { id: 'hi', label: 'Hindi', nativeLabel: 'हिन्दी' },
  { id: 'te', label: 'Telugu', nativeLabel: 'తెలుగు' },
];

const FACILITY_TYPE_OPTIONS: { value: UserFacilityNoteInput['facilityType']; label: string }[] = [
  { value: 'COLD_STORAGE', label: 'Cold Storage / Godown (User Note)' },
  { value: 'INPUT_DEALER', label: 'Agro-Input Dealer (User Note)' },
  { value: 'SOIL_LAB', label: 'Soil Testing Lab (User Note)' },
  { value: 'KVK', label: 'KVK / Extension Office (User Note)' },
  { value: 'VETERINARY', label: 'Veterinary Clinic (User Note)' },
  { value: 'OTHER', label: 'Other Rural Facility (User Note)' },
];

const PMFBY_CATEGORY_OPTIONS: { value: string; label: string }[] = [
  { value: '', label: 'Select crop / season category...' },
  {
    value: 'KHARIF_FOOD_OILSEED',
    label: `Kharif Food & Oilseed Crops (Max ${PMFBY_STATUTORY_CEILINGS.KHARIF_FOOD_OILSEED.maxFarmerSharePercent}%)`,
  },
  {
    value: 'RABI_FOOD_OILSEED',
    label: `Rabi Food & Oilseed Crops (Max ${PMFBY_STATUTORY_CEILINGS.RABI_FOOD_OILSEED.maxFarmerSharePercent}%)`,
  },
  {
    value: 'ANNUAL_COMMERCIAL_HORTICULTURAL',
    label: `Annual Commercial & Horticultural Crops (Max ${PMFBY_STATUTORY_CEILINGS.ANNUAL_COMMERCIAL_HORTICULTURAL.maxFarmerSharePercent}%)`,
  },
  {
    value: 'AMBIGUOUS_UNSUPPORTED',
    label: 'Mixed / Unnotified Crop (Verify Ambiguity Gate)',
  },
];

const LOSS_CATEGORY_OPTIONS: {
  value: NonNullable<PmfbyLossPrepInput['lossCategory']>;
  label: string;
}[] = [
  {
    value: 'LOCALIZED_CALAMITY',
    label: 'Localized Calamity (Hailstorm, Landslide, Inundation, Cloudburst)',
  },
  {
    value: 'POST_HARVEST_DRYING',
    label: 'Post-Harvest Loss (Cut & spread/bundled up to 14 days drying)',
  },
  {
    value: 'WIDESPREAD_AREA_YIELD',
    label: 'Widespread Area Calamity (Area / CCE Yield Assessment)',
  },
  {
    value: 'UNSPECIFIED',
    label: 'Other / Unspecified Loss Event',
  },
];

function categoryAvailabilityBadge(cat: KisanSuvidhaCategoryDefinition): {
  tone: BadgeTone;
  label: string;
} {
  switch (cat.availabilityStatus) {
    case 'AVAILABLE_STATIC_REFERENCE':
      return { tone: 'verified', label: 'Verified Reference' };
    case 'AVAILABLE_LOCAL_UTILITY':
      return { tone: 'live', label: 'Local Utility' };
    case 'AVAILABLE_WORKFLOW_LINK':
      return { tone: 'info', label: 'Prep Workflow' };
    case 'EXTERNAL_PORTAL_ONLY':
      return { tone: 'info', label: 'Official Portal Only' };
    case 'UNAVAILABLE_LIVE_DIRECTORY':
      return { tone: 'warning', label: 'Live Directory Unavailable' };
    case 'UNAVAILABLE_GOVERNMENT_OPERATION':
      return { tone: 'blocked', label: 'Unavailable Operation' };
    default:
      return { tone: 'neutral', label: 'Needs Review' };
  }
}

export const RuralServicesView: React.FC = () => {
  const [locale, setLocale] = useState<SupportedServiceLocale>('en');
  const [activeTab, setActiveTab] = useState<ServicesSectionTab>('all');

  // KCC Consent-Gated Call-Prep Drawer State (all consent flags strictly false by default)
  const [kccDrawerOpen, setKccDrawerOpen] = useState(false);
  const [consentState, setConsentState] = useState<CallContextConsentState>(() =>
    createDefaultCallContextConsent()
  );
  const [candidateContext, setCandidateContext] = useState<WorkspaceCandidateContext>({
    crop: '',
    location: '',
    growthStage: '',
    weatherSummary: '',
    personalIdentifiersOrPolicyIds: '',
  });
  const [kccQuestion, setKccQuestion] = useState('');
  const [copiedCallBrief, setCopiedCallBrief] = useState(false);

  // PMFBY Statutory Farmer-Share Ceiling Estimator State
  const [pmfbyCategory, setPmfbyCategory] = useState<string>('KHARIF_FOOD_OILSEED');
  const [sumInsuredText, setSumInsuredText] = useState<string>('100000');

  // PMFBY Loss-Intimation Preparation State
  const [lossCategory, setLossCategory] =
    useState<NonNullable<PmfbyLossPrepInput['lossCategory']>>('LOCALIZED_CALAMITY');
  const [lossDate, setLossDate] = useState<string>('');
  const [lossTime, setLossTime] = useState<string>('');
  const [lossCrop, setLossCrop] = useState<string>('');
  const [lossArea, setLossArea] = useState<string>('');
  const [lossLocation, setLossLocation] = useState<string>('');
  const [hasPhotos, setHasPhotos] = useState<boolean>(false);
  const [lossPolicyRef, setLossPolicyRef] = useState<string>('');
  const [lossBankContact, setLossBankContact] = useState<string>('');

  // Schemes Search & Filter State
  const [schemeQuery, setSchemeQuery] = useState<string>('');
  const [schemeGroup, setSchemeGroup] = useState<SchemeGroupFilter>('all');

  // Educational Safety Checklists Selector
  const [selectedChecklistId, setSelectedChecklistId] =
    useState<ChecklistFamilyId>('soil-sampling-prep');

  // Category 13 User-Entered Facility Note Scratchpad (local ephemeral UI demo only; strictly UNVERIFIED)
  const [facilityNoteName, setFacilityNoteName] = useState('');
  const [facilityNoteType, setFacilityNoteType] =
    useState<UserFacilityNoteInput['facilityType']>('COLD_STORAGE');
  const [facilityNoteLocation, setFacilityNoteLocation] = useState('');
  const [facilityNoteContact, setFacilityNoteContact] = useState('');
  const [facilityNoteRemarks, setFacilityNoteRemarks] = useState('');

  // Localized UI Labels resolved purely via Stage 2.6 helper
  const pageTitleTxt = useMemo(() => translateServiceLabel('page.title', locale), [locale]);
  const pageSubtitleTxt = useMemo(() => translateServiceLabel('page.subtitle', locale), [locale]);
  const kccTitleTxt = useMemo(() => translateServiceLabel('category.kcc', locale), [locale]);
  const pmfbyTitleTxt = useMemo(() => translateServiceLabel('category.pmfby', locale), [locale]);
  const schemesTitleTxt = useMemo(() => translateServiceLabel('category.schemes', locale), [locale]);
  const unavailableDirTxt = useMemo(
    () => translateServiceLabel('category.directoriesUnavailable', locale),
    [locale]
  );
  const callActionTxt = useMemo(() => translateServiceLabel('action.callKcc', locale), [locale]);
  const calcActionTxt = useMemo(
    () => translateServiceLabel('action.calculateCeiling', locale),
    [locale]
  );
  const portalActionTxt = useMemo(
    () => translateServiceLabel('action.openOfficialPortal', locale),
    [locale]
  );

  // Pure domain computations (Single source of truth in ruralServicesHelpers.ts)
  const matrixSummary = useMemo(() => summarizeKisanSuvidhaCategories(), []);
  const unavailableDirectories = useMemo(() => getUnavailableDirectoryCategories(), []);

  const pmfbyResult = useMemo(
    () =>
      estimatePmfbyFarmerPremiumCeiling({
        cropCategory: pmfbyCategory,
        sumInsuredInr: sumInsuredText.trim() === '' ? undefined : sumInsuredText,
      }),
    [pmfbyCategory, sumInsuredText]
  );

  const lossPrepResult = useMemo(
    () =>
      buildPmfbyLossIntimationChecklist({
        lossCategory,
        lossDate: lossDate || undefined,
        lossTime: lossTime || undefined,
        crop: lossCrop || undefined,
        affectedAreaText: lossArea || undefined,
        locationText: lossLocation || undefined,
        hasGeotaggedPhotos: hasPhotos,
        existingApplicationReference: lossPolicyRef || undefined,
        insurerOrBankContact: lossBankContact || undefined,
      }),
    [
      hasPhotos,
      lossArea,
      lossBankContact,
      lossCategory,
      lossCrop,
      lossDate,
      lossLocation,
      lossPolicyRef,
      lossTime,
    ]
  );

  const consentedBriefResult = useMemo(
    () => composeConsentedCallBrief(consentState, candidateContext, kccQuestion),
    [candidateContext, consentState, kccQuestion]
  );

  const filteredSchemes = useMemo(() => {
    const q = schemeQuery.trim().toLowerCase();
    return GOVERNMENT_SCHEMES_CATALOG.filter((scheme) => {
      if (schemeGroup !== 'all' && SCHEME_FILTER_GROUPS[scheme.id] !== schemeGroup) {
        return false;
      }
      if (!q) return true;
      return (
        scheme.schemeName.toLowerCase().includes(q) ||
        scheme.shortName.toLowerCase().includes(q) ||
        scheme.conciseDescription.toLowerCase().includes(q) ||
        scheme.generalEligibilitySummary.toLowerCase().includes(q)
      );
    });
  }, [schemeGroup, schemeQuery]);

  const activeChecklist = useMemo(
    () =>
      EDUCATIONAL_CHECKLIST_FAMILIES.find((item) => item.id === selectedChecklistId) ??
      EDUCATIONAL_CHECKLIST_FAMILIES[0],
    [selectedChecklistId]
  );

  const classifiedFacilityNote = useMemo(
    () =>
      classifyUserFacilityNote({
        facilityName: facilityNoteName,
        facilityType: facilityNoteType,
        locationText: facilityNoteLocation,
        contactText: facilityNoteContact,
        notes: facilityNoteRemarks,
      }),
    [
      facilityNoteContact,
      facilityNoteLocation,
      facilityNoteName,
      facilityNoteRemarks,
      facilityNoteType,
    ]
  );

  const handleCopyCallBrief = async () => {
    const text = consentedBriefResult.callPrepResult?.briefText;
    if (!text) return;
    try {
      if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(text);
        setCopiedCallBrief(true);
        setTimeout(() => setCopiedCallBrief(false), 2200);
      }
    } catch {
      // Clipboard fallback ignored safely when running in restricted browser contexts
    }
  };

  const handleResetCallPrep = () => {
    setConsentState(createDefaultCallContextConsent());
    setCandidateContext({
      crop: '',
      location: '',
      growthStage: '',
      weatherSummary: '',
      personalIdentifiersOrPolicyIds: '',
    });
    setKccQuestion('');
    setCopiedCallBrief(false);
  };

  const showPmfbySection = activeTab === 'all' || activeTab === 'pmfby';
  const showSchemesSection = activeTab === 'all' || activeTab === 'schemes';
  const showDirectoriesSection = activeTab === 'all' || activeTab === 'directories';
  const showGuidesSection = activeTab === 'all' || activeTab === 'guides';

  return (
    <div className="space-y-5 min-w-0 w-full max-w-full overflow-x-hidden">
      {/* A. Page Header & Farmer Context */}
      <PageHeader
        title={pageTitleTxt.text}
        subtitle={pageSubtitleTxt.text}
        heroScene="farm-panorama"
        breadcrumbs={[
          { label: 'AgroPulse AI', to: '/' },
          { label: 'Rural Services & Kisan Suvidha' },
        ]}
        statusBadge={{
          label: 'Local Tools + Official Portals',
          tone: 'verified',
        }}
        actions={
          <div className="flex flex-wrap items-center gap-2 min-w-0">
            <div
              role="group"
              aria-label="Service UI Language Selector"
              className="inline-flex flex-wrap max-w-full items-center gap-1 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-1"
            >
              <Languages size={14} className="ml-1.5 text-[var(--ap-text-muted)] shrink-0" aria-hidden="true" />
              {LOCALE_OPTIONS.map((opt) => {
                const active = locale === opt.id;
                return (
                  <button
                    key={opt.id}
                    type="button"
                    aria-pressed={active}
                    onClick={() => setLocale(opt.id)}
                    className={`min-h-[38px] min-w-[44px] px-2.5 py-1 rounded-[var(--ap-radius-xs)] text-xs font-semibold transition-colors cursor-pointer whitespace-nowrap ${
                      active
                        ? 'bg-[var(--ap-bg-surface)] text-[var(--ap-accent-teal)] shadow-sm border border-[var(--ap-status-success-border)]'
                        : 'text-[var(--ap-text-secondary)] hover:text-[var(--ap-text-primary)]'
                    }`}
                  >
                    {opt.nativeLabel}
                  </button>
                );
              })}
            </div>
            <Button
              variant="primary"
              wrap
              onClick={() => setKccDrawerOpen(true)}
              iconLeft={<Phone size={15} />}
            >
              KCC Call Prep
            </Button>
          </div>
        }
      />

      {/* Epistemic Scope & Honesty Banner */}
      <DataStateBanner
        tone="info"
        title="Transparent Capabilities & Localization Scope"
        detail={`This hub combines local utilities (PMFBY ceiling calculator, consent-gated KCC call brief, pre-mandi checklists), verified official helpline & portal references, and honest disclosures where live provider directories or government APIs are not available. ${SERVICE_LOCALIZATION_SCOPE_DISCLOSURE}`}
      />

      {/* Top Matrix KPI Summary */}
      <div className="grid grid-cols-1 min-[360px]:grid-cols-2 lg:grid-cols-4 gap-3 min-w-0">
        <KpiCard
          title="Independent Utilities"
          value={matrixSummary.independentUtilitiesCount}
          unitLabel="modules"
          tone="teal"
          icon={<Calculator size={16} />}
          provenance={{ label: 'Local Utilities', tone: 'verified' }}
          caption="Work offline without sign-in"
        />
        <KpiCard
          title="Live Directories"
          value={matrixSummary.unavailableLiveDirectoriesCount}
          unitLabel="unavailable"
          tone="orange"
          icon={<ShieldAlert size={16} />}
          provenance={{ label: '0 Fake Records', tone: 'warning' }}
          caption="Official portal links provided"
        />
        <KpiCard
          title="Central Govt Schemes"
          value={GOVERNMENT_SCHEMES_CATALOG.length}
          unitLabel="portals"
          tone="blue"
          icon={<Globe size={16} />}
          provenance={{ label: 'Ref Only', tone: 'info' }}
          caption="Verified URLs; no DBT lookup"
        />
        <KpiCard
          title="Live Govt Claims / DBT"
          value={matrixSummary.officialGovernmentOperationsCount}
          unitLabel="integrations"
          tone="coral"
          icon={<Lock size={16} />}
          provenance={{ label: 'Not Connected', tone: 'blocked' }}
          caption="No policy or enrollment API"
        />
      </div>

      {/* B. Quick-Access Farmer Action Tiles (2 cols mobile, 4 cols desktop, >=44px touch targets) */}
      <section aria-labelledby="kisan-quick-tiles-heading" className="space-y-2.5 min-w-0">
        <div className="flex flex-wrap items-center justify-between gap-2 min-w-0">
          <h2
            id="kisan-quick-tiles-heading"
            className="text-sm sm:text-base font-bold text-[var(--ap-text-primary)]"
          >
            Quick-Access Kisan Suvidha Utilities
          </h2>
          <Badge tone="neutral" className="whitespace-nowrap">
            13 Categorized Capabilities
          </Badge>
        </div>

        <div className="grid grid-cols-1 min-[360px]:grid-cols-2 lg:grid-cols-4 gap-3 min-w-0">
          {/* Tile 1: KCC Helpline */}
          <article className="min-w-0 rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] p-3.5 sm:p-4 shadow-[var(--ap-shadow-card)] flex flex-col justify-between gap-3">
            <div className="space-y-2 min-w-0">
              <div className="flex flex-wrap items-center justify-between gap-1.5">
                <span className="inline-flex h-9 w-9 items-center justify-center rounded-[var(--ap-radius-sm)] bg-[var(--ap-accent-teal-soft)] text-[var(--ap-accent-teal)]">
                  <Phone size={18} />
                </span>
                <Badge tone="verified">
                  Verified Static Ref
                </Badge>
              </div>
              <h3 className="text-xs sm:text-sm font-bold text-[var(--ap-text-primary)] break-words">
                {kccTitleTxt.text}
              </h3>
              <p className="text-[11px] sm:text-xs text-[var(--ap-text-secondary)] leading-relaxed break-words">
                Does: Prepares plain-text brief & user-initiated {KCC_HELPLINE_REFERENCE.tollFreeNumber} link. Does not: auto-dial or file govt tickets.
              </p>
            </div>
            <div className="flex flex-col gap-1.5 min-w-0">
              <Button
                variant="primary"
                size="sm"
                fullWidth
                wrap
                onClick={() => setKccDrawerOpen(true)}
              >
                Open Call Prep
              </Button>
              <a
                href={KCC_HELPLINE_REFERENCE.telHref}
                className="min-h-[44px] w-full max-w-full inline-flex items-center justify-center gap-1.5 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-strong)] bg-[var(--ap-bg-subtle)] px-2.5 py-2 text-xs font-semibold text-[var(--ap-text-primary)] hover:bg-[var(--ap-bg-surface)] text-center whitespace-normal [overflow-wrap:anywhere]"
              >
                <Phone size={13} className="shrink-0" />
                <span className="min-w-0 [overflow-wrap:anywhere]">{callActionTxt.text}</span>
              </a>
            </div>
          </article>

          {/* Tile 2: PMFBY Estimator & Loss Prep */}
          <article className="min-w-0 rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] p-3.5 sm:p-4 shadow-[var(--ap-shadow-card)] flex flex-col justify-between gap-3">
            <div className="space-y-2 min-w-0">
              <div className="flex flex-wrap items-center justify-between gap-1.5">
                <span className="inline-flex h-9 w-9 items-center justify-center rounded-[var(--ap-radius-sm)] bg-[var(--ap-accent-blue-soft)] text-[var(--ap-accent-blue)]">
                  <Calculator size={18} />
                </span>
                <Badge tone="live">
                  Ceiling Estimator
                </Badge>
              </div>
              <h3 className="text-xs sm:text-sm font-bold text-[var(--ap-text-primary)] break-words">
                {pmfbyTitleTxt.text}
              </h3>
              <p className="text-[11px] sm:text-xs text-[var(--ap-text-secondary)] leading-relaxed break-words">
                Does: Computes statutory cap (2% / 1.5% / 5%) & local loss checklist. Does not: quote actuarial rates or submit claims.
              </p>
            </div>
            <Button
              variant="secondary"
              size="sm"
              fullWidth
              wrap
              onClick={() => setActiveTab('pmfby')}
            >
              {calcActionTxt.text}
            </Button>
          </article>

          {/* Tile 3: Post-Harvest & Pre-Mandi Prep */}
          <article className="min-w-0 rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] p-3.5 sm:p-4 shadow-[var(--ap-shadow-card)] flex flex-col justify-between gap-3">
            <div className="space-y-2 min-w-0">
              <div className="flex flex-wrap items-center justify-between gap-1.5">
                <span className="inline-flex h-9 w-9 items-center justify-center rounded-[var(--ap-radius-sm)] bg-[var(--ap-accent-gold-soft)] text-[var(--ap-accent-gold)]">
                  <Warehouse size={18} />
                </span>
                <Badge tone="info">
                  Prep Handoff
                </Badge>
              </div>
              <h3 className="text-xs sm:text-sm font-bold text-[var(--ap-text-primary)] break-words">
                Post-Harvest &amp; Pre-Mandi Prep
              </h3>
              <p className="text-[11px] sm:text-xs text-[var(--ap-text-secondary)] leading-relaxed break-words">
                Does: Links to internal produce lots, weather check &amp; storage notes. Does not: execute official e-NAM auctions.
              </p>
            </div>
            <Link
              to="/marketplace"
              className="min-h-[44px] w-full max-w-full inline-flex items-center justify-center gap-1.5 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-strong)] bg-[var(--ap-bg-subtle)] px-2.5 py-2 text-xs font-semibold text-[var(--ap-text-primary)] hover:bg-[var(--ap-bg-surface)] text-center whitespace-normal [overflow-wrap:anywhere]"
            >
              <span className="min-w-0 [overflow-wrap:anywhere]">Open Marketplace Prep</span>
              <ArrowUpRight size={13} className="shrink-0" />
            </Link>
          </article>

          {/* Tile 4: Schemes & Glossary */}
          <article className="min-w-0 rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] p-3.5 sm:p-4 shadow-[var(--ap-shadow-card)] flex flex-col justify-between gap-3">
            <div className="space-y-2 min-w-0">
              <div className="flex flex-wrap items-center justify-between gap-1.5">
                <span className="inline-flex h-9 w-9 items-center justify-center rounded-[var(--ap-radius-sm)] bg-[var(--ap-accent-violet-soft)] text-[var(--ap-accent-violet)]">
                  <BookOpen size={18} />
                </span>
                <Badge tone="info">
                  7 Central Portals
                </Badge>
              </div>
              <h3 className="text-xs sm:text-sm font-bold text-[var(--ap-text-primary)] break-words">
                {schemesTitleTxt.text}
              </h3>
              <p className="text-[11px] sm:text-xs text-[var(--ap-text-secondary)] leading-relaxed break-words">
                Does: Provides official .gov.in portal links &amp; EN/HI/TE UI glossary. Does not: check live DBT status or e-KYC.
              </p>
            </div>
            <Button
              variant="secondary"
              size="sm"
              fullWidth
              wrap
              onClick={() => setActiveTab('schemes')}
            >
              Browse 7 Schemes
            </Button>
          </article>
        </div>
      </section>

      {/* Inline Verified KCC Call Card */}
      <Card
        title={kccTitleTxt.text}
        subtitle={`Source: ${KCC_HELPLINE_REFERENCE.source.sourceTitle} • Verified ${KCC_HELPLINE_REFERENCE.source.verificationDate}`}
        badge={
          <Badge tone="verified" className="whitespace-nowrap">
            Verified Static Ref
          </Badge>
        }
        headerActions={
          <div className="flex flex-wrap items-center gap-2">
            <AgriVisualAsset variant="crop" commodity="Wheat" size="sm" photo />
            <a
              href={KCC_HELPLINE_REFERENCE.telHref}
              className="min-h-[44px] inline-flex items-center justify-center gap-2 rounded-[var(--ap-radius-sm)] bg-[var(--ap-action-primary)] px-3.5 py-2 text-xs sm:text-sm font-semibold text-[var(--ap-text-inverse)] hover:opacity-95 shadow-sm whitespace-nowrap"
            >
              <Phone size={15} />
              <span>Call {KCC_HELPLINE_REFERENCE.tollFreeNumber}</span>
            </a>
            <Button
              variant="secondary"
              onClick={() => setKccDrawerOpen(true)}
              iconLeft={<ClipboardCheck size={15} />}
            >
              Prepare Call Brief
            </Button>
          </div>
        }
      >
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
          <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 space-y-1">
            <p className="font-semibold text-[var(--ap-text-muted)] uppercase text-[10px]">
              Toll-Free Helpline
            </p>
            <p className="ap-font-mono text-base font-bold text-[var(--ap-text-primary)]">
              {KCC_HELPLINE_REFERENCE.tollFreeNumber}
            </p>
            <p className="text-[11px] text-[var(--ap-text-secondary)]">
              User-initiated dialing only (never triggered automatically).
            </p>
          </div>
          <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 space-y-1">
            <p className="font-semibold text-[var(--ap-text-muted)] uppercase text-[10px]">
              Service Hours &amp; Languages
            </p>
            <p className="font-semibold text-[var(--ap-text-primary)]">
              {KCC_HELPLINE_REFERENCE.operatingHours}
            </p>
            <p className="text-[11px] text-[var(--ap-text-secondary)]">
              {KCC_HELPLINE_REFERENCE.languagesNote}
            </p>
          </div>
          <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 space-y-1">
            <p className="font-semibold text-[var(--ap-text-muted)] uppercase text-[10px]">
              Privacy &amp; Consent Guarantee
            </p>
            <p className="text-[11px] text-[var(--ap-text-secondary)] leading-relaxed">
              {KCC_HELPLINE_REFERENCE.routingCaveat} Use the Call-Prep Drawer to opt in explicitly before attaching crop or weather notes.
            </p>
          </div>
        </div>
      </Card>

      {/* Section Focus Filter TabBar */}
      <TabBar
        ariaLabel="Kisan Suvidha sections"
        activeId={activeTab}
        onChange={(id) => setActiveTab(id as ServicesSectionTab)}
        items={[
          { id: 'all', label: 'All Service Sections' },
          { id: 'pmfby', label: 'PMFBY & Loss Prep', count: 2 },
          { id: 'schemes', label: 'Govt Schemes', count: GOVERNMENT_SCHEMES_CATALOG.length },
          { id: 'directories', label: 'Directories & 13 Matrix', count: 13 },
          { id: 'guides', label: 'Safety SOPs & Glossary', count: EDUCATIONAL_CHECKLIST_FAMILIES.length },
        ]}
      />

      {/* E & F: PMFBY Statutory Ceiling Estimator + Separate Loss-Intimation Preparation */}
      {showPmfbySection ? (
        <section aria-labelledby="pmfby-section-heading" className="grid grid-cols-1 min-[1320px]:grid-cols-2 gap-4 min-w-0">
          <h2 id="pmfby-section-heading" className="sr-only">
            PMFBY Estimator and Loss Intimation Preparation
          </h2>

          {/* E. PMFBY Estimator Card */}
          <Card
            title="PMFBY Statutory Farmer-Share Ceiling Estimator"
            subtitle="Calculates maximum indicative farmer-share ceiling from statutory PMFBY caps (not actuarial quotes)"
            badge={
              <Badge tone="live" className="whitespace-nowrap">
                Statutory Ceiling Only
              </Badge>
            }
          >
            <div className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <SelectControl
                  id="pmfby-crop-category"
                  label="Crop / Season Statutory Category"
                  value={pmfbyCategory}
                  onChange={(e) => setPmfbyCategory(e.target.value)}
                  options={PMFBY_CATEGORY_OPTIONS}
                />
                <FormField
                  id="pmfby-sum-insured"
                  label="User-Provided Sum Insured (INR)"
                  hint="Enter positive insured amount in INR (₹)"
                  inputProps={{
                    type: 'number',
                    min: '1',
                    step: '500',
                    placeholder: 'e.g. 100000',
                    value: sumInsuredText,
                    onChange: (e) => setSumInsuredText(e.target.value),
                  }}
                />
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[11px] font-semibold text-[var(--ap-text-muted)]">
                  Quick Sum Insured:
                </span>
                {['50000', '100000', '150000'].map((preset) => (
                  <Button
                    key={preset}
                    size="sm"
                    variant="subtle"
                    onClick={() => setSumInsuredText(preset)}
                  >
                    {formatInrCurrency(Number(preset))}
                  </Button>
                ))}
                <Button
                  size="sm"
                  variant="subtle"
                  onClick={() => {
                    setPmfbyCategory('');
                    setSumInsuredText('');
                  }}
                >
                  Clear
                </Button>
              </div>

              {/* Domain Output Display (strictly reflecting helper status) */}
              <div aria-live="polite" className="space-y-3">
                {pmfbyResult.status === 'success' ? (
                  <div className="rounded-[var(--ap-radius-md)] border border-[var(--ap-status-info-border)] bg-[var(--ap-status-info-bg)] p-4 space-y-2.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-bold uppercase tracking-wide text-[var(--ap-status-info)]">
                        Maximum indicative farmer premium ceiling — not the exact payable premium
                      </span>
                      <Badge tone="warning" className="whitespace-nowrap">
                        Actuarial Rate Unavailable
                      </Badge>
                    </div>
                    <div className="flex flex-wrap items-baseline gap-2.5">
                      <span className="ap-font-mono text-2xl sm:text-3xl font-bold text-[var(--ap-text-primary)]">
                        {formatInrCurrency(pmfbyResult.maxIndicativeFarmerCeilingInr ?? 0)}
                      </span>
                      <span className="text-xs font-semibold text-[var(--ap-text-secondary)]">
                        ({pmfbyResult.statutoryCapPercent}% cap on {formatInrCurrency(pmfbyResult.sumInsuredInr ?? 0)})
                      </span>
                    </div>
                    <p className="text-xs font-semibold text-[var(--ap-text-primary)]">
                      Category: {pmfbyResult.categoryLabel}
                    </p>
                    <ul className="space-y-1 text-xs text-[var(--ap-text-secondary)] list-disc pl-4">
                      {pmfbyResult.assumptions.map((item, idx) => (
                        <li key={idx}>{item}</li>
                      ))}
                    </ul>
                    <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-status-warning-border)] bg-[var(--ap-bg-surface)] p-2.5 space-y-1 text-[11px] text-[var(--ap-text-secondary)]">
                      {pmfbyResult.disclosures.map((d, idx) => (
                        <p key={idx} className="font-medium">
                          • {d}
                        </p>
                      ))}
                      <p className="text-[var(--ap-text-muted)] pt-0.5">
                        Source: {pmfbyResult.source.sourceTitle} • Verified {pmfbyResult.source.verificationDate} • Never confirms policy active status or enrollment.
                      </p>
                    </div>
                  </div>
                ) : (
                  <DataStateBanner
                    tone={pmfbyResult.status === 'invalid_input' ? 'error' : 'warning'}
                    title={
                      pmfbyResult.status === 'invalid_input'
                        ? 'Invalid PMFBY Estimator Input (Rejected Without Guessing)'
                        : 'More Information Needed for PMFBY Ceiling Calculation'
                    }
                    detail={
                      pmfbyResult.errorMessage ??
                      'Select a supported crop/season category and enter a positive Sum Insured (INR).'
                    }
                  />
                )}
              </div>
            </div>
          </Card>

          {/* F. Separate PMFBY Loss-Intimation Preparation Card */}
          <Card
            title="PMFBY Loss-Intimation Preparation Checklist"
            subtitle="Local preparation checklist only — does NOT submit official claims or verify policy coverage"
            badge={
              <Badge tone="warning">
                Local Prep Only (Not Official Filing)
              </Badge>
            }
          >
            <div className="space-y-3.5">
              <DataStateBanner
                tone="warning"
                title="Important Deadline & Drying-Period Distinction"
                detail="The 72-hour intimation requirement applies to specified loss situations (such as localized calamities or eligible post-harvest losses) under current official guidelines — it is NOT a universal deadline for every crop-loss situation. The maximum 14-day cut-and-spread drying period for eligible notified post-harvest crops is a separate coverage condition, NEVER an alternative 14-day claim-intimation deadline."
              />

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <SelectControl
                  id="pmfby-loss-category"
                  label="Crop-Loss Situation"
                  value={lossCategory}
                  onChange={(e) =>
                    setLossCategory(e.target.value as NonNullable<PmfbyLossPrepInput['lossCategory']>)
                  }
                  options={LOSS_CATEGORY_OPTIONS}
                />
                <FormField
                  id="pmfby-loss-date"
                  label="Loss Occurrence Date (YYYY-MM-DD)"
                  error={lossPrepResult.status === 'invalid_input' ? lossPrepResult.errorMessage : null}
                  inputProps={{
                    type: 'date',
                    value: lossDate,
                    onChange: (e) => setLossDate(e.target.value),
                  }}
                />
                <FormField
                  id="pmfby-loss-crop"
                  label="Notified Crop Name"
                  inputProps={{
                    type: 'text',
                    placeholder: 'e.g. Paddy',
                    value: lossCrop,
                    onChange: (e) => setLossCrop(e.target.value),
                  }}
                />
                <FormField
                  id="pmfby-loss-area"
                  label="Estimated Affected Area"
                  inputProps={{
                    type: 'text',
                    placeholder: 'e.g. 1.5 acres',
                    value: lossArea,
                    onChange: (e) => setLossArea(e.target.value),
                  }}
                />
                <FormField
                  id="pmfby-loss-location"
                  label="Village / Block / District"
                  inputProps={{
                    type: 'text',
                    placeholder: 'e.g. Miryalaguda, Nalgonda',
                    value: lossLocation,
                    onChange: (e) => setLossLocation(e.target.value),
                  }}
                />
                <FormField
                  id="pmfby-loss-bank"
                  label="Bank / Insurer Contact Note (Optional)"
                  inputProps={{
                    type: 'text',
                    placeholder: 'Branch or insurer desk from receipt',
                    value: lossBankContact,
                    onChange: (e) => setLossBankContact(e.target.value),
                  }}
                />
              </div>

              <div className="flex flex-wrap items-center gap-4 text-xs">
                <label
                  htmlFor="pmfby-loss-photos"
                  className="inline-flex items-center gap-2 min-h-[44px] cursor-pointer text-[var(--ap-text-primary)] font-medium"
                >
                  <input
                    id="pmfby-loss-photos"
                    type="checkbox"
                    checked={hasPhotos}
                    onChange={(e) => setHasPhotos(e.target.checked)}
                    className="h-4 w-4 rounded border-[var(--ap-border-strong)]"
                  />
                  <span>Geotagged plot-damage photos ready for Crop Insurance App</span>
                </label>
              </div>

              {lossPrepResult.status === 'success' ? (
                <div className="space-y-2.5">
                  <p className="text-xs font-medium text-[var(--ap-text-secondary)] bg-[var(--ap-bg-subtle)] border border-[var(--ap-border-subtle)] rounded-[var(--ap-radius-sm)] p-2.5">
                    {lossPrepResult.deadlineCaveat}
                  </p>
                  <ul className="space-y-1.5 text-xs">
                    {lossPrepResult.checklistItems.map((item) => (
                      <li
                        key={item.id}
                        className="flex items-start justify-between gap-2 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] px-3 py-2"
                      >
                        <div className="min-w-0 flex-1 space-y-0.5">
                          <div className="flex items-center gap-1.5">
                            {item.completed ? (
                              <CheckCircle2 size={14} className="text-[var(--ap-accent-teal)] shrink-0" />
                            ) : (
                              <ClipboardCheck size={14} className="text-[var(--ap-text-muted)] shrink-0" />
                            )}
                            <span className="font-semibold text-[var(--ap-text-primary)] break-words">
                              {item.label}
                            </span>
                          </div>
                          <p className="text-[11px] text-[var(--ap-text-muted)] pl-5 break-words">
                            {item.guidanceNote}
                          </p>
                        </div>
                        <Badge
                          tone={REVIEW_BADGE_MAP[item.reviewStatus].tone}
                          className="shrink-0 whitespace-nowrap"
                        >
                          {REVIEW_BADGE_MAP[item.reviewStatus].label}
                        </Badge>
                      </li>
                    ))}
                  </ul>
                  <div className="flex flex-wrap items-center gap-2 pt-1 min-w-0">
                    {lossPrepResult.officialChannels.map((ch) =>
                      ch.officialUrl ? (
                        <a
                          key={ch.label}
                          href={ch.officialUrl}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="min-h-[44px] max-w-full inline-flex items-center justify-center gap-1.5 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-strong)] bg-[var(--ap-bg-subtle)] px-3 py-2 text-xs font-semibold text-[var(--ap-text-primary)] hover:bg-[var(--ap-bg-surface)] text-center whitespace-normal [overflow-wrap:anywhere]"
                        >
                          <span className="min-w-0 [overflow-wrap:anywhere]">
                            External Official Portal: {ch.label}
                          </span>
                          <ArrowUpRight size={13} className="shrink-0" />
                        </a>
                      ) : ch.telHref ? (
                        <a
                          key={ch.label}
                          href={ch.telHref}
                          className="min-h-[44px] max-w-full inline-flex items-center justify-center gap-1.5 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-strong)] bg-[var(--ap-bg-subtle)] px-3 py-2 text-xs font-semibold text-[var(--ap-text-primary)] hover:bg-[var(--ap-bg-surface)] text-center whitespace-normal [overflow-wrap:anywhere]"
                        >
                          <Phone size={13} className="shrink-0" />
                          <span className="min-w-0 [overflow-wrap:anywhere]">{ch.label}</span>
                        </a>
                      ) : null
                    )}
                  </div>
                </div>
              ) : null}

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
                <FormField
                  id="pmfby-loss-time"
                  label="Approximate Loss Time (Optional)"
                  inputProps={{
                    type: 'text',
                    placeholder: 'e.g. 16:30',
                    value: lossTime,
                    onChange: (e) => setLossTime(e.target.value),
                  }}
                />
                <FormField
                  id="pmfby-loss-ref"
                  label="Policy / Application Ref (Kept Local)"
                  hint="Masked out of general KCC call briefs"
                  inputProps={{
                    type: 'text',
                    placeholder: 'Held locally for your own checklist',
                    value: lossPolicyRef,
                    onChange: (e) => setLossPolicyRef(e.target.value),
                  }}
                />
              </div>
            </div>
          </Card>
        </section>
      ) : null}

      {/* D. Government Schemes Explorer (7 Catalog Entries) */}
      {showSchemesSection ? (
        <Card
          title={schemesTitleTxt.text}
          subtitle="Informational reference only — links navigate outside AgroPulse-AI to official .gov.in portals"
          badge={
            <Badge tone="info" className="whitespace-nowrap">
              7 Central Schemes
            </Badge>
          }
        >
          <div className="space-y-4">
            <DataStateBanner
              tone="warning"
              title="No Live Beneficiary Status, DBT Ledger, or Enrollment Integration"
              detail="AgroPulse-AI does NOT check live PM-KISAN beneficiary status, verify e-KYC or DBT installments, confirm individual eligibility, or submit government applications. State-level conditions and document lists flagged 'Needs Review' must be confirmed on official portals."
            />

            <FilterBar
              searchValue={schemeQuery}
              onSearchChange={setSchemeQuery}
              searchLabel="Search central government schemes"
              searchPlaceholder="Search PM-KISAN, PMFBY, KCC, Soil Health Card, e-NAM, PM-KUSUM, AIF..."
            >
              {[
                { id: 'all', label: `All (${GOVERNMENT_SCHEMES_CATALOG.length})` },
                { id: 'income_credit', label: 'Income & Credit (2)' },
                { id: 'insurance_soil', label: 'Insurance & Soil (2)' },
                { id: 'market_infra', label: 'Market, Solar & Infra (3)' },
              ].map((chip) => {
                const active = schemeGroup === chip.id;
                return (
                  <button
                    key={chip.id}
                    type="button"
                    aria-pressed={active}
                    onClick={() => setSchemeGroup(chip.id as SchemeGroupFilter)}
                    className={`min-h-[44px] px-3 py-1.5 rounded-[var(--ap-radius-sm)] text-xs font-semibold border cursor-pointer transition-colors whitespace-nowrap ${
                      active
                        ? 'bg-[var(--ap-action-primary)] text-[var(--ap-text-inverse)] border-transparent'
                        : 'bg-[var(--ap-bg-subtle)] text-[var(--ap-text-secondary)] border-[var(--ap-border-subtle)] hover:text-[var(--ap-text-primary)]'
                    }`}
                  >
                    {chip.label}
                  </button>
                );
              })}
            </FilterBar>

            {filteredSchemes.length === 0 ? (
              <EmptyState
                title="No matching government schemes"
                description="Clear or adjust your search filter to view all 7 curated central agricultural portals."
                action={
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => {
                      setSchemeQuery('');
                      setSchemeGroup('all');
                    }}
                  >
                    Show All 7 Schemes
                  </Button>
                }
              />
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3.5 min-w-0">
                {filteredSchemes.map((scheme) => {
                  const reviewMeta = REVIEW_BADGE_MAP[scheme.reviewStatus];
                  const eligMeta = REVIEW_BADGE_MAP[scheme.eligibilityReviewStatus];
                  const docMeta = REVIEW_BADGE_MAP[scheme.requiredDocumentReference.reviewStatus];
                  return (
                    <article
                      key={scheme.id}
                      className="min-w-0 rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] p-4 shadow-[var(--ap-shadow-card)] flex flex-col justify-between gap-3"
                    >
                      <div className="space-y-2.5 min-w-0">
                        <div className="flex flex-wrap items-center justify-between gap-1.5">
                          <div className="inline-flex items-center gap-1.5">
                            <span className="inline-flex h-6 w-6 items-center justify-center rounded-[var(--ap-radius-sm)] bg-[var(--ap-accent-teal-soft)] text-[var(--ap-accent-teal)] shrink-0">
                              <Sprout size={13} aria-hidden="true" />
                            </span>
                            <Badge tone={reviewMeta.tone} className="whitespace-nowrap">
                              {reviewMeta.label}
                            </Badge>
                          </div>
                          <Badge tone="neutral" className="whitespace-nowrap">
                            Verified {scheme.verificationDate}
                          </Badge>
                        </div>

                        <h3 className="text-sm font-bold text-[var(--ap-text-primary)] break-words">
                          {scheme.schemeName}
                        </h3>
                        <p className="text-xs text-[var(--ap-text-secondary)] leading-relaxed break-words">
                          {scheme.conciseDescription}
                        </p>

                        <div className="space-y-1.5 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] p-2.5 text-[11px]">
                          <div className="flex flex-wrap items-center justify-between gap-1">
                            <span className="font-semibold text-[var(--ap-text-primary)]">
                              General Eligibility Summary
                            </span>
                            <Badge tone={eligMeta.tone} className="whitespace-nowrap">
                              {eligMeta.label}
                            </Badge>
                          </div>
                          <p className="text-[var(--ap-text-secondary)] break-words">
                            {scheme.generalEligibilitySummary}
                          </p>
                        </div>

                        <div className="space-y-1 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] p-2.5 text-[11px]">
                          <div className="flex flex-wrap items-center justify-between gap-1">
                            <span className="font-semibold text-[var(--ap-text-primary)]">
                              Documents &amp; State Norms
                            </span>
                            <Badge tone={docMeta.tone} className="whitespace-nowrap">
                              {docMeta.label}
                            </Badge>
                          </div>
                          <p className="text-[var(--ap-text-secondary)] break-words">
                            {scheme.requiredDocumentReference.summary}
                          </p>
                        </div>

                        <p className="text-[11px] font-medium text-[var(--ap-status-warning)] break-words">
                          • {scheme.warnings[0]}
                        </p>
                      </div>

                      <div className="space-y-1.5 pt-2 border-t border-[var(--ap-border-subtle)]">
                        <p className="text-[10px] text-[var(--ap-text-muted)] break-words">
                          Source: {scheme.sourceTitle}
                        </p>
                        <a
                          href={scheme.officialUrl}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="min-h-[44px] w-full inline-flex items-center justify-center gap-1.5 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-strong)] bg-[var(--ap-bg-subtle)] px-3 py-2 text-xs font-semibold text-[var(--ap-text-primary)] hover:bg-[var(--ap-nav-active-bg)] hover:text-[var(--ap-nav-active-text)] transition-colors text-center whitespace-normal break-words"
                        >
                          <span className="min-w-0 break-words">
                            {portalActionTxt.text} ({scheme.shortName})
                          </span>
                          <ArrowUpRight size={14} className="shrink-0" />
                        </a>
                      </div>
                    </article>
                  );
                })}
              </div>
            )}
          </div>
        </Card>
      ) : null}

      {/* C. 5 Unavailable Live Directories + Category 13 Personal Facility Note Boundary */}
      {showDirectoriesSection ? (
        <div className="space-y-4 min-w-0">
          <Card
            title={unavailableDirTxt.text}
            subtitle="Transparent disclosure for facility categories requiring official dataset licensing — zero fabricated provider listings"
            badge={
              <Badge tone="warning" className="whitespace-nowrap">
                5 Directories Unavailable
              </Badge>
            }
          >
            <div className="space-y-4">
              <DataStateBanner
                tone="warning"
                title="No Local Dealer, Lab, Cold Storage, KVK, or Veterinary Provider Directories"
                detail="AgroPulse-AI stores zero verified facility addresses, phone numbers, stock levels, storage vacancies, or doctor schedules. Outbound links navigate directly to official government portals outside AgroPulse-AI."
              />

              <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3.5 min-w-0">
                {unavailableDirectories.map((dir) => (
                  <article
                    key={dir.id}
                    className="min-w-0 rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-4 flex flex-col justify-between gap-3"
                  >
                    <div className="space-y-2 min-w-0">
                      <div className="flex flex-wrap items-center justify-between gap-1.5">
                        <Badge tone="warning" className="whitespace-nowrap">
                          Live Directory Unavailable
                        </Badge>
                        {dir.opensExternalPortal ? (
                          <Badge tone="info" className="whitespace-nowrap">
                            External Official Link
                          </Badge>
                        ) : null}
                      </div>

                      <h3 className="text-sm font-bold text-[var(--ap-text-primary)] break-words">
                        {dir.title}
                      </h3>
                      <p className="text-xs text-[var(--ap-text-secondary)] leading-relaxed break-words">
                        {dir.description}
                      </p>

                      <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-status-warning-border)] bg-[var(--ap-bg-surface)] p-2.5 text-[11px] space-y-1 min-w-0">
                        {dir.warnings.map((w, idx) => (
                          <p key={idx} className="text-[var(--ap-text-secondary)] [overflow-wrap:anywhere] break-all">
                            • {w}
                          </p>
                        ))}
                      </div>

                      {dir.id === 'veterinary-livestock-care' ? (
                        <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-status-info-border)] bg-[var(--ap-status-info-bg)] p-2.5 space-y-1.5 text-[11px]">
                          <p className="font-bold text-[var(--ap-text-primary)]">
                            {MVU_VET_HELPLINE_REFERENCE.name}: {MVU_VET_HELPLINE_REFERENCE.tollFreeNumber}
                          </p>
                          <p className="text-[var(--ap-text-secondary)]">
                            {MVU_VET_HELPLINE_REFERENCE.routingCaveat}
                          </p>
                          <a
                            href={MVU_VET_HELPLINE_REFERENCE.telHref}
                            className="min-h-[44px] max-w-full inline-flex items-center justify-center gap-1.5 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-strong)] bg-[var(--ap-bg-surface)] px-3 py-1.5 text-xs font-semibold text-[var(--ap-text-primary)] text-center whitespace-normal [overflow-wrap:anywhere]"
                          >
                            <Phone size={13} className="shrink-0" />
                            <span className="min-w-0 [overflow-wrap:anywhere]">
                              Dial {MVU_VET_HELPLINE_REFERENCE.tollFreeNumber} (User-Initiated)
                            </span>
                          </a>
                        </div>
                      ) : null}
                    </div>

                    <div className="space-y-2 pt-1 min-w-0">
                      {dir.source ? (
                        <p className="text-[10px] text-[var(--ap-text-muted)] [overflow-wrap:anywhere]">
                          Source: {dir.source.sourceTitle} ({dir.source.verificationDate})
                        </p>
                      ) : null}
                      {dir.officialPortalUrl ? (
                        <a
                          href={dir.officialPortalUrl}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="min-h-[44px] w-full max-w-full inline-flex items-center justify-center gap-1.5 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-strong)] bg-[var(--ap-bg-surface)] px-3 py-2 text-xs font-semibold text-[var(--ap-text-primary)] hover:bg-[var(--ap-bg-subtle)] text-center whitespace-normal [overflow-wrap:anywhere]"
                        >
                          <span className="min-w-0 [overflow-wrap:anywhere]">
                            External Official Portal (Leaves AgroPulse)
                          </span>
                          <ArrowUpRight size={14} className="shrink-0" />
                        </a>
                      ) : null}
                      {dir.internalRoute ? (
                        <Link
                          to={dir.internalRoute}
                          className="min-h-[44px] w-full max-w-full inline-flex items-center justify-center gap-1.5 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] px-3 py-2 text-xs font-semibold text-[var(--ap-accent-teal)] hover:bg-[var(--ap-bg-subtle)] text-center whitespace-normal [overflow-wrap:anywhere]"
                        >
                          <span className="min-w-0 [overflow-wrap:anywhere]">
                            Open AgroPulse {dir.internalRoute} Tool
                          </span>
                          <ArrowUpRight size={13} className="shrink-0" />
                        </Link>
                      ) : null}
                    </div>
                  </article>
                ))}
              </div>
            </div>
          </Card>

          {/* Category 13: User-Entered Facility Notes vs Verified Govt Gate + All 13 Category Matrix */}
          <div className="grid grid-cols-1 min-[1320px]:grid-cols-2 gap-4 min-w-0">
            <Card
              title="Personal Facility Note Boundary Check (Category 13)"
              subtitle="Classifies optional user notes strictly as UNVERIFIED — never promoted to official government directories"
              badge={
                <Badge tone="neutral" className="whitespace-nowrap">
                  User-Entered Only
                </Badge>
              }
            >
              <div className="space-y-3">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <FormField
                    id="facility-note-name"
                    label="Facility / Contact Name (Optional Local Note)"
                    inputProps={{
                      type: 'text',
                      placeholder: 'e.g. Local Cooperative Godown',
                      value: facilityNoteName,
                      onChange: (e) => setFacilityNoteName(e.target.value),
                    }}
                  />
                  <SelectControl
                    id="facility-note-type"
                    label="Facility Type"
                    value={facilityNoteType}
                    onChange={(e) =>
                      setFacilityNoteType(e.target.value as UserFacilityNoteInput['facilityType'])
                    }
                    options={FACILITY_TYPE_OPTIONS}
                  />
                  <FormField
                    id="facility-note-location"
                    label="Village / Town Note"
                    inputProps={{
                      type: 'text',
                      placeholder: 'e.g. Guntur',
                      value: facilityNoteLocation,
                      onChange: (e) => setFacilityNoteLocation(e.target.value),
                    }}
                  />
                  <FormField
                    id="facility-note-contact"
                    label="Personal Note / Contact Ref"
                    inputProps={{
                      type: 'text',
                      placeholder: 'Saved in local session view only',
                      value: facilityNoteContact,
                      onChange: (e) => setFacilityNoteContact(e.target.value),
                    }}
                  />
                </div>
                <FormField
                  id="facility-note-remarks"
                  label="Personal Verification Reminder"
                  inputProps={{
                    type: 'text',
                    placeholder: 'Check WDRA/dealer license independently',
                    value: facilityNoteRemarks,
                    onChange: (e) => setFacilityNoteRemarks(e.target.value),
                  }}
                />
                <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-status-warning-border)] bg-[var(--ap-status-warning-bg)] p-3 space-y-1.5 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2 min-w-0">
                    <Badge tone="warning" className="[overflow-wrap:anywhere] break-all text-left">
                      {classifiedFacilityNote.verificationBadge}
                    </Badge>
                    <span className="text-[11px] font-semibold text-[var(--ap-text-secondary)]">
                      Verified Govt Record: {String(classifiedFacilityNote.isVerifiedGovernmentRecord)}
                    </span>
                  </div>
                  <p className="text-[var(--ap-text-secondary)]">{classifiedFacilityNote.warning}</p>
                </div>
              </div>
            </Card>

            <Card
              title="Complete 13-Category Capability Register"
              subtitle="Audited separation across independent utilities, unavailable live directories, and workflows"
              badge={
                <Badge tone="verified" className="whitespace-nowrap">
                  13 / 13 Classified
                </Badge>
              }
            >
              <div className="space-y-2 max-h-[420px] overflow-y-auto pr-1">
                {KISAN_SUVIDHA_CATEGORIES.map((cat) => {
                  const statusBadge = categoryAvailabilityBadge(cat);
                  return (
                    <div
                      key={cat.id}
                      className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-2.5 flex items-start justify-between gap-2"
                    >
                      <div className="min-w-0 flex-1">
                        <p className="text-xs font-bold text-[var(--ap-text-primary)] [overflow-wrap:anywhere]">
                          {cat.order}. {cat.title}
                        </p>
                        <p className="text-[11px] text-[var(--ap-text-muted)] [overflow-wrap:anywhere] break-all mt-0.5">
                          {cat.primaryClassification} • Public no sign-in: {cat.usableWithoutSignIn ? 'Yes' : 'Auth'}
                        </p>
                      </div>
                      <Badge tone={statusBadge.tone} className="shrink-0">
                        {statusBadge.label}
                      </Badge>
                    </div>
                  );
                })}
              </div>
            </Card>
          </div>
        </div>
      ) : null}

      {/* H & Guides: Educational Preparation Checklists & EN/HI/TE Farmer Quick Glossary */}
      {showGuidesSection ? (
        <section aria-labelledby="guides-glossary-heading" className="grid grid-cols-1 min-[1320px]:grid-cols-2 gap-4 min-w-0">
          <h2 id="guides-glossary-heading" className="sr-only">
            Educational Checklists and Bilingual Farmer Glossary
          </h2>

          {/* Educational Preparation Checklists */}
          <Card
            title="Educational Checklists & Safe Preparation Guides"
            subtitle="Traceable ICAR soil-sampling steps & preparation lists (non-prescriptive, zero medical/chemical dosages)"
            badge={
              <Badge
                tone={REVIEW_BADGE_MAP[activeChecklist.overallReviewStatus].tone}
                className="whitespace-nowrap"
              >
                {REVIEW_BADGE_MAP[activeChecklist.overallReviewStatus].label}
              </Badge>
            }
          >
            <div className="space-y-3">
              <SelectControl
                id="checklist-family-select"
                label="Select Preparation Guide"
                value={selectedChecklistId}
                onChange={(e) => setSelectedChecklistId(e.target.value as ChecklistFamilyId)}
                options={EDUCATIONAL_CHECKLIST_FAMILIES.map((f) => ({
                  value: f.id,
                  label: f.title,
                }))}
              />

              <p className="text-xs text-[var(--ap-text-secondary)]">{activeChecklist.purpose}</p>

              <ul className="space-y-2 text-xs">
                {activeChecklist.items.map((item) => (
                  <li
                    key={item.id}
                    className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 space-y-1"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <Badge
                        tone={REVIEW_BADGE_MAP[item.verificationStatus].tone}
                        className="whitespace-nowrap"
                      >
                        {REVIEW_BADGE_MAP[item.verificationStatus].label}
                      </Badge>
                      {item.source ? (
                        <span className="text-[10px] text-[var(--ap-text-muted)]">
                          {item.source.sourceTitle}
                        </span>
                      ) : null}
                    </div>
                    <p className="text-[var(--ap-text-primary)] leading-relaxed break-words">
                      {item.instruction}
                    </p>
                  </li>
                ))}
              </ul>

              <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-2.5 text-[11px] text-[var(--ap-text-muted)] space-y-1">
                {activeChecklist.limitations.map((lim, idx) => (
                  <p key={idx}>• {lim}</p>
                ))}
              </div>
            </div>
          </Card>

          {/* H. Farmer Quick Glossary (EN / HI / TE) */}
          <Card
            title="Farmer Quick Glossary (EN / हिन्दी / తెలుగు)"
            subtitle="Curated AgroPulse UI terms & definitions — English fallback guaranteed"
            badge={
              <Badge tone="info" className="whitespace-nowrap">
                UI &amp; Glossary Scope
              </Badge>
            }
          >
            <div className="space-y-3">
              <DataStateBanner
                tone="info"
                title="Curated Dictionary Scope"
                detail={SERVICE_LOCALIZATION_SCOPE_DISCLOSURE}
              />

              <div className="space-y-2 max-h-[420px] overflow-y-auto pr-1">
                {CURATED_SERVICE_GLOSSARY.map((entry) => {
                  const localized = translateServiceLabel(entry.key, locale);
                  return (
                    <div
                      key={entry.key}
                      className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 space-y-1"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-1.5">
                        <span className="ap-font-mono text-[10px] font-bold text-[var(--ap-text-muted)]">
                          {entry.key}
                        </span>
                        <Badge tone="neutral" className="whitespace-nowrap">
                          {localized.resolvedLocale.toUpperCase()}
                        </Badge>
                      </div>
                      <p className="text-xs sm:text-sm font-semibold text-[var(--ap-text-primary)] break-words">
                        {localized.text}
                      </p>
                      {locale !== 'en' ? (
                        <p className="text-[11px] text-[var(--ap-text-muted)] break-words">
                          EN: {entry.en}
                        </p>
                      ) : null}
                    </div>
                  );
                })}
              </div>
            </div>
          </Card>
        </section>
      ) : null}

      {/* I. Cross-Module Farmer Journeys & Authoritative Handoffs (Workstream 3) */}
      <Card
        title="Farmer Journeys & Platform Module Handoffs"
        subtitle="Context-aware pathways across Weather, Crop & Soil, Market Comparison, Farm Economics, and Pre-Mandi Prep"
        badge={
          <Badge tone="verified" className="whitespace-nowrap">
            Authoritative Modules
          </Badge>
        }
      >
        <div className="space-y-5 min-w-0">
          <DataStateBanner
            tone="info"
            title="Context-Free Privacy-Preserving Navigation"
            detail="Internal handoffs navigate directly to AgroPulse destinations without placing Aadhaar/bank info, insurance policy IDs, farm budgets, or coordinates into URLs or browser history. Select crops, budgets, and lots explicitly inside each destination module; browser Back returns smoothly."
          />

          {/* 4 Structured End-to-End Farmer Pathways */}
          <div className="space-y-2.5 min-w-0">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-xs sm:text-sm font-bold text-[var(--ap-text-primary)]">
                Coherent Farmer Planning Journeys (4 Workflows)
              </h3>
              <Badge tone="neutral" className="whitespace-nowrap">
                Planning Links Only
              </Badge>
            </div>

            <div className="grid grid-cols-1 min-[1320px]:grid-cols-2 gap-3 min-w-0">
              {FARMER_NAVIGATION_JOURNEYS.map((journey) => (
                <article
                  key={journey.id}
                  className="min-w-0 rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3.5 space-y-2.5"
                >
                  <div className="space-y-1">
                    <h4 className="text-xs sm:text-sm font-bold text-[var(--ap-text-primary)] break-words">
                      {journey.title}
                    </h4>
                    <p className="text-[11px] font-medium text-[var(--ap-text-secondary)] break-words">
                      {journey.summary}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-1.5 min-w-0">
                    {journey.steps.map((step, idx) => {
                      const key = `${journey.id}-${idx}`;
                      if (step.kind === 'INTERNAL_MODULE' && step.to) {
                        return (
                          <Link
                            key={key}
                            to={step.to}
                            className="min-h-[44px] inline-flex items-center gap-1.5 rounded-[var(--ap-radius-sm)] border border-[var(--ap-status-success-border)] bg-[var(--ap-bg-surface)] px-2.5 py-1.5 text-[11px] font-semibold text-[var(--ap-accent-teal)] hover:bg-[var(--ap-accent-teal-soft)] break-words text-left"
                          >
                            <span className="break-words">{step.label}</span>
                            <ArrowUpRight size={12} className="shrink-0" />
                          </Link>
                        );
                      }
                      if (step.kind === 'EXTERNAL_OFFICIAL_PORTAL' && step.officialUrl) {
                        return (
                          <a
                            key={key}
                            href={step.officialUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="min-h-[44px] inline-flex items-center gap-1.5 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-strong)] bg-[var(--ap-bg-surface)] px-2.5 py-1.5 text-[11px] font-semibold text-[var(--ap-text-primary)] hover:bg-[var(--ap-bg-subtle)] break-words text-left"
                          >
                            <Globe size={12} className="shrink-0 text-[var(--ap-accent-blue)]" />
                            <span className="break-words">{step.label}</span>
                            <ArrowUpRight size={12} className="shrink-0" />
                          </a>
                        );
                      }
                      return (
                        <button
                          key={key}
                          type="button"
                          onClick={() => {
                            if (step.sectionHint === 'kcc') {
                              setKccDrawerOpen(true);
                            } else if (step.sectionHint === 'pmfby') {
                              setActiveTab('pmfby');
                            } else if (step.sectionHint === 'guides') {
                              setActiveTab('guides');
                            }
                          }}
                          className="min-h-[44px] inline-flex items-center gap-1 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] px-2.5 py-1.5 text-[11px] font-semibold text-[var(--ap-text-secondary)] hover:text-[var(--ap-text-primary)] cursor-pointer text-left break-words"
                        >
                          <span className="break-words">{step.label}</span>
                        </button>
                      );
                    })}
                  </div>

                  <p className="text-[11px] text-[var(--ap-text-muted)] break-words">
                    • {journey.disclaimer}
                  </p>
                </article>
              ))}
            </div>
          </div>

          {/* 5 Authoritative Internal Destination Contracts */}
          <div className="grid grid-cols-1 md:grid-cols-2 min-[1320px]:grid-cols-3 gap-3.5 min-w-0">
            {CROSS_MODULE_HANDOFF_CONTRACTS.map((contract) => {
              const iconMap: Record<InternalDestinationId, React.ReactNode> = {
                weather: <HelpCircle size={15} />,
                'crop-soil': <Sprout size={15} />,
                marketplace: <Warehouse size={15} />,
                'markets-compare': <AlertTriangle size={15} />,
                'farm-economics': <Calculator size={15} />,
              };
              return (
                <article
                  key={contract.id}
                  className="min-w-0 rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3.5 flex flex-col justify-between gap-2.5"
                >
                  <div className="space-y-2 min-w-0">
                    <div className="flex flex-wrap items-center justify-between gap-1.5 min-w-0">
                      <span className="inline-flex items-center gap-1.5 text-xs font-bold text-[var(--ap-text-primary)] min-w-0">
                        <span className="text-[var(--ap-accent-teal)] shrink-0">
                          {iconMap[contract.id]}
                        </span>
                        <span className="[overflow-wrap:anywhere]">{contract.label}</span>
                      </span>
                      <Badge tone="verified" className="whitespace-nowrap shrink-0">
                        Internal Tool
                      </Badge>
                    </div>
                    <p className="text-[11px] text-[var(--ap-text-secondary)] [overflow-wrap:anywhere] leading-relaxed">
                      {contract.description}
                    </p>
                    <div className="min-w-0 rounded-[var(--ap-radius-xs)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] p-2 text-[10px] text-[var(--ap-text-muted)] space-y-1">
                      <p className="font-semibold text-[var(--ap-text-primary)] [overflow-wrap:anywhere]">
                        {contract.provenanceBadge}
                      </p>
                      <p className="[overflow-wrap:anywhere] break-all">
                        {contract.authorityNote}
                      </p>
                      {contract.requiresSignInRole ? (
                        <p className="font-semibold text-[var(--ap-status-warning)] [overflow-wrap:anywhere]">
                          • {contract.requiresSignInRole}
                        </p>
                      ) : null}
                    </div>
                  </div>

                  <div className="space-y-1.5 pt-1 min-w-0">
                    <Link
                      to={contract.route}
                      className="min-h-[44px] w-full inline-flex items-center justify-center gap-1.5 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-strong)] bg-[var(--ap-bg-surface)] px-2.5 py-2 text-xs font-semibold text-[var(--ap-text-primary)] hover:bg-[var(--ap-bg-subtle)] text-center whitespace-normal break-words"
                    >
                      <span className="break-words">{contract.actionLabel}</span>
                      <ArrowUpRight size={13} className="shrink-0" />
                    </Link>
                    {contract.secondaryRoute && contract.secondaryLabel ? (
                      <Link
                        to={contract.secondaryRoute}
                        className="min-h-[44px] w-full inline-flex items-center justify-center gap-1.5 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] px-2.5 py-1.5 text-[11px] font-semibold text-[var(--ap-accent-teal)] hover:bg-[var(--ap-accent-teal-soft)] text-center whitespace-normal break-words"
                      >
                        <span className="break-words">{contract.secondaryLabel}</span>
                        <ArrowUpRight size={12} className="shrink-0" />
                      </Link>
                    ) : null}
                  </div>
                </article>
              );
            })}
          </div>
        </div>
      </Card>

      {/* G. KCC Consent-Gated Call-Prep Drawer */}
      <DetailSheet
        open={kccDrawerOpen}
        onClose={() => setKccDrawerOpen(false)}
        title="KCC Helpline & Consent-Gated Call-Prep"
        subtitle={`Toll-free ${KCC_HELPLINE_REFERENCE.tollFreeNumber} • Opt-in context formatting (zero auto-dialing or data upload)`}
      >
        <div className="space-y-4">
          <div className="rounded-[var(--ap-radius-md)] border border-[var(--ap-status-success-border)] bg-[var(--ap-accent-teal-soft)] p-3 space-y-1.5">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-bold text-[var(--ap-accent-teal)]">
                Official Static Reference
              </span>
              <Badge tone="verified" className="whitespace-nowrap">
                Verified {KCC_HELPLINE_REFERENCE.source.verificationDate}
              </Badge>
            </div>
            <p className="ap-font-mono text-lg font-bold text-[var(--ap-text-primary)]">
              {KCC_HELPLINE_REFERENCE.tollFreeNumber}
            </p>
            <p className="text-[11px] text-[var(--ap-text-secondary)]">
              {KCC_HELPLINE_REFERENCE.operatingHours} • {KCC_HELPLINE_REFERENCE.languagesNote}
            </p>
            <a
              href={KCC_HELPLINE_REFERENCE.telHref}
              className="mt-1 min-h-[44px] w-full inline-flex items-center justify-center gap-2 rounded-[var(--ap-radius-sm)] bg-[var(--ap-action-primary)] px-3 py-2 text-xs font-semibold text-[var(--ap-text-inverse)]"
            >
              <Phone size={14} />
              <span>{callActionTxt.text} (User-Initiated)</span>
            </a>
          </div>

          {/* Explicit Opt-In Consent Gate (all checkboxes unchecked initially) */}
          <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-strong)] bg-[var(--ap-bg-subtle)] p-3 space-y-2.5">
            <div className="flex items-center gap-1.5 text-xs font-bold text-[var(--ap-text-primary)]">
              <ShieldCheck size={15} className="text-[var(--ap-accent-teal)] shrink-0" />
              <span>Explicit Consent Controls (Default Unchecked)</span>
            </div>

            <label
              htmlFor="kcc-consent-master"
              className="flex items-start gap-2 min-h-[44px] text-xs font-semibold text-[var(--ap-text-primary)] cursor-pointer"
            >
              <input
                id="kcc-consent-master"
                type="checkbox"
                checked={consentState.hasExplicitUserConsent}
                onChange={(e) =>
                  setConsentState((prev) => ({
                    ...prev,
                    hasExplicitUserConsent: e.target.checked,
                  }))
                }
                className="mt-0.5 h-4 w-4 shrink-0"
              />
              <span>
                I explicitly consent to include checked user-entered context fields in this local call brief (nothing is uploaded or saved remotely).
              </span>
            </label>

            <div className="grid grid-cols-2 gap-2 text-xs">
              {(
                [
                  ['includeCrop', 'Include Crop'],
                  ['includeLocation', 'Include Location'],
                  ['includeGrowthStage', 'Include Crop Stage'],
                  ['includeWeatherSummary', 'Include Weather Note'],
                ] as const
              ).map(([fieldKey, label]) => (
                <label
                  key={fieldKey}
                  htmlFor={`kcc-${fieldKey}`}
                  className="flex items-center gap-2 min-h-[44px] px-2 rounded-[var(--ap-radius-xs)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] cursor-pointer"
                >
                  <input
                    id={`kcc-${fieldKey}`}
                    type="checkbox"
                    checked={consentState[fieldKey]}
                    onChange={(e) =>
                      setConsentState((prev) => ({
                        ...prev,
                        [fieldKey]: e.target.checked,
                      }))
                    }
                    className="h-4 w-4 shrink-0"
                  />
                  <span className="text-[11px] font-medium text-[var(--ap-text-secondary)]">
                    {label}
                  </span>
                </label>
              ))}
            </div>
          </div>

          {/* User-Entered Context Fields (Never silently populated from workspace) */}
          <div className="space-y-2.5">
            <FormField
              id="kcc-user-crop"
              label="Crop (User-Entered)"
              inputProps={{
                type: 'text',
                placeholder: 'e.g. Paddy (Kharif)',
                value: candidateContext.crop ?? '',
                onChange: (e) => setCandidateContext((p) => ({ ...p, crop: e.target.value })),
              }}
            />
            <FormField
              id="kcc-user-location"
              label="District / State (User-Entered)"
              inputProps={{
                type: 'text',
                placeholder: 'e.g. Nalgonda, Telangana',
                value: candidateContext.location ?? '',
                onChange: (e) => setCandidateContext((p) => ({ ...p, location: e.target.value })),
              }}
            />
            <FormField
              id="kcc-user-stage"
              label="Crop Growth Stage (User-Entered)"
              inputProps={{
                type: 'text',
                placeholder: 'e.g. Tillering stage',
                value: candidateContext.growthStage ?? '',
                onChange: (e) => setCandidateContext((p) => ({ ...p, growthStage: e.target.value })),
              }}
            />
            <FormField
              id="kcc-user-weather"
              label="Weather Note (User-Entered)"
              inputProps={{
                type: 'text',
                placeholder: 'e.g. Intermittent rain past 2 days',
                value: candidateContext.weatherSummary ?? '',
                onChange: (e) =>
                  setCandidateContext((p) => ({ ...p, weatherSummary: e.target.value })),
              }}
            />
            <FormField
              id="kcc-user-question"
              label="Your Question / Advisory Need"
              inputProps={{
                type: 'text',
                placeholder: 'Describe field symptom or scheme question',
                value: kccQuestion,
                onChange: (e) => setKccQuestion(e.target.value),
              }}
            />
          </div>

          {/* Generated Plain-Text Brief Output */}
          <div className="space-y-2 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <Badge tone="neutral" className="whitespace-nowrap">
                {consentedBriefResult.dataClassificationBySegment.callBriefContent}
              </Badge>
              <span className="text-[11px] font-semibold text-[var(--ap-text-muted)]">
                Transmitted: {String(consentedBriefResult.transmitted)}
              </span>
            </div>

            {consentedBriefResult.callPrepResult ? (
              <pre className="whitespace-pre-wrap break-words rounded-[var(--ap-radius-xs)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] p-2.5 text-[11px] text-[var(--ap-text-primary)] font-mono">
                {consentedBriefResult.callPrepResult.briefText}
              </pre>
            ) : (
              <div className="rounded-[var(--ap-radius-xs)] border border-dashed border-[var(--ap-border-strong)] p-3 text-xs text-[var(--ap-text-muted)]">
                <FileWarning size={15} className="inline mr-1.5" />
                Enter a question or grant explicit opt-in consent above to compose your local plain-text call brief.
              </div>
            )}

            <div className="text-[11px] text-[var(--ap-text-secondary)] space-y-0.5">
              {consentedBriefResult.warnings.map((w, idx) => (
                <p key={idx}>• {w}</p>
              ))}
            </div>

            <div className="flex flex-wrap items-center gap-2 pt-1">
              <Button
                variant="primary"
                size="sm"
                onClick={handleCopyCallBrief}
                disabled={!consentedBriefResult.callPrepResult}
                iconLeft={copiedCallBrief ? <Check size={14} /> : <ClipboardCopy size={14} />}
              >
                {copiedCallBrief ? 'Copied Brief' : 'Copy Call Brief'}
              </Button>
              <Button
                variant="secondary"
                size="sm"
                onClick={handleResetCallPrep}
                iconLeft={<RotateCcw size={14} />}
              >
                Clear / Reset
              </Button>
            </div>
          </div>
        </div>
      </DetailSheet>
    </div>
  );
};
