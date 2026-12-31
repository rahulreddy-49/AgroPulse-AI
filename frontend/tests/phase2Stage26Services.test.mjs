import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { transform } from 'esbuild';

async function compileTsModule(relPath) {
  const fullPath = path.resolve(relPath);
  const source = fs.readFileSync(fullPath, 'utf8');
  const compiled = await transform(source, {
    loader: 'ts',
    format: 'cjs',
  });
  const mod = { exports: {} };
  const fn = new Function('require', 'module', 'exports', compiled.code);
  fn(() => ({}), mod, mod.exports);
  return mod.exports;
}

test('Stage 2.6 Category & Provenance: enforces 13 unique categories, unavailable directories, and non-verified user notes', async () => {
  const h = await compileTsModule('src/utils/ruralServicesHelpers.ts');

  assert.equal(h.KISAN_SUVIDHA_CATEGORIES.length, 13);
  const ids = h.KISAN_SUVIDHA_CATEGORIES.map((c) => c.id);
  assert.equal(new Set(ids).size, 13, 'All 13 Kisan Suvidha category IDs must be unique');

  const expectedIds = [
    'kcc-helpline-hub',
    'pmfby-estimator-loss-prep',
    'post-harvest-pre-mandi-checklist',
    'bilingual-field-glossary',
    'input-dealers-directory',
    'soil-testing-labs-directory',
    'cold-storage-wdra-directory',
    'kvk-extension-directory',
    'veterinary-livestock-care',
    'govt-schemes-navigator',
    'consent-gated-call-composer',
    'pmfby-claim-readiness-handoff',
    'facility-notes-vs-verified-gate',
  ];
  assert.deepEqual(ids, expectedIds);

  const summary = h.summarizeKisanSuvidhaCategories();
  assert.equal(summary.totalCategories, 13);
  assert.equal(summary.independentUtilitiesCount, 4);
  assert.equal(summary.directoryOrKnowledgeCount, 6);
  assert.equal(summary.consentOrIntegrationCount, 3);
  assert.equal(summary.unavailableLiveDirectoriesCount, 5);
  assert.equal(
    summary.officialGovernmentOperationsCount,
    0,
    'Zero categories may claim authorized official government operations'
  );

  for (const dirId of [
    'input-dealers-directory',
    'soil-testing-labs-directory',
    'cold-storage-wdra-directory',
    'kvk-extension-directory',
    'veterinary-livestock-care',
  ]) {
    const cat = h.getKisanSuvidhaCategoryById(dirId);
    assert.ok(cat, `Missing directory category ${dirId}`);
    assert.equal(cat.availabilityStatus, 'UNAVAILABLE_LIVE_DIRECTORY');
    assert.equal(cat.dataClassification, 'UNAVAILABLE_LIVE_DATA');
    assert.equal(cat.isLiveDirectory, false);
    assert.equal(cat.isOfficialGovernmentOperation, false);
  }

  const userNote = h.classifyUserFacilityNote({
    facilityName: '  Sri   Sai Cold Storage  ',
    facilityType: 'COLD_STORAGE',
    locationText: 'Guntur, AP',
    contactText: 'User note only',
  });
  assert.equal(userNote.status, 'success');
  assert.equal(userNote.dataClassification, 'USER_ENTERED_DATA');
  assert.equal(userNote.verificationBadge, 'USER_ENTERED_NOT_VERIFIED_DIRECTORY');
  assert.equal(userNote.isVerifiedGovernmentRecord, false);
  assert.equal(userNote.isWdbaOrGovernmentAccredited, false);
  assert.equal(userNote.normalizedNote.facilityName, 'Sri Sai Cold Storage');

  const emptyNote = h.classifyUserFacilityNote({ facilityName: '   ' });
  assert.equal(emptyNote.status, 'insufficient_information');
  assert.equal(emptyNote.isVerifiedGovernmentRecord, false);
});

