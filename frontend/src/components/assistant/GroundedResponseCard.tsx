import React, { useState } from 'react';
import {
  AlertTriangle,
  Bot,
  Calculator,
  Check,
  ClipboardCopy,
  Database,
  ExternalLink,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  User,
} from 'lucide-react';
import type { SupportedAssistantLanguage } from '../../api/assistantService';
import { Badge, Button, DataStateBanner, ErrorState, LoadingState } from '../ui';
import {
  badgeForGapStatus,
  badgeForProvider,
  badgeForReviewFlag,
  badgeForVerificationStatus,
  deriveGroundedFollowups,
  formatFactSourceKindLabel,
  formatGroundedAnswerForClipboard,
  translateAssistantText,
  type AssistantConversationTurn,
} from './groundedAssistantHelpers';

export interface GroundedResponseCardProps {
  turn: AssistantConversationTurn;
  language: SupportedAssistantLanguage;
  onRetry: (turn: AssistantConversationTurn) => void;
  onFollowupSelect: (questionText: string) => void;
}

export const GroundedResponseCard: React.FC<GroundedResponseCardProps> = ({
  turn,
  language,
  onRetry,
  onFollowupSelect,
}) => {
  const [copied, setCopied] = useState(false);

  const timeLabel = new Date(turn.timestampIso).toLocaleTimeString([], {
    hour: '2-digit',
    minute: '2-digit',
  });

  const handleCopy = async () => {
    const formatted = formatGroundedAnswerForClipboard(turn);
    if (!formatted) return;
    try {
      await navigator.clipboard.writeText(formatted);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  };

  return (
    <article
      aria-label="Conversation exchange"
      className="space-y-3 rounded-[var(--ap-radius-md)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] p-3.5 sm:p-5 shadow-[var(--ap-shadow-card)] min-w-0"
    >
      {/* User Question */}
      <div className="flex items-start justify-between gap-2 pb-3 border-b border-[var(--ap-border-subtle)] min-w-0">
        <div className="flex items-start gap-2.5 min-w-0 flex-1">
          <span className="p-2 rounded-[var(--ap-radius-sm)] bg-[var(--ap-bg-subtle)] text-[var(--ap-text-primary)] shrink-0">
            <User size={15} aria-hidden="true" />
          </span>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[11px] font-bold uppercase tracking-wider text-[var(--ap-text-muted)]">
                Question ({turn.language.toUpperCase()}) · {timeLabel}
              </span>
              <Badge tone="neutral">
                {Object.values(turn.consentSnapshot).filter(Boolean).length} Scopes Consented
              </Badge>
            </div>
            <p className="mt-1 text-sm font-semibold text-[var(--ap-text-primary)] break-words">
              {turn.question}
            </p>
          </div>
        </div>
      </div>

      {/* Loading */}
      {turn.status === 'loading' ? (
        <LoadingState label={translateAssistantText(language, 'sending')} rows={3} />
      ) : null}

      {/* Error */}
      {turn.status === 'error' ? (
        <ErrorState
          title="Unable to complete grounded request"
          message={turn.errorMessage || 'Backend request failed.'}
          onRetry={() => onRetry(turn)}
        />
      ) : null}

      {/* 4-Part Epistemic Response */}
      {turn.status === 'success' && turn.response ? (
        <div className="space-y-4 min-w-0">
          {/* Metadata strip + Copy control (telemetry strictly isolated from evidence) */}
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--ap-radius-sm)] bg-[var(--ap-bg-subtle)] px-3 py-2 border border-[var(--ap-border-subtle)]">
            <div className="flex flex-wrap items-center gap-1.5 min-w-0">
              <span className="inline-flex h-6 w-6 items-center justify-center rounded-full bg-[var(--ap-accent-teal-soft)] text-[var(--ap-accent-teal)] shrink-0">
                <Bot size={13} aria-hidden="true" />
              </span>
              <Badge tone={badgeForProvider(turn.response.metadata.provider).tone}>
                {badgeForProvider(turn.response.metadata.provider).label}
              </Badge>
              <Badge tone={turn.response.metadata.grounding_mode === 'evidence_backed' ? 'verified' : 'warning'}>
                Grounding: {turn.response.metadata.grounding_mode.replace(/_/g, ' ')}
              </Badge>
              {turn.response.metadata.pii_redacted_count > 0 ? (
                <Badge tone="info">
                  {turn.response.metadata.pii_redacted_count} PII Redacted
                </Badge>
              ) : null}
              <span className="text-[11px] text-[var(--ap-text-muted)] break-words">
                Telemetry indicates runtime engine only — not agricultural confirmation.
              </span>
            </div>
            <Button
              variant="secondary"
              size="sm"
              onClick={handleCopy}
              iconLeft={copied ? <Check size={13} /> : <ClipboardCopy size={13} />}
            >
              {copied
                ? translateAssistantText(language, 'copied')
                : translateAssistantText(language, 'copy_response')}
            </Button>
          </div>

          {/* Section 1: Verified Data */}
          <section
            aria-label={translateAssistantText(language, 'sec_verified')}
            className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-status-success-border)] bg-[var(--ap-accent-teal-soft)]/35 p-3 sm:p-4 space-y-2.5 min-w-0"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="flex items-center gap-1.5 text-xs sm:text-sm font-bold text-[var(--ap-text-primary)]">
                <Database size={15} className="text-[var(--ap-accent-teal)] shrink-0" aria-hidden="true" />
                <span>{translateAssistantText(language, 'sec_verified')}</span>
              </h3>
              <Badge tone={turn.response.sections.verified_data.length > 0 ? 'verified' : 'neutral'}>
                {turn.response.sections.verified_data.length} record(s)
              </Badge>
            </div>

            {turn.response.sections.verified_data.length === 0 ? (
              <p className="text-xs text-[var(--ap-text-secondary)]">
                No verified market, weather, climate, crop-registry, or static scheme records were retrieved for this query and consent configuration.
              </p>
            ) : (
              <div className="grid grid-cols-1 gap-2.5">
                {turn.response.sections.verified_data.map((fact) => {
                  const statusBadge = badgeForVerificationStatus(fact.verification_status);
                  const portalBadge = badgeForReviewFlag(fact.portal_review_status, 'Portal');
                  const eligBadge = badgeForReviewFlag(fact.eligibility_review_status, 'Eligibility');
                  const docBadge = badgeForReviewFlag(fact.required_documents_review_status, 'Required Docs');
                  return (
                    <div
                      key={fact.fact_id}
                      className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] p-3 space-y-1.5 min-w-0"
                    >
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="ap-font-mono text-[10px] font-bold px-1.5 py-0.5 rounded bg-[var(--ap-bg-subtle)] text-[var(--ap-text-secondary)]">
                          {fact.fact_id}
                        </span>
                        <Badge tone={statusBadge.tone}>{statusBadge.label}</Badge>
                        <Badge tone="neutral">{formatFactSourceKindLabel(fact)}</Badge>
                        {fact.is_fresh === false ? (
                          <Badge tone="warning">Stale (&gt;30d)</Badge>
                        ) : null}
                      </div>

                      <p className="text-xs sm:text-sm font-bold text-[var(--ap-text-primary)] break-words">
                        {fact.label}
                      </p>
                      <p className="text-xs text-[var(--ap-text-secondary)] break-words leading-relaxed">
                        {fact.value}
                      </p>

                      {/* Explicit separated Portal vs Eligibility vs Document statuses for schemes */}
                      {portalBadge || eligBadge || docBadge ? (
                        <div className="flex flex-wrap items-center gap-1.5 pt-1">
                          {portalBadge ? <Badge tone={portalBadge.tone}>{portalBadge.label}</Badge> : null}
                          {eligBadge ? <Badge tone={eligBadge.tone}>{eligBadge.label}</Badge> : null}
                          {docBadge ? <Badge tone={docBadge.tone}>{docBadge.label}</Badge> : null}
                          {fact.live_status_lookup_available === false ? (
                            <Badge tone="blocked">No Live Status API</Badge>
                          ) : null}
                        </div>
                      ) : null}

                      {/* Genuine provenance line */}
                      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-[var(--ap-text-muted)] pt-1 border-t border-[var(--ap-border-subtle)] [overflow-wrap:anywhere]">
                        <span>Source: {fact.source_name}</span>
                        {fact.as_of_date ? <span>As of: {fact.as_of_date}</span> : null}
                        {fact.observed_at && fact.observed_at !== fact.as_of_date ? (
                          <span>Observed: {fact.observed_at}</span>
                        ) : null}
                        {fact.geographic_scope ? <span>Scope: {fact.geographic_scope}</span> : null}
                        {fact.variety || fact.grade ? (
                          <span>
                            Series: {fact.variety || '—'} / {fact.grade || '—'}
                          </span>
                        ) : null}
                        {fact.unit ? <span>Unit: {fact.unit}</span> : null}
                        {fact.source_reference && /^https?:\/\//i.test(fact.source_reference) ? (
                          <a
                            href={fact.source_reference}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex items-center gap-1 font-semibold text-[var(--ap-accent-teal)] hover:underline"
                          >
                            <span>Official Ref</span>
                            <ExternalLink size={11} aria-hidden="true" />
                          </a>
                        ) : null}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </section>

          {/* Section 2: User Inputs & Derived Calculations */}
          <section
            aria-label={translateAssistantText(language, 'sec_user')}
            className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-status-warning-border)] bg-[var(--ap-accent-orange-soft)]/30 p-3 sm:p-4 space-y-2.5 min-w-0"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="flex items-center gap-1.5 text-xs sm:text-sm font-bold text-[var(--ap-text-primary)]">
                <Calculator size={15} className="text-[var(--ap-accent-orange)] shrink-0" aria-hidden="true" />
                <span>{translateAssistantText(language, 'sec_user')}</span>
              </h3>
              <Badge tone="illustrative">
                {turn.response.sections.user_inputs_and_derived.length} item(s)
              </Badge>
            </div>

            {turn.response.sections.user_inputs_and_derived.length === 0 ? (
              <p className="text-xs text-[var(--ap-text-secondary)]">
                No user-entered Soil Health Card or Farm Economics assumptions were shared in this turn.
              </p>
            ) : (
              <div className="grid grid-cols-1 gap-2.5">
                {turn.response.sections.user_inputs_and_derived.map((uItem) => (
                  <div
                    key={uItem.item_id}
                    className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] p-3 space-y-1 min-w-0"
                  >
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge tone={uItem.provenance_label === 'USER_ENTERED_DATA' ? 'illustrative' : 'info'}>
                        {uItem.provenance_label === 'USER_ENTERED_DATA'
                          ? 'User-Entered Assumption'
                          : 'Deterministic Calculation'}
                      </Badge>
                      {uItem.unit ? (
                        <span className="text-[11px] font-mono text-[var(--ap-text-muted)]">
                          {uItem.unit}
                        </span>
                      ) : null}
                    </div>
                    <p className="text-xs sm:text-sm font-bold text-[var(--ap-text-primary)] break-words">
                      {uItem.label}
                    </p>
                    <p className="text-xs text-[var(--ap-text-secondary)] break-words">{uItem.value}</p>
                    {uItem.calculation_basis ? (
                      <p className="text-[11px] text-[var(--ap-text-muted)] break-words">
                        Basis: {uItem.calculation_basis}
                      </p>
                    ) : null}
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* Section 3: AI Explanation */}
          <section
            aria-label={translateAssistantText(language, 'sec_ai')}
            className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-status-info-border)] bg-[var(--ap-accent-blue-soft)]/30 p-3 sm:p-4 space-y-2.5 min-w-0"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="flex items-center gap-1.5 text-xs sm:text-sm font-bold text-[var(--ap-text-primary)]">
                <Bot size={15} className="text-[var(--ap-accent-blue)] shrink-0" aria-hidden="true" />
                <span>{translateAssistantText(language, 'sec_ai')}</span>
              </h3>
              <Badge tone="forecast">
                AI-Generated · Mode: {turn.response.sections.ai_explanation.explanation_mode.replace(/_/g, ' ')}
              </Badge>
            </div>

            <p className="text-xs sm:text-sm font-medium text-[var(--ap-text-primary)] break-words leading-relaxed">
              {turn.response.sections.ai_explanation.summary}
            </p>

            {turn.response.sections.ai_explanation.bullet_points.length > 0 ? (
              <ul className="space-y-1.5 text-xs text-[var(--ap-text-secondary)] list-disc pl-4">
                {turn.response.sections.ai_explanation.bullet_points.map((bp, bIdx) => (
                  <li key={bIdx} className="break-words leading-relaxed">
                    {bp}
                  </li>
                ))}
              </ul>
            ) : null}

            {turn.response.sections.ai_explanation.cited_fact_ids.length > 0 ? (
              <div className="flex flex-wrap items-center gap-1.5 pt-1">
                <span className="text-[11px] font-semibold text-[var(--ap-text-muted)]">
                  Cited Evidence IDs:
                </span>
                {turn.response.sections.ai_explanation.cited_fact_ids.map((cid) => (
                  <Badge key={cid} tone="verified">
                    {cid}
                  </Badge>
                ))}
              </div>
            ) : null}

            {turn.response.sections.ai_explanation.safety_disclosures.length > 0 ? (
              <DataStateBanner
                tone="info"
                title="AI Boundary Disclosure"
                detail={turn.response.sections.ai_explanation.safety_disclosures.join(' ')}
              />
            ) : null}
          </section>

          {/* Section 4: Unknown Gaps & Next Steps */}
          <section
            aria-label={translateAssistantText(language, 'sec_gaps')}
            className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 sm:p-4 space-y-2.5 min-w-0"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="flex items-center gap-1.5 text-xs sm:text-sm font-bold text-[var(--ap-text-primary)]">
                <ShieldAlert size={15} className="text-[var(--ap-accent-gold)] shrink-0" aria-hidden="true" />
                <span>{translateAssistantText(language, 'sec_gaps')}</span>
              </h3>
              <Badge tone={turn.response.sections.unknown_gaps_and_next_steps.length > 0 ? 'warning' : 'verified'}>
                {turn.response.sections.unknown_gaps_and_next_steps.length} disclosure(s)
              </Badge>
            </div>

            {turn.response.sections.unknown_gaps_and_next_steps.length === 0 ? (
              <p className="text-xs text-[var(--ap-text-secondary)]">
                No missing source or coverage gaps reported for the active scopes.
              </p>
            ) : (
              <div className="space-y-2">
                {turn.response.sections.unknown_gaps_and_next_steps.map((gap) => {
                  const gBadge = badgeForGapStatus(gap.status);
                  return (
                    <div
                      key={gap.gap_id}
                      className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-surface)] p-2.5 space-y-1 min-w-0"
                    >
                      <div className="flex flex-wrap items-center gap-1.5">
                        <AlertTriangle size={13} className="text-[var(--ap-accent-gold)] shrink-0" aria-hidden="true" />
                        <Badge tone={gBadge.tone}>{gBadge.label}</Badge>
                        <span className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ap-text-muted)]">
                          {gap.category}
                        </span>
                      </div>
                      <p className="text-xs text-[var(--ap-text-primary)] break-words">{gap.reason}</p>
                      <p className="text-[11px] font-medium text-[var(--ap-accent-teal)] break-words">
                        Next step: {gap.next_step}
                      </p>
                    </div>
                  );
                })}
              </div>
            )}
          </section>

          {/* Grounded Follow-up Suggestions */}
          <div className="pt-1 space-y-1.5 min-w-0">
            <span className="block text-[11px] font-bold uppercase tracking-wider text-[var(--ap-text-muted)]">
              Grounded Follow-Up Questions
            </span>
            <div className="flex flex-wrap gap-1.5">
              {deriveGroundedFollowups(turn.response, language).map((fq) => (
                <button
                  key={fq}
                  type="button"
                  onClick={() => onFollowupSelect(fq)}
                  className="min-h-[36px] inline-flex items-center gap-1.5 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-strong)] bg-[var(--ap-bg-subtle)] hover:border-[var(--ap-accent-teal)] px-2.5 py-1.5 text-left text-xs font-medium text-[var(--ap-text-primary)] cursor-pointer transition-colors break-words"
                >
                  <Sparkles size={12} className="text-[var(--ap-accent-teal)] shrink-0" aria-hidden="true" />
                  <span>{fq}</span>
                </button>
              ))}
              <Button
                variant="subtle"
                size="sm"
                onClick={() => onRetry(turn)}
                iconLeft={<RefreshCw size={12} />}
              >
                Re-run
              </Button>
            </div>
          </div>
        </div>
      ) : null}
    </article>
  );
};
