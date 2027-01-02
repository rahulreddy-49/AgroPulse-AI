import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  CheckCircle2,
  Languages,
  Lock,
  RotateCcw,
  Send,
  ShieldAlert,
  SlidersHorizontal,
  Sparkles,
} from 'lucide-react';
import {
  buildGroundedChatPayload,
  normalizeGroundedApiError,
  sendGroundedQuestion,
  type AssistantConsentScopes,
  type CropContextInput,
  type EconomicsContextInput,
  type LocationContextInput,
  type SoilContextInput,
  type SupportedAssistantLanguage,
} from '../../api/assistantService';
import {
  Badge,
  Button,
  Card,
  DataStateBanner,
  DetailSheet,
  PageHeader,
} from '../ui';
import {
  countEnabledConsentScopes,
  createDefaultAssistantConsent,
  SUGGESTED_PROMPT_CATEGORIES,
  translateAssistantText,
  type AssistantConversationTurn,
  type ConsentScopeKey,
  type SuggestedPromptCategory,
} from './groundedAssistantHelpers';
import { GroundedConsentPanel } from './GroundedConsentPanel';
import { GroundedResponseCard } from './GroundedResponseCard';

const LANGUAGE_OPTIONS: readonly { id: SupportedAssistantLanguage; label: string }[] = [
  { id: 'en', label: 'English' },
  { id: 'hi', label: 'हिन्दी (Hindi)' },
  { id: 'te', label: 'తెలుగు (Telugu)' },
];