test('Stage 2.6 KCC Helper: enforces verified 1800-180-1551 provenance, input normalization, and zero transmission', async () => {
  const h = await compileTsModule('src/utils/ruralServicesHelpers.ts');

  assert.equal(h.KCC_HELPLINE_REFERENCE.tollFreeNumber, '1800-180-1551');
  assert.equal(h.KCC_HELPLINE_REFERENCE.telHref, 'tel:18001801551');
  assert.equal(h.KCC_HELPLINE_REFERENCE.userInitiatedOnly, true);
  assert.equal(h.KCC_HELPLINE_REFERENCE.source.reviewStatus, 'VERIFIED');
  assert.equal(h.KCC_HELPLINE_REFERENCE.source.officialUrl, 'https://krishivistar.gov.in/');
  assert.ok(h.KCC_HELPLINE_REFERENCE.source.verificationDate);

  const emptyBrief = h.formatKccCallBrief({});
  assert.equal(emptyBrief.status, 'insufficient_information');
  assert.equal(emptyBrief.hasUserContext, false);
  assert.equal(emptyBrief.transmitted, false);
  assert.equal(emptyBrief.autoDialTriggered, false);
  assert.equal(emptyBrief.savedWorkspaceRead, false);
  assert.ok(emptyBrief.briefText.includes('1800-180-1551'));

  const partialBrief = h.formatKccCallBrief({
    crop: '   Paddy  \n  (Kharif) ',
    stateOrDistrict: ' Nalgonda,   Telangana ',
    questionOrIssue: '  Leaf tip yellowing after heavy rain   ',
  });
  assert.equal(partialBrief.status, 'success');
  assert.equal(partialBrief.hasUserContext, true);
  assert.equal(partialBrief.normalizedInput.crop, 'Paddy (Kharif)');
  assert.equal(partialBrief.normalizedInput.stateOrDistrict, 'Nalgonda, Telangana');
  assert.equal(partialBrief.dataClassification, 'USER_ENTERED_DATA');
  assert.equal(partialBrief.transmitted, false);
  assert.equal(partialBrief.autoDialTriggered, false);
  assert.ok(partialBrief.briefText.includes('Nalgonda, Telangana'));
  assert.ok(partialBrief.briefText.includes('No call placed'));
});

