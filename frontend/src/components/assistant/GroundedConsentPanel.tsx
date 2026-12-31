import React from 'react';
import { Lock, RotateCcw, ShieldCheck } from 'lucide-react';
import type {
  AssistantConsentScopes,
  CropContextInput,
  EconomicsContextInput,
  LocationContextInput,
  SoilContextInput,
  SupportedAssistantLanguage,
} from '../../api/assistantService';
import { Badge, Button, Card, FormField, SelectControl } from '../ui';
import {
  CONSENT_SCOPE_METADATA,
  countEnabledConsentScopes,
  translateAssistantText,
  type ConsentScopeKey,
} from './groundedAssistantHelpers';

export interface GroundedConsentPanelProps {
  language: SupportedAssistantLanguage;
  consent: AssistantConsentScopes;
  onToggleScope: (scope: ConsentScopeKey) => void;
  onDisableAll: () => void;
  cropInput: CropContextInput;
  onCropChange: (next: CropContextInput) => void;
  locationInput: LocationContextInput;
  onLocationChange: (next: LocationContextInput) => void;
  soilInput: SoilContextInput;
  onSoilChange: (next: SoilContextInput) => void;
  economicsInput: EconomicsContextInput;
  onEconomicsChange: (next: EconomicsContextInput) => void;
  idPrefix?: string;
}

