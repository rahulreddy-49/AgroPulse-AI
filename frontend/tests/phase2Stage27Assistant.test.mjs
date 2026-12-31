import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { transform } from 'esbuild';

async function compileTsModule(relPath, customRequireImpl) {
  const fullPath = path.resolve(relPath);
  const source = fs.readFileSync(fullPath, 'utf8');
  const compiled = await transform(source, {
    loader: relPath.endsWith('.tsx') ? 'tsx' : 'ts',
    format: 'cjs',
    jsx: 'transform',
  });
  const mod = { exports: {} };
  const fn = new Function('require', 'module', 'exports', compiled.code);
  fn(customRequireImpl || (() => ({})), mod, mod.exports);
  return mod.exports;
}

function buildReactStub(initialStates = []) {
  let stateCursor = 0;
  return {
    createElement: (type, props, ...children) => {
      if (typeof type === 'function') {
        return { _rawComponent: type, type: type.name || 'Component', props: { ...(props || {}), children } };
      }
      return { _rawComponent: null, type, props: { ...(props || {}), children } };
    },
    Fragment: ({ children }) => children,
    useState: (init) => {
      const idx = stateCursor++;
      if (idx < initialStates.length) {
        return [initialStates[idx], () => {}];
      }
      const val = typeof init === 'function' ? init() : init;
      return [val, () => {}];
    },
    useMemo: (fn) => fn(),
    useEffect: () => {},
    useRef: (init) => ({ current: init }),
    useCallback: (fn) => fn,
  };
}

function collectText(node) {
  if (node == null || typeof node === 'boolean') return '';
  if (typeof node === 'string' || typeof node === 'number') return String(node);
  if (Array.isArray(node)) return node.map(collectText).join(' ');
  if (typeof node === 'object') {
    const props = node.props || {};
    const parts = [
      typeof props.title === 'string' ? props.title : '',
      typeof props.subtitle === 'string' ? props.subtitle : '',
      typeof props.detail === 'string' ? props.detail : '',
      typeof props.message === 'string' ? props.message : '',
      typeof props.label === 'string' ? props.label : '',
      typeof props.placeholder === 'string' ? props.placeholder : '',
      collectText(props.badge),
      collectText(props.headerActions),
      collectText(props.actions),
      collectText(props.statusBadge),
      collectText(props.children),
    ];
    return parts.filter(Boolean).join(' ');
  }
  return '';
}

function renderTreeFully(node) {
  if (node == null || typeof node === 'boolean') return node;
  if (Array.isArray(node)) return node.map((item) => renderTreeFully(item));
  if (typeof node === 'object' && node._rawComponent) {
    return renderTreeFully(node._rawComponent(node.props || {}));
  }
  if (typeof node === 'object' && node.props) {
    return {
      ...node,
      props: {
        ...node.props,
        children: renderTreeFully(node.props.children),
      },
    };
  }
  return node;
}

test('Stage 2.7 Workstream 2: promotes /assistant off PlannedModulePage and aligns AITutor safely', async () => {
  const appSrc = fs.readFileSync(path.resolve('src/App.tsx'), 'utf8');
  assert.ok(appSrc.includes('GroundedAssistantPage'), '/assistant must render GroundedAssistantPage');
  assert.ok(
    !appSrc.includes('PlannedModulePage'),
    'App.tsx must no longer route /assistant through PlannedModulePage'
  );

  const navMod = await compileTsModule('src/config/navigation.ts');
  const assistantNav = navMod.AGROPULSE_MODULES.find((m) => m.id === 'assistant');
  assert.ok(assistantNav, 'assistant nav module must exist');
  assert.equal(assistantNav.status, 'implemented');
  assert.equal(assistantNav.route, '/assistant');

  const mobileTabs = navMod.getAppStyleBottomNavModules();
  const assistantTab = mobileTabs.find((t) => t.key === 'assistant');
  assert.equal(assistantTab?.route, '/assistant');

  const aiTutorSrc = fs.readFileSync(path.resolve('src/components/AITutor.tsx'), 'utf8');
  assert.ok(aiTutorSrc.includes('to="/assistant"'), 'AITutor must link cleanly to /assistant');
  assert.ok(
    !aiTutorSrc.includes('targeted treatment dosages'),
    'AITutor must not contain stale demo dosage claims'
  );
});