test('Stage 2.6 PMFBY Engine: enforces 2%/1.5%/5% statutory ceiling distinction, invalid rejections, and loss-intimation caveats', async () => {
  const h = await compileTsModule('src/utils/ruralServicesHelpers.ts');

  const kharif = h.estimatePmfbyFarmerPremiumCeiling({
    cropCategory: 'KHARIF_FOOD_OILSEED',
    sumInsuredInr: 100000,
  });
  assert.equal(kharif.status, 'success');
  assert.equal(kharif.statutoryCapPercent, 2.0);
  assert.equal(kharif.maxIndicativeFarmerCeilingInr, 2000);
  assert.equal(kharif.isExactPayablePremium, false);
  assert.equal(kharif.isMaximumIndicativeCeiling, true);
  assert.equal(kharif.actuarialRateInrPercent, null);
  assert.equal(kharif.actuarialRateStatus, 'UNAVAILABLE_REQUIRES_OFFICIAL_NOTIFICATION');
  assert.equal(kharif.coverageConfirmed, false);
  assert.equal(kharif.enrollmentConfirmed, false);
  assert.ok(
    kharif.assumptions.some((a) => a.toLowerCase().includes('may be lower')),
    'Must disclose that actual payable premium may be lower'
  );

  const rabi = h.estimatePmfbyFarmerPremiumCeiling({
    cropCategory: 'RABI_FOOD_OILSEED',
    sumInsuredInr: 80000,
  });
  assert.equal(rabi.status, 'success');
  assert.equal(rabi.statutoryCapPercent, 1.5);
  assert.equal(rabi.maxIndicativeFarmerCeilingInr, 1200);

  const commercial = h.estimatePmfbyFarmerPremiumCeiling({
    cropCategory: 'ANNUAL_COMMERCIAL_HORTICULTURAL',
    sumInsuredInr: 150000,
  });
  assert.equal(commercial.status, 'success');
  assert.equal(commercial.statutoryCapPercent, 5.0);
  assert.equal(commercial.maxIndicativeFarmerCeilingInr, 7500);

  // Reject missing / invalid / negative / zero / non-finite / ambiguous inputs
  assert.equal(
    h.estimatePmfbyFarmerPremiumCeiling({ cropCategory: 'KHARIF_FOOD_OILSEED' }).status,
    'insufficient_information'
  );
  for (const badVal of [0, -5000, Number.NaN, Number.POSITIVE_INFINITY, 'abc']) {
    const res = h.estimatePmfbyFarmerPremiumCeiling({
      cropCategory: 'KHARIF_FOOD_OILSEED',
      sumInsuredInr: badVal,
    });
    assert.equal(res.status, 'invalid_input', `Expected invalid_input for sumInsuredInr=${String(badVal)}`);
    assert.equal(res.maxIndicativeFarmerCeilingInr, null);
  }
  const unsupported = h.estimatePmfbyFarmerPremiumCeiling({
    cropCategory: 'KHARIF_OR_HORTICULTURAL_AMBIGUOUS',
    sumInsuredInr: 50000,
  });
  assert.equal(unsupported.status, 'invalid_input');

  // Loss-intimation checklist validation and caveats
  const badDateLoss = h.buildPmfbyLossIntimationChecklist({ lossDate: '31-12-2026' });
  assert.equal(badDateLoss.status, 'invalid_input');

  const lossPrep = h.buildPmfbyLossIntimationChecklist({
    lossCategory: 'LOCALIZED_CALAMITY',
    lossDate: '2026-12-30',
    lossTime: '16:30',
    crop: 'Paddy',
    affectedAreaText: '1.5 acres',
    locationText: 'Miryalaguda, Nalgonda',
    hasGeotaggedPhotos: true,
  });
  assert.equal(lossPrep.status, 'success');
  assert.equal(lossPrep.submitsOfficialClaim, false);
  assert.equal(lossPrep.satisfiesOfficialReportingRequirement, false);
  assert.equal(lossPrep.tracksClaimStatus, false);
  assert.ok(lossPrep.deadlineCaveat.includes('72-hour'));
  assert.ok(lossPrep.deadlineCaveat.includes('does NOT constitute official intimation'));
  assert.ok(lossPrep.checklistItems.length >= 7);

  const areaLossPrep = h.buildPmfbyLossIntimationChecklist({
    lossCategory: 'WIDESPREAD_AREA_YIELD',
  });
  assert.ok(areaLossPrep.deadlineCaveat.includes('Crop Cutting Experiments'));
});

test('Stage 2.6 Schemes & Checklists: verifies 7 schemes, review flags, and non-prescription constraints', async () => {
  const h = await compileTsModule('src/utils/ruralServicesHelpers.ts');

  assert.equal(h.GOVERNMENT_SCHEMES_CATALOG.length, 7);
  const schemeIds = h.GOVERNMENT_SCHEMES_CATALOG.map((s) => s.id);
  assert.deepEqual(schemeIds, [
    'pm-kisan',
    'pmfby',
    'kcc-miss',
    'soil-health-card',
    'e-nam',
    'pm-kusum',
    'agriculture-infrastructure-fund',
  ]);
  for (const scheme of h.GOVERNMENT_SCHEMES_CATALOG) {
    assert.ok(scheme.officialUrl.startsWith('https://'));
    assert.ok(scheme.sourceTitle.length > 5);
    assert.equal(scheme.verificationDate, h.STAGE_2_6_VERIFICATION_DATE);
    assert.equal(scheme.liveStatusLookupAvailable, false);
    assert.equal(
      scheme.requiredDocumentReference.reviewStatus,
      'NEEDS_REVIEW',
      `Granular document requirements for ${scheme.id} must be flagged NEEDS_REVIEW`
    );
  }

  assert.equal(h.EDUCATIONAL_CHECKLIST_FAMILIES.length, 7);
  for (const family of h.EDUCATIONAL_CHECKLIST_FAMILIES) {
    assert.equal(family.containsPesticideDosageOrPrescription, false);
    assert.equal(family.containsVeterinaryDiagnosisOrMedication, false);
    assert.equal(family.guaranteesFacilityLicenseOrAvailability, false);
  }
  const soilFamily = h.getChecklistFamilyById('soil-sampling-prep');
  assert.ok(soilFamily);
  assert.equal(soilFamily.overallReviewStatus, 'VERIFIED');
  assert.ok(soilFamily.items.some((i) => i.instruction.includes('0–15 cm') && i.verificationStatus === 'VERIFIED'));
});