export const GroundedAssistantView: React.FC = () => {
  const [language, setLanguage] = useState<SupportedAssistantLanguage>('en');
  const [consent, setConsent] = useState<AssistantConsentScopes>(() =>
    createDefaultAssistantConsent()
  );
  const [cropInput, setCropInput] = useState<CropContextInput>({ crop_name: '' });
  const [locationInput, setLocationInput] = useState<LocationContextInput>({ country: 'India' });
  const [soilInput, setSoilInput] = useState<SoilContextInput>({
    phosphorus_source: 'DAP_18_46',
    area_unit: 'acre',
  });
  const [economicsInput, setEconomicsInput] = useState<EconomicsContextInput>({
    currency: 'INR',
  });

  const [questionInput, setQuestionInput] = useState('');
  const [turns, setTurns] = useState<AssistantConversationTurn[]>([]);
  const [isSending, setIsSending] = useState(false);
  const [inFlightConsentCount, setInFlightConsentCount] = useState<number | null>(null);
  const [statusAnnouncement, setStatusAnnouncement] = useState('');
  const [mobileConsentOpen, setMobileConsentOpen] = useState(false);

  const abortControllerRef = useRef<AbortController | null>(null);
  const sessionEpochRef = useRef(0);
  const bottomAnchorRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    return () => {
      sessionEpochRef.current += 1;
      abortControllerRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    if (turns.length > 0 && bottomAnchorRef.current) {
      bottomAnchorRef.current.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
  }, [turns]);

  const enabledScopeCount = useMemo(() => countEnabledConsentScopes(consent), [consent]);

  const activeScopeLabels = useMemo(() => {
    const labelMap: Record<ConsentScopeKey, string> = {
      crop_context: 'Crop',
      location_context: 'Location',
      market_context: 'Market',
      weather_context: 'Weather',
      soil_context: 'Soil',
      economics_context: 'Economics',
      scheme_context: 'Schemes',
    };
    return (Object.keys(consent) as ConsentScopeKey[])
      .filter((k) => consent[k])
      .map((k) => labelMap[k]);
  }, [consent]);

  const toggleConsentScope = (scope: ConsentScopeKey) => {
    setConsent((prev) => ({
      ...prev,
      [scope]: !prev[scope],
    }));
  };

  const disableAllConsentScopes = () => {
    setConsent(createDefaultAssistantConsent());
  };

  const handleResetSession = () => {
    sessionEpochRef.current += 1;
    abortControllerRef.current?.abort();
    abortControllerRef.current = null;
    setIsSending(false);
    setInFlightConsentCount(null);
    setTurns([]);
    setQuestionInput('');
    setStatusAnnouncement('Assistant session cleared. All in-session messages removed.');
  };

  const submitQuestion = async (
    overrideQuestion?: string,
    overrideConsent?: AssistantConsentScopes,
    replaceTurnId?: string
  ) => {
    const effectiveQuestion = (overrideQuestion ?? questionInput).trim();
    if (!effectiveQuestion || isSending) return;

    const effectiveConsent = overrideConsent ?? consent;
    let requestPayload;
    try {
      requestPayload = buildGroundedChatPayload({
        question: effectiveQuestion,
        language,
        consent: effectiveConsent,
        crop: cropInput,
        location: locationInput,
        soil: soilInput,
        economics: economicsInput,
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Invalid question input.';
      const errId = `turn-${Date.now()}`;
      setTurns((prev) => [
        ...prev,
        {
          id: errId,
          timestampIso: new Date().toISOString(),
          question: effectiveQuestion,
          language,
          consentSnapshot: { ...effectiveConsent },
          status: 'error',
          errorKind: 'validation',
          errorMessage: msg,
        },
      ]);
      return;
    }

    abortControllerRef.current?.abort();
    const controller = new AbortController();
    abortControllerRef.current = controller;
    const requestEpoch = ++sessionEpochRef.current;

    const turnId = replaceTurnId || `turn-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    const loadingTurn: AssistantConversationTurn = {
      id: turnId,
      timestampIso: new Date().toISOString(),
      question: effectiveQuestion,
      language,
      consentSnapshot: { ...effectiveConsent },
      status: 'loading',
    };

    if (replaceTurnId) {
      setTurns((prev) => prev.map((t) => (t.id === replaceTurnId ? loadingTurn : t)));
    } else {
      setTurns((prev) => [...prev, loadingTurn]);
      if (!overrideQuestion) setQuestionInput('');
    }
    setIsSending(true);
    setInFlightConsentCount(countEnabledConsentScopes(effectiveConsent));
    setStatusAnnouncement(translateAssistantText(language, 'sending'));

    try {
      const response = await sendGroundedQuestion(requestPayload, {
        signal: controller.signal,
      });
      if (requestEpoch !== sessionEpochRef.current) return;
      setTurns((prev) =>
        prev.map((t) =>
          t.id === turnId
            ? {
                ...t,
                status: 'success',
                response,
              }
            : t
        )
      );
      setStatusAnnouncement(
        `Grounded 4-part response ready with ${response.sections.verified_data.length} verified record(s).`
      );
    } catch (err) {
      if (requestEpoch !== sessionEpochRef.current) return;
      const normalized = normalizeGroundedApiError(err);
      if (normalized.kind === 'cancelled') {
        setTurns((prev) => prev.filter((t) => t.id !== turnId));
        setStatusAnnouncement('Request cancelled.');
        return;
      }
      setTurns((prev) =>
        prev.map((t) =>
          t.id === turnId
            ? {
                ...t,
                status: 'error',
                errorKind: normalized.kind,
                errorMessage: normalized.message,
              }
            : t
        )
      );
      setStatusAnnouncement(`Error: ${normalized.message}`);
    } finally {
      if (abortControllerRef.current === controller) {
        abortControllerRef.current = null;
        setIsSending(false);
        setInFlightConsentCount(null);
      }
    }
  };

  const handleSuggestedSelect = (cat: SuggestedPromptCategory) => {
    setQuestionInput(cat.prompt[language]);
    // Do NOT silently turn on scopes behind user's back; open Consent drawer or explain,
    // letting users opt-in explicitly before submitting or send immediately as zero-consent general query.
  };

  return (
    <div className="space-y-4 sm:space-y-5 min-w-0">
      <PageHeader
        title={translateAssistantText(language, 'title')}
        subtitle={`${translateAssistantText(language, 'promise')} — ${translateAssistantText(language, 'subtitle')}`}
        breadcrumbs={[{ label: 'AgroPulse AI', to: '/' }, { label: 'AI Assistant' }]}
        statusBadge={{
          label: translateAssistantText(language, 'grounding_badge'),
          tone: 'verified',
        }}
        heroScene="assistant-pulse"
        actions={
          <div className="flex flex-wrap items-center gap-2 min-w-0">
            {/* Language Switcher */}
            <div
              role="group"
              aria-label="Assistant language selector"
              className="inline-flex flex-wrap items-center gap-1 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-1"
            >
              <Languages size={14} className="ml-1.5 text-[var(--ap-text-muted)] shrink-0" aria-hidden="true" />
              {LANGUAGE_OPTIONS.map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setLanguage(opt.id)}
                  aria-pressed={language === opt.id}
                  className={`min-h-[36px] px-2.5 py-1 rounded-[var(--ap-radius-sm)] text-xs font-semibold transition-colors cursor-pointer ${
                    language === opt.id
                      ? 'bg-[var(--ap-bg-surface)] text-[var(--ap-accent-teal)] border border-[var(--ap-status-success-border)] shadow-xs'
                      : 'text-[var(--ap-text-secondary)] hover:text-[var(--ap-text-primary)] border border-transparent'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>

            {/* Mobile Consent Drawer Trigger */}
            <Button
              variant="secondary"
              size="sm"
              className="lg:hidden"
              onClick={() => setMobileConsentOpen(true)}
              iconLeft={<SlidersHorizontal size={14} />}
            >
              Consent ({enabledScopeCount}/7)
            </Button>

            {/* Reset / New Session */}
            <Button
              variant="secondary"
              size="sm"
              onClick={handleResetSession}
              iconLeft={<RotateCcw size={14} />}
            >
              {translateAssistantText(language, 'new_session')}
            </Button>
          </div>
        }
      />

      {/* Responsive Desktop/Tablet Two-Column Grid + Mobile Single Column */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start min-w-0">
        {/* Desktop Persistent Consent & Context Column */}
        <aside className="hidden lg:block lg:col-span-4 min-w-0">
          <GroundedConsentPanel
            idPrefix="desktop-consent"
            language={language}
            consent={consent}
            onToggleScope={toggleConsentScope}
            onDisableAll={disableAllConsentScopes}
            cropInput={cropInput}
            onCropChange={setCropInput}
            locationInput={locationInput}
            onLocationChange={setLocationInput}
            soilInput={soilInput}
            onSoilChange={setSoilInput}
            economicsInput={economicsInput}
            onEconomicsChange={setEconomicsInput}
          />
        </aside>

        {/* Main Workspace Column */}
        <div className="lg:col-span-8 space-y-4 min-w-0">
          {/* Welcome Experience (Reference 04 Atmospheric Botanical Hero + Grounded Scope Summary) */}
          {turns.length === 0 ? (
            <div className="space-y-4">
              <section
                aria-label="Grounded assistant overview banner"
                className="rounded-[var(--ap-radius-lg)] border border-[var(--ap-border-strong)] p-5 sm:p-6 shadow-[var(--ap-shadow-card)] text-white"
                style={{
                  background: 'linear-gradient(135deg, #0F2017 0%, #14532D 52%, #0C4A6E 100%)',
                }}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-white/15 border border-white/25 px-3 py-1 text-[11px] font-bold uppercase tracking-wider">
                    <Sparkles size={13} aria-hidden="true" />
                    <span>Source-Grounded · /chat/grounded</span>
                  </span>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded-full bg-emerald-500/25 border border-emerald-200/35 px-3 py-1 text-[11px] font-bold">
                      Consent: {enabledScopeCount}/7 Scopes
                    </span>
                    <span className="rounded-full bg-white/15 border border-white/25 px-3 py-1 text-[11px] font-bold">
                      Session Only · Zero Persistence
                    </span>
                  </div>
                </div>
                <h2 className="ap-font-display mt-3.5 text-lg sm:text-2xl font-bold tracking-tight">
                  {translateAssistantText(language, 'welcome_heading')}
                </h2>
                <p className="mt-1.5 text-xs sm:text-sm text-emerald-50/90 leading-relaxed max-w-3xl">
                  {translateAssistantText(language, 'welcome_intro')}
                </p>
              </section>

              <Card>
                <div className="space-y-4 min-w-0">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-status-success-border)] bg-[var(--ap-accent-teal-soft)]/40 p-3 space-y-1.5">
                      <h3 className="flex items-center gap-1.5 text-xs font-bold text-[var(--ap-text-primary)]">
                        <CheckCircle2 size={14} className="text-[var(--ap-accent-teal)] shrink-0" aria-hidden="true" />
                        <span>{translateAssistantText(language, 'can_do_title')}</span>
                      </h3>
                      <ul className="space-y-1 text-xs text-[var(--ap-text-secondary)]">
                        <li>• {translateAssistantText(language, 'can_item_1')}</li>
                        <li>• {translateAssistantText(language, 'can_item_2')}</li>
                        <li>• {translateAssistantText(language, 'can_item_3')}</li>
                      </ul>
                    </div>

                    <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-status-warning-border)] bg-[var(--ap-accent-orange-soft)]/40 p-3 space-y-1.5">
                      <h3 className="flex items-center gap-1.5 text-xs font-bold text-[var(--ap-text-primary)]">
                        <ShieldAlert size={14} className="text-[var(--ap-accent-gold)] shrink-0" aria-hidden="true" />
                        <span>{translateAssistantText(language, 'cannot_do_title')}</span>
                      </h3>
                      <ul className="space-y-1 text-xs text-[var(--ap-text-secondary)]">
                        <li>• {translateAssistantText(language, 'cannot_item_1')}</li>
                        <li>• {translateAssistantText(language, 'cannot_item_2')}</li>
                        <li>• {translateAssistantText(language, 'cannot_item_3')}</li>
                      </ul>
                    </div>
                  </div>

                  {/* Suggested Question Categories */}
                  <div className="space-y-2 min-w-0">
                    <span className="block text-[11px] font-bold uppercase tracking-wider text-[var(--ap-text-muted)]">
                      Suggested Grounded Categories (Click to draft question — review Consent scopes before sending)
                    </span>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      {SUGGESTED_PROMPT_CATEGORIES.map((cat) => (
                        <button
                          key={cat.id}
                          type="button"
                          onClick={() => handleSuggestedSelect(cat)}
                          className="min-h-[48px] rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] hover:border-[var(--ap-accent-teal)] p-2.5 text-left transition-colors cursor-pointer space-y-1 min-w-0"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-xs font-bold text-[var(--ap-accent-teal)]">
                              {translateAssistantText(language, cat.titleKey)}
                            </span>
                            <Sparkles size={12} className="text-[var(--ap-accent-teal)] shrink-0" aria-hidden="true" />
                          </div>
                          <p className="text-xs text-[var(--ap-text-secondary)] break-words leading-snug">
                            {cat.prompt[language]}
                          </p>
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
              </Card>
            </div>
          ) : null}

          {/* Conversation Stream */}
          {turns.length > 0 ? (
            <div className="space-y-4 min-w-0" aria-live="polite">
              {turns.map((turn) => (
                <GroundedResponseCard
                  key={turn.id}
                  turn={turn}
                  language={language}
                  onRetry={(failedTurn) =>
                    void submitQuestion(failedTurn.question, failedTurn.consentSnapshot, failedTurn.id)
                  }
                  onFollowupSelect={(nextQ) => {
                    setQuestionInput(nextQ);
                  }}
                />
              ))}
              <div ref={bottomAnchorRef} />
            </div>
          ) : null}

          {/* Screen-reader live announcement region */}
          <div className="sr-only" role="status" aria-live="polite" aria-atomic="true">
            {statusAnnouncement}
          </div>

          {/* Composer Card with Selected Consent Summary */}
          <Card className="sm:sticky sm:bottom-4 z-10 border-[var(--ap-border-strong)]">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void submitQuestion();
              }}
              className="space-y-2.5"
            >
              {/* Pre-submission Consent Status Banner */}
              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                <div className="flex flex-wrap items-center gap-1.5 min-w-0">
                  <Lock size={13} className="text-[var(--ap-accent-teal)] shrink-0" aria-hidden="true" />
                  <span className="font-semibold text-[var(--ap-text-secondary)]">
                    {isSending && inFlightConsentCount !== null
                      ? `Running request (${inFlightConsentCount} scopes locked) · Next send:`
                      : 'Active Consent before send:'}
                  </span>
                  {activeScopeLabels.length > 0 ? (
                    activeScopeLabels.map((lbl) => (
                      <Badge key={lbl} tone="verified">
                        {lbl}
                      </Badge>
                    ))
                  ) : (
                    <Badge tone="neutral">0 Scopes Selected (Private Default)</Badge>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => setMobileConsentOpen(true)}
                  className="lg:hidden text-[11px] font-bold text-[var(--ap-accent-teal)] underline underline-offset-2 cursor-pointer"
                >
                  Adjust Consent
                </button>
              </div>

              {enabledScopeCount === 0 ? (
                <DataStateBanner
                  tone="info"
                  title="Private Default Active (0 Scopes Consented)"
                  detail={translateAssistantText(language, 'privacy_active_note')}
                />
              ) : null}

              <div className="flex flex-col sm:flex-row items-stretch sm:items-end gap-2">
                <div className="flex-1 min-w-0">
                  <label htmlFor="grounded-assistant-question" className="sr-only">
                    {translateAssistantText(language, 'ask_placeholder')}
                  </label>
                  <textarea
                    id="grounded-assistant-question"
                    name="grounded_assistant_question"
                    rows={2}
                    maxLength={2000}
                    value={questionInput}
                    onChange={(e) => setQuestionInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent?.isComposing) {
                        e.preventDefault();
                        void submitQuestion();
                      }
                    }}
                    disabled={isSending}
                    placeholder={translateAssistantText(language, 'ask_placeholder')}
                    className="w-full min-h-[56px] max-h-36 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-strong)] bg-[var(--ap-bg-subtle)] px-3 py-2 text-xs sm:text-sm text-[var(--ap-text-primary)] placeholder:text-[var(--ap-text-muted)] resize-y disabled:opacity-60"
                  />
                </div>
                <Button
                  type="submit"
                  variant="primary"
                  disabled={isSending || !questionInput.trim()}
                  iconLeft={<Send size={15} />}
                  className="min-h-[44px] sm:min-h-[56px] shrink-0"
                >
                  {isSending
                    ? translateAssistantText(language, 'sending')
                    : translateAssistantText(language, 'send')}
                </Button>
              </div>
            </form>
          </Card>
        </div>
      </div>

      {/* Responsive Mobile / Tablet Consent Drawer */}
      <DetailSheet
        open={mobileConsentOpen}
        onClose={() => setMobileConsentOpen(false)}
        title={translateAssistantText(language, 'consent_title')}
        subtitle={translateAssistantText(language, 'consent_subtitle')}
      >
        <GroundedConsentPanel
          idPrefix="mobile-consent"
          language={language}
          consent={consent}
          onToggleScope={toggleConsentScope}
          onDisableAll={disableAllConsentScopes}
          cropInput={cropInput}
          onCropChange={setCropInput}
          locationInput={locationInput}
          onLocationChange={setLocationInput}
          soilInput={soilInput}
          onSoilChange={setSoilInput}
          economicsInput={economicsInput}
          onEconomicsChange={setEconomicsInput}
        />
      </DetailSheet>
    </div>
  );
};