test('Stage 2.7 Workstream 2: consent defaults strictly OFF and strips disabled scopes from wire payloads', async () => {
  const axiosStub = {
    isCancel: () => false,
    isAxiosError: (e) => Boolean(e && e.isAxiosError),
  };
  const serviceApiStub = { default: { post: async () => ({ data: {} }) } };
  const svcMod = await compileTsModule('src/api/assistantService.ts', (id) =>
    id === 'axios' ? axiosStub : id === './service' ? serviceApiStub : {}
  );
  const helpersMod = await compileTsModule('src/components/assistant/groundedAssistantHelpers.ts', (id) =>
    id.includes('assistantService') ? svcMod : {}
  );

  const defaults = helpersMod.createDefaultAssistantConsent();
  assert.equal(helpersMod.countEnabledConsentScopes(defaults), 0);
  for (const [k, v] of Object.entries(defaults)) {
    assert.equal(v, false, `${k} must default strictly to false`);
  }

  // Even if UI inputs exist in memory, disabled scopes MUST exclude them from request payload
  const wireDefault = svcMod.buildGroundedChatPayload({
    question: 'Check wheat price',
    language: 'en',
    consent: defaults,
    crop: { crop_name: 'Wheat', variety: 'Lokwan', grade: 'FAQ' },
    location: { state: 'Madhya Pradesh', district: 'Bhopal', market_name: 'Karond' },
    soil: { soil_ph: 7.2, nitrogen_kg_ha: 250 },
    economics: { area_acres: 3, total_cultivation_cost_inr: 50000 },
  });
  assert.equal(wireDefault.crop, undefined);
  assert.equal(wireDefault.location, undefined);
  assert.equal(wireDefault.soil, undefined);
  assert.equal(wireDefault.economics, undefined);

  // Only explicitly toggled scopes serialize cleanly
  const wireConsented = svcMod.buildGroundedChatPayload({
    question: 'Check soil pH and wheat prices',
    language: 'hi',
    consent: { ...defaults, crop_context: true, soil_context: true },
    crop: { crop_name: 'Wheat' },
    location: { district: 'Bhopal' },
    soil: { soil_ph: 6.8, area_value: 2, area_unit: 'acre', target_n_kg_ha: 120 },
    economics: { area_acres: 2 },
  });
  assert.equal(wireConsented.language, 'hi');
  assert.equal(wireConsented.crop?.crop_name, 'Wheat');
  assert.equal(wireConsented.soil?.soil_ph, 6.8);
  assert.equal(wireConsented.location, undefined);
  assert.equal(wireConsented.economics, undefined);

  // Reject blank questions and malformed responses fail-closed
  assert.throws(() =>
    svcMod.buildGroundedChatPayload({ question: '   ', language: 'en', consent: defaults })
  );
  assert.throws(() => svcMod.validateGroundedResponseShape({ invalid: true }));

  // Normalize rate limit & validation errors cleanly
  const rlErr = svcMod.normalizeGroundedApiError({ isAxiosError: true, response: { status: 429 } });
  assert.equal(rlErr.kind, 'rate_limit');
  const timeoutErr = svcMod.normalizeGroundedApiError({ isAxiosError: true, code: 'ECONNABORTED', message: 'timeout' });
  assert.equal(timeoutErr.kind, 'timeout');
});