test('Stage 2.6 Localization & Consent Privacy: validates EN/HI/TE fallback, default deny, and PII stripping', async () => {
  const h = await compileTsModule('src/utils/ruralServicesHelpers.ts');

  assert.equal(h.translateServiceLabel('page.title', 'en').text, 'Rural Services & Kisan Suvidha');
  assert.ok(h.translateServiceLabel('page.title', 'hi').text.length > 0);
  assert.ok(h.translateServiceLabel('page.title', 'te').text.length > 0);

  const missingKey = h.translateServiceLabel('nonexistent.key.xyz', 'te');
  assert.equal(missingKey.resolvedLocale, 'en');
  assert.equal(missingKey.usedFallback, true);
  assert.ok(missingKey.text.length > 0);
  assert.ok(missingKey.scopeDisclosure.includes('does NOT translate'));

  const blankKey = h.translateServiceLabel('   ', 'hi');
  assert.equal(blankKey.resolvedLocale, 'en');
  assert.equal(blankKey.text, 'Service Information');

  const defaultConsent = h.createDefaultCallContextConsent();
  assert.equal(defaultConsent.hasExplicitUserConsent, false);
  assert.equal(defaultConsent.includeCrop, false);
  assert.equal(defaultConsent.includeLocation, false);
  assert.equal(defaultConsent.includeGrowthStage, false);
  assert.equal(defaultConsent.includeWeatherSummary, false);
  assert.equal(defaultConsent.excludePersonalIdentifiers, true);

  // Without explicit user consent, candidate workspace values must NEVER leak into brief
  const blockedContext = h.composeConsentedCallBrief(
    defaultConsent,
    {
      crop: 'Cotton',
      location: 'Warangal',
      growthStage: 'Boll formation',
      weatherSummary: 'Dry spell 5 days',
      personalIdentifiersOrPolicyIds: 'PMFBY-APP-99887766',
    },
    'When should irrigation resume?'
  );
  assert.equal(blockedContext.consentGranted, false);
  assert.equal(blockedContext.transmitted, false);
  assert.equal(blockedContext.accessedSavedWorkspaceDirectly, false);
  assert.equal(blockedContext.strippedPersonalIdentifiers, true);
  assert.deepEqual(blockedContext.includedUserFields, []);
  assert.equal(blockedContext.callPrepResult.briefText.includes('Cotton'), false);
  assert.equal(blockedContext.callPrepResult.briefText.includes('PMFBY-APP-99887766'), false);

  // With explicit opt-in consent, include ONLY opted-in fields and still strip sensitive identifiers
  const consented = h.composeConsentedCallBrief(
    {
      hasExplicitUserConsent: true,
      includeCrop: true,
      includeLocation: true,
      includeGrowthStage: false,
      includeWeatherSummary: false,
      excludePersonalIdentifiers: true,
    },
    {
      crop: 'Cotton',
      location: 'Warangal',
      growthStage: 'Boll formation',
      weatherSummary: 'Dry spell 5 days',
      personalIdentifiersOrPolicyIds: 'AADHAAR-1234',
    },
    'Bollworm scouting advice query'
  );
  assert.equal(consented.consentGranted, true);
  assert.deepEqual(consented.includedUserFields, ['crop', 'location']);
  assert.ok(consented.excludedFields.includes('personalIdentifiersOrPolicyIds'));
  assert.ok(consented.excludedFields.includes('growthStage'));
  assert.ok(consented.callPrepResult.briefText.includes('Cotton'));
  assert.ok(consented.callPrepResult.briefText.includes('Warangal'));
  assert.equal(consented.callPrepResult.briefText.includes('Boll formation'), false);
  assert.equal(consented.callPrepResult.briefText.includes('AADHAAR-1234'), false);
});