export const GroundedConsentPanel: React.FC<GroundedConsentPanelProps> = ({
  language,
  consent,
  onToggleScope,
  onDisableAll,
  cropInput,
  onCropChange,
  locationInput,
  onLocationChange,
  soilInput,
  onSoilChange,
  economicsInput,
  onEconomicsChange,
  idPrefix = 'assistant-consent',
}) => {
  const enabledCount = countEnabledConsentScopes(consent);

  const parseOptNum = (val: string): number | undefined => {
    const trimmed = val.trim();
    if (!trimmed) return undefined;
    const n = Number(trimmed);
    return Number.isFinite(n) ? n : undefined;
  };

  return (
    <Card
      title={translateAssistantText(language, 'consent_title')}
      subtitle={translateAssistantText(language, 'consent_subtitle')}
      badge={
        <Badge tone={enabledCount > 0 ? 'info' : 'verified'}>
          <Lock size={11} aria-hidden="true" />
          {enabledCount} / 7 Enabled
        </Badge>
      }
      headerActions={
        <Button
          variant="secondary"
          size="sm"
          disabled={enabledCount === 0}
          onClick={onDisableAll}
          iconLeft={<RotateCcw size={13} />}
        >
          {translateAssistantText(language, 'disable_all')}
        </Button>
      }
    >
      <div className="space-y-3 min-w-0">
        {/* Independent Opt-In Toggles (strictly default OFF) */}
        <div className="space-y-2" role="group" aria-label={translateAssistantText(language, 'consent_title')}>
          {CONSENT_SCOPE_METADATA.map((meta) => {
            const checked = consent[meta.key];
            const inputId = `${idPrefix}-${meta.key}`;
            return (
              <label
                key={meta.key}
                htmlFor={inputId}
                className={`flex items-start gap-2.5 rounded-[var(--ap-radius-sm)] border p-2.5 cursor-pointer transition-colors min-w-0 ${
                  checked
                    ? 'border-[var(--ap-status-success-border)] bg-[var(--ap-accent-teal-soft)]/50'
                    : 'border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] hover:border-[var(--ap-border-strong)]'
                }`}
              >
                <input
                  id={inputId}
                  name={inputId}
                  type="checkbox"
                  checked={checked}
                  onChange={() => onToggleScope(meta.key)}
                  className="mt-1 h-4 w-4 shrink-0 accent-[#0f766e] cursor-pointer"
                />
                <div className="min-w-0 flex-1 space-y-0.5">
                  <div className="flex flex-wrap items-center justify-between gap-1.5">
                    <span className="text-xs font-bold text-[var(--ap-text-primary)]">
                      {translateAssistantText(language, meta.labelKey)}
                    </span>
                    <Badge tone={checked ? 'verified' : 'neutral'}>
                      {checked ? 'Opt-In ON' : 'OFF'}
                    </Badge>
                  </div>
                  <p className="text-[11px] text-[var(--ap-text-secondary)] break-words">
                    {translateAssistantText(language, meta.descriptionKey)}
                  </p>
                  {meta.dependencyNoteKey ? (
                    <p className="text-[10px] font-medium text-[var(--ap-text-muted)] break-words">
                      {translateAssistantText(language, meta.dependencyNoteKey)}
                    </p>
                  ) : null}
                </div>
              </label>
            );
          })}
        </div>

        {/* Optional scoped user-entered inputs shown ONLY when user explicitly consents */}
        {consent.crop_context ? (
          <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-1.5">
              <span className="text-xs font-bold text-[var(--ap-text-primary)]">Crop Inputs</span>
              <Badge tone="illustrative">User-Entered Scope</Badge>
            </div>
            <FormField
              id={`${idPrefix}-crop-name`}
              name="crop_name"
              label="Crop Name"
              inputProps={{
                type: 'text',
                value: cropInput.crop_name,
                onChange: (e) => onCropChange({ ...cropInput, crop_name: e.target.value }),
                placeholder: 'e.g. Turmeric, Rice, Wheat',
              }}
            />
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <FormField
                id={`${idPrefix}-crop-variety`}
                name="crop_variety"
                label="Variety (optional)"
                inputProps={{
                  type: 'text',
                  value: cropInput.variety ?? '',
                  onChange: (e) => onCropChange({ ...cropInput, variety: e.target.value }),
                  placeholder: 'e.g. Finger',
                }}
              />
              <FormField
                id={`${idPrefix}-crop-grade`}
                name="crop_grade"
                label="Grade (optional)"
                inputProps={{
                  type: 'text',
                  value: cropInput.grade ?? '',
                  onChange: (e) => onCropChange({ ...cropInput, grade: e.target.value }),
                  placeholder: 'e.g. Local',
                }}
              />
            </div>
          </div>
        ) : null}

        {consent.location_context ? (
          <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] p-3 space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-1.5">
              <span className="text-xs font-bold text-[var(--ap-text-primary)]">
                Region / Mandi Granularity
              </span>
              <Badge tone="neutral">District / APMC Only</Badge>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <FormField
                id={`${idPrefix}-loc-state`}
                name="loc_state"
                label="State"
                inputProps={{
                  type: 'text',
                  value: locationInput.state ?? '',
                  onChange: (e) => onLocationChange({ ...locationInput, state: e.target.value }),
                  placeholder: 'e.g. Telangana',
                }}
              />
              <FormField
                id={`${idPrefix}-loc-district`}
                name="loc_district"
                label="District"
                inputProps={{
                  type: 'text',
                  value: locationInput.district ?? '',
                  onChange: (e) => onLocationChange({ ...locationInput, district: e.target.value }),
                  placeholder: 'e.g. Nizamabad',
                }}
              />
            </div>
            <FormField
              id={`${idPrefix}-loc-market`}
              name="loc_market"
              label="Mandi Yard Name (optional)"
              inputProps={{
                type: 'text',
                value: locationInput.market_name ?? '',
                onChange: (e) => onLocationChange({ ...locationInput, market_name: e.target.value }),
                placeholder: 'e.g. Nizamabad APMC',
              }}
            />
          </div>
        ) : null}

        {consent.soil_context ? (
          <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-status-warning-border)] bg-[var(--ap-accent-orange-soft)]/30 p-3 space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-1.5">
              <span className="text-xs font-bold text-[var(--ap-text-primary)]">
                User-Entered Soil Health Inputs
              </span>
              <Badge tone="illustrative">User-Entered Only</Badge>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <FormField
                id={`${idPrefix}-soil-ph`}
                name="soil_ph"
                label="Soil pH (0–14)"
                inputProps={{
                  type: 'number',
                  step: '0.1',
                  value: soilInput.soil_ph ?? '',
                  onChange: (e) => onSoilChange({ ...soilInput, soil_ph: parseOptNum(e.target.value) }),
                  placeholder: 'e.g. 6.7',
                }}
              />
              <FormField
                id={`${idPrefix}-soil-n`}
                name="soil_n"
                label="Available N (kg/ha)"
                inputProps={{
                  type: 'number',
                  value: soilInput.nitrogen_kg_ha ?? '',
                  onChange: (e) =>
                    onSoilChange({ ...soilInput, nitrogen_kg_ha: parseOptNum(e.target.value) }),
                  placeholder: 'e.g. 240',
                }}
              />
              <FormField
                id={`${idPrefix}-soil-area`}
                name="soil_area"
                label="Plot Area (acres)"
                inputProps={{
                  type: 'number',
                  step: '0.5',
                  value: soilInput.area_value ?? '',
                  onChange: (e) =>
                    onSoilChange({
                      ...soilInput,
                      area_value: parseOptNum(e.target.value),
                      area_unit: 'acre',
                    }),
                  placeholder: 'e.g. 2',
                }}
              />
              <SelectControl
                id={`${idPrefix}-soil-p-src`}
                name="soil_p_src"
                label="P Carrier Source"
                value={soilInput.phosphorus_source ?? 'DAP_18_46'}
                onChange={(e) =>
                  onSoilChange({
                    ...soilInput,
                    phosphorus_source: e.target.value as 'DAP_18_46' | 'SSP_16',
                  })
                }
                options={[
                  { value: 'DAP_18_46', label: 'DAP (18-46-0)' },
                  { value: 'SSP_16', label: 'SSP (16%)' },
                ]}
              />
            </div>
            <div className="grid grid-cols-3 gap-2">
              <FormField
                id={`${idPrefix}-target-n`}
                name="target_n"
                label="Target N"
                inputProps={{
                  type: 'number',
                  value: soilInput.target_n_kg_ha ?? '',
                  onChange: (e) =>
                    onSoilChange({ ...soilInput, target_n_kg_ha: parseOptNum(e.target.value) }),
                  placeholder: '120',
                }}
              />
              <FormField
                id={`${idPrefix}-target-p`}
                name="target_p"
                label="Target P2O5"
                inputProps={{
                  type: 'number',
                  value: soilInput.target_p2o5_kg_ha ?? '',
                  onChange: (e) =>
                    onSoilChange({ ...soilInput, target_p2o5_kg_ha: parseOptNum(e.target.value) }),
                  placeholder: '60',
                }}
              />
              <FormField
                id={`${idPrefix}-target-k`}
                name="target_k"
                label="Target K2O"
                inputProps={{
                  type: 'number',
                  value: soilInput.target_k2o_kg_ha ?? '',
                  onChange: (e) =>
                    onSoilChange({ ...soilInput, target_k2o_kg_ha: parseOptNum(e.target.value) }),
                  placeholder: '40',
                }}
              />
            </div>
          </div>
        ) : null}

        {consent.economics_context ? (
          <div className="rounded-[var(--ap-radius-sm)] border border-[var(--ap-status-warning-border)] bg-[var(--ap-accent-orange-soft)]/30 p-3 space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-1.5">
              <span className="text-xs font-bold text-[var(--ap-text-primary)]">
                Farm Economics Assumptions
              </span>
              <Badge tone="illustrative">User Assumptions</Badge>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <FormField
                id={`${idPrefix}-econ-area`}
                name="econ_area"
                label="Area (acres)"
                inputProps={{
                  type: 'number',
                  step: '0.5',
                  value: economicsInput.area_acres ?? '',
                  onChange: (e) =>
                    onEconomicsChange({ ...economicsInput, area_acres: parseOptNum(e.target.value) }),
                  placeholder: 'e.g. 2',
                }}
              />
              <FormField
                id={`${idPrefix}-econ-cost`}
                name="econ_cost"
                label="Total Cost (INR)"
                inputProps={{
                  type: 'number',
                  value: economicsInput.total_cultivation_cost_inr ?? '',
                  onChange: (e) =>
                    onEconomicsChange({
                      ...economicsInput,
                      total_cultivation_cost_inr: parseOptNum(e.target.value),
                    }),
                  placeholder: 'e.g. 40000',
                }}
              />
              <FormField
                id={`${idPrefix}-econ-yield`}
                name="econ_yield"
                label="Yield (qtl/acre)"
                inputProps={{
                  type: 'number',
                  step: '0.5',
                  value: economicsInput.expected_yield_qtl_per_acre ?? '',
                  onChange: (e) =>
                    onEconomicsChange({
                      ...economicsInput,
                      expected_yield_qtl_per_acre: parseOptNum(e.target.value),
                    }),
                  placeholder: 'e.g. 20',
                }}
              />
              <FormField
                id={`${idPrefix}-econ-price`}
                name="econ_price"
                label="Target Price (INR/qtl)"
                inputProps={{
                  type: 'number',
                  value: economicsInput.expected_price_inr_per_qtl ?? '',
                  onChange: (e) =>
                    onEconomicsChange({
                      ...economicsInput,
                      expected_price_inr_per_qtl: parseOptNum(e.target.value),
                    }),
                  placeholder: 'e.g. 2500',
                }}
              />
            </div>
          </div>
        ) : null}

        <div className="flex items-start gap-2 rounded-[var(--ap-radius-sm)] border border-[var(--ap-border-subtle)] bg-[var(--ap-bg-subtle)] px-2.5 py-2 text-[11px] text-[var(--ap-text-muted)]">
          <ShieldCheck size={14} className="text-[var(--ap-accent-teal)] mt-0.5 shrink-0" aria-hidden="true" />
          <span>
            Privacy boundary: Conversations stay strictly in this session memory (`0` localStorage or DB persistence).
          </span>
        </div>
      </div>
    </Card>
  );
};