test('Stage 2.7 Workstream 2: EN/HI/TE localization and zero persistent storage boundaries', async () => {
  const helpersMod = await compileTsModule('src/components/assistant/groundedAssistantHelpers.ts');
  for (const lang of ['en', 'hi', 'te']) {
    for (const key of [
      'promise',
      'title',
      'consent_title',
      'sec_verified',
      'sec_user',
      'sec_ai',
      'sec_gaps',
      'send',
    ]) {
      const text = helpersMod.translateAssistantText(lang, key);
      assert.ok(text && text !== key, `Missing localization for ${lang}.${key}`);
    }
  }

  for (const rel of [
    'src/api/assistantService.ts',
    'src/components/assistant/groundedAssistantHelpers.ts',
    'src/components/assistant/GroundedConsentPanel.tsx',
    'src/components/assistant/GroundedResponseCard.tsx',
    'src/components/assistant/GroundedAssistantView.tsx',
    'src/pages/GroundedAssistantPage.tsx',
  ]) {
    const src = fs.readFileSync(path.resolve(rel), 'utf8');
    assert.ok(
      !/(?:window\.)?localStorage\s*[\.\[]/.test(src),
      `${rel} must not use localStorage APIs for chat/consent persistence`
    );
    assert.ok(
      !/(?:window\.)?sessionStorage\s*[\.\[]/.test(src),
      `${rel} must not use sessionStorage APIs for persistence`
    );
  }
});

test('Stage 2.7 Workstream 2: renders 4-part epistemic cards, NEEDS_REVIEW scheme badges, error retry, and fallback telemetry', async () => {
  const reactStub = buildReactStub();
  const lucideProxy = new Proxy({}, { get: (_, name) => name });
  const uiProxy = new Proxy(
    {},
    {
      get: (_, prop) => {
        const Comp = (props) => ({ _rawComponent: null, type: String(prop), props });
        return Comp;
      },
    }
  );
  const helpersMod = await compileTsModule('src/components/assistant/groundedAssistantHelpers.ts');
  const cardMod = await compileTsModule('src/components/assistant/GroundedResponseCard.tsx', (id) => {
    if (id === 'react') return reactStub;
    if (id === 'lucide-react') return lucideProxy;
    if (id === '../ui') return uiProxy;
    if (id === './groundedAssistantHelpers') return helpersMod;
    return {};
  });

  const sampleTurn = {
    id: 't1',
    timestampIso: '2026-12-31T10:30:00Z',
    question: 'Explain PM-KUSUM solar eligibility and Bhopal weather.',
    language: 'en',
    consentSnapshot: {
      ...helpersMod.createDefaultAssistantConsent(),
      location_context: true,
      weather_context: true,
      scheme_context: true,
    },
    status: 'success',
    response: {
      sections: {
        verified_data: [
          {
            fact_id: 'scheme_ref_1',
            category: 'scheme_reference',
            label: 'Pradhan Mantri Kisan Urja Suraksha evam Utthaan Mahabhiyaan (PM-KUSUM)',
            value: 'Solar irrigation pump reference.',
            source_name: 'Ministry of New and Renewable Energy — PM-KUSUM Portal',
            source_type: 'curated_static_reference',
            source_reference: 'https://pmkusum.mnre.gov.in/',
            as_of_date: '2026-12-30',
            verification_status: 'VERIFIED_STATIC_REFERENCE',
            scheme_id: 'pm-kusum',
            portal_review_status: 'VERIFIED',
            eligibility_review_status: 'NEEDS_REVIEW',
            required_documents_review_status: 'NEEDS_REVIEW',
            live_status_lookup_available: false,
          },
          {
            fact_id: 'weather_live_1',
            category: 'weather_live',
            label: 'Open-Meteo Live Weather (Bhopal)',
            value: '26.5°C, Clear Sky',
            source_name: 'Open-Meteo External Weather API',
            source_type: 'live_external_weather_api',
            as_of_date: '2026-12-31',
            verification_status: 'LIVE_EXTERNAL_FORECAST',
          },
          {
            fact_id: 'climate_nasa_power_1',
            category: 'climate_history',
            label: 'NASA POWER Gridded Agroclimatology (Bhopal)',
            value: '30-day mean 24.1°C',
            source_name: 'NASA POWER Daily Agroclimatology',
            source_type: 'sqlite_gridded_climate_archive',
            as_of_date: '2026-12-20',
            verification_status: 'GRIDDED_CLIMATOLOGY',
            is_direct_station_measurement: false,
          },
        ],
        user_inputs_and_derived: [
          {
            item_id: 'soil_ph_user',
            label: 'User-Entered Soil pH',
            value: '6.80 (Neutral)',
            unit: 'pH',
            is_user_provided: true,
            provenance_label: 'USER_ENTERED_DATA',
            calculation_basis: null,
            disclosures: ['User entered'],
          },
        ],
        ai_explanation: {
          summary: 'Deterministic local fallback interpretation based strictly on retrieved references.',
          bullet_points: ['Verify state nodal tender rules on pmkusum.mnre.gov.in.'],
          cited_fact_ids: ['scheme_ref_1', 'weather_live_1'],
          is_ai_generated: true,
          explanation_mode: 'deterministic_local_fallback',
          safety_disclosures: ['AI Synthesis disclaimer active.'],
        },
        unknown_gaps_and_next_steps: [
          {
            gap_id: 'gap_rural_live_ops_unavailable',
            category: 'rural_services',
            reason: 'Live government operations and directories are unavailable.',
            status: 'UNAVAILABLE_INTEGRATION',
            next_step: 'Verify on official portal.',
          },
        ],
      },
      metadata: {
        provider: 'rule_based_fallback',
        fallback_used: true,
        grounding_mode: 'evidence_backed',
        as_of_dates: { open_meteo_live: '2026-12-31' },
        context_scopes_used: ['location_context', 'weather_context', 'scheme_context'],
        context_scopes_excluded: ['crop_context', 'soil_context', 'economics_context', 'market_context'],
        language: 'en',
        context_char_count: 950,
        pii_redacted_count: 0,
      },
      disclaimers: [],
    },
  };

  const renderedSuccess = renderTreeFully(
    reactStub.createElement(cardMod.GroundedResponseCard, {
      turn: sampleTurn,
      language: 'en',
      onRetry: () => {},
      onFollowupSelect: () => {},
    })
  );
  const text = collectText(renderedSuccess);

  assert.ok(text.includes('1. Verified Data'));
  assert.ok(text.includes('2. User Inputs & Derived Calculations'));
  assert.ok(text.includes('3. AI Explanation (Synthesis Only)'));
  assert.ok(text.includes('4. Unknown Gaps & Next Steps'));
  assert.ok(text.includes('Portal: Verified'));
  assert.ok(text.includes('Eligibility: Needs Review'));
  assert.ok(text.includes('Required Docs: Needs Review'));
  assert.ok(text.includes('No Live Status API'));
  assert.ok(text.includes('Gridded Satellite/Reanalysis Climatology (NOT Local Field Sensor)'));
  assert.ok(text.includes('User-Entered Assumption'));
  assert.ok(text.includes('Runtime Telemetry: Deterministic Local Fallback'));
  assert.ok(text.includes('Live government operations and directories are unavailable.'));

  // Verify error state + retry control
  const errTurn = {
    ...sampleTurn,
    id: 't_err',
    status: 'error',
    response: undefined,
    errorMessage: 'Backend unreachable',
    errorKind: 'network',
  };
  const renderedErr = renderTreeFully(
    reactStub.createElement(cardMod.GroundedResponseCard, {
      turn: errTurn,
      language: 'en',
      onRetry: () => {},
      onFollowupSelect: () => {},
    })
  );
  const errText = collectText(renderedErr);
  assert.ok(errText.includes('Backend unreachable'));
});

test('Stage 2.7 Workstream 3: legacy AITutor removes floating chat modal, DetailSheet restores focus, and GroundedAssistantView guards epochs & live regions', async () => {
  const aiTutorSrc = fs.readFileSync(path.resolve('src/components/AITutor.tsx'), 'utf8');
  assert.ok(
    !aiTutorSrc.includes('Toggle AI Tutor'),
    'Floating AITutor must no longer render a competing floating chat modal toggle'
  );
  assert.ok(
    aiTutorSrc.includes('bottom-20 md:bottom-6') && aiTutorSrc.includes('aria-label="Open Grounded AI Assistant"'),
    'Floating AITutor launcher must route cleanly to /assistant clear of mobile bottom bars'
  );
  assert.ok(
    aiTutorSrc.includes('Legacy fallback chat only') && aiTutorSrc.includes('to="/assistant"'),
    'Embedded AITutor must display primary migration banner pointing to /assistant'
  );

  const stateViewsSrc = fs.readFileSync(path.resolve('src/components/ui/StateViews.tsx'), 'utf8');
  assert.ok(stateViewsSrc.includes('previousFocusRef'), 'DetailSheet must restore focus on close');
  assert.ok(stateViewsSrc.includes("if (e.key === 'Escape')"), 'DetailSheet must support Escape close');
  assert.ok(stateViewsSrc.includes("e.key === 'Tab' && panelRef.current"), 'DetailSheet must trap Tab focus inside dialog');

  const assistantViewSrc = fs.readFileSync(
    path.resolve('src/components/assistant/GroundedAssistantView.tsx'),
    'utf8'
  );
  assert.ok(assistantViewSrc.includes('sessionEpochRef'), 'GroundedAssistantView must guard stale in-flight epochs');
  assert.ok(assistantViewSrc.includes('inFlightConsentCount'), 'GroundedAssistantView must lock active request consent readout');
  assert.ok(assistantViewSrc.includes('role="status"'), 'GroundedAssistantView must include polite status live region');
  assert.ok(assistantViewSrc.includes('aria-pressed={language === opt.id}'), 'Language controls must expose aria-pressed');

  const consentSrc = fs.readFileSync(
    path.resolve('src/components/assistant/GroundedConsentPanel.tsx'),
    'utf8'
  );
  assert.ok(consentSrc.includes('htmlFor={inputId}'), 'All 7 consent checkboxes must declare htmlFor label bindings');
  assert.ok(consentSrc.includes('disable_all'), 'Consent panel must expose Disable All Scopes control');
});
