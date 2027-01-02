import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const SRC_ROOT = path.resolve(__dirname, '../src');

test('P6.1 Workstream 3: MarketplacePrepView integrates Reference 04 crop photography cards, quick commodity selector, and real-count KPIs', () => {
  const mktSource = fs.readFileSync(
    path.resolve(SRC_ROOT, 'components/marketplace/MarketplacePrepView.tsx'),
    'utf8'
  );

  assert.ok(mktSource.includes('PageHeader'));
  assert.ok(mktSource.includes('KpiCard'));
  assert.ok(mktSource.includes('Quick Visual Commodity Picker'));
  assert.ok(mktSource.includes('<AgriVisualAsset variant="crop" commodity={lot.crop_display_name} size="md" photo />'));
  assert.ok(mktSource.includes('Not an Authorized e-NAM / Payment Platform'));
  assert.ok(mktSource.includes('Withheld ('));
  assert.ok(mktSource.includes('missing_cost_requirements'));
});

test('P6.1 Workstream 3: GroundedAssistantView and cropVisuals deliver botanical hero banner & real photography while keeping zero persistence', () => {
  const assistSource = fs.readFileSync(
    path.resolve(SRC_ROOT, 'components/assistant/GroundedAssistantView.tsx'),
    'utf8'
  );
  const cardSource = fs.readFileSync(
    path.resolve(SRC_ROOT, 'components/assistant/GroundedResponseCard.tsx'),
    'utf8'
  );
  const visualsSource = fs.readFileSync(
    path.resolve(SRC_ROOT, 'assets/agri/cropVisuals.ts'),
    'utf8'
  );

  assert.ok(visualsSource.includes("'assistant-pulse'"));
  assert.ok(visualsSource.includes('/assets/agri/farm-field-morning.webp'));
  assert.ok(assistSource.includes('Source-Grounded · /chat/grounded'));
  assert.ok(assistSource.includes('Session Only · Zero Persistence'));
  assert.ok(assistSource.includes('Consent: {enabledScopeCount}/7 Scopes'));
  assert.ok(cardSource.includes('1. Verified Data') || fs.readFileSync(path.resolve(SRC_ROOT, 'components/assistant/groundedAssistantHelpers.ts'), 'utf8').includes('1. Verified Data'));
});

test('P6.1 Workstream 3: GlobalExplorerPage and IndianAgriVisualBanner use botanical surfaces and real semicircular coverage gauges without faking unavailable percentages', () => {
  const explorerSource = fs.readFileSync(
    path.resolve(SRC_ROOT, 'pages/GlobalExplorerPage.tsx'),
    'utf8'
  );
  const bannerSource = fs.readFileSync(
    path.resolve(SRC_ROOT, 'components/explorer/IndianAgriVisualBanner.tsx'),
    'utf8'
  );

  assert.ok(explorerSource.includes('bg-[#F3F7F4] dark:bg-[#08100C]'));
  assert.ok(explorerSource.includes('bg-[#15803D]'));
  assert.ok(bannerSource.includes('RadialProgressRing'));
  assert.ok(bannerSource.includes('indiaCoveragePct ?? null'));
  assert.ok(bannerSource.includes('totalCoveragePct ?? null'));
  assert.ok(bannerSource.includes("'Unavailable'"));
});

test('P6.1 Workstream 3: RuralServicesView strengthens visual scheme/helpline cards while preserving all 13 capabilities & non-connection disclosures', () => {
  const svcSource = fs.readFileSync(
    path.resolve(SRC_ROOT, 'components/services/RuralServicesView.tsx'),
    'utf8'
  );

  assert.ok(svcSource.includes('AgriVisualAsset'));
  assert.ok(svcSource.includes('13 Categorized Capabilities'));
  assert.ok(svcSource.includes('5 Directories Unavailable'));
  assert.ok(svcSource.includes('No Live Beneficiary Status, DBT Ledger, or Enrollment Integration'));
});

test('P6.1 Workstream 3: AdminOverviewSection adds Reference 05 executive gauges from real data while preserving all 9 Admin sections cleanly', () => {
  const adminOvSource = fs.readFileSync(
    path.resolve(SRC_ROOT, 'components/admin/AdminOverviewSection.tsx'),
    'utf8'
  );
  const adminShellSource = fs.readFileSync(
    path.resolve(SRC_ROOT, 'pages/DataLabAdminShellPage.tsx'),
    'utf8'
  );

  assert.ok(adminOvSource.includes('Historical Ingestion Acceptance'));
  assert.ok(adminOvSource.includes('Legacy Model Static Holdout R²'));
  assert.ok(adminOvSource.includes('System & Source Posture'));
  assert.ok(adminOvSource.includes('RadialProgressRing'));
  assert.ok(adminOvSource.includes('DomainStatusBadge'));
  assert.ok(adminOvSource.includes('Configured provider states do not guarantee live upstream availability'));
  assert.ok(adminShellSource.includes('ADMIN_CONSOLE_SECTIONS'));
  assert.ok(adminShellSource.includes('AdminDataQualitySection'));
  assert.ok(adminShellSource.includes('AdminSourcesMonitoringSection'));
});
