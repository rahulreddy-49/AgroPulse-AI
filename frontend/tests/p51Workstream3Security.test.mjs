import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const SRC_ROOT = path.resolve(__dirname, '../src');

test('P5.1 Workstream 3: AdminOperationalMetricsSection and types surface Redis fallback status honestly', () => {
  const typesSrc = fs.readFileSync(path.resolve(SRC_ROOT, 'types/admin.ts'), 'utf8');
  const metricsSrc = fs.readFileSync(
    path.resolve(SRC_ROOT, 'components/admin/AdminOperationalMetricsSection.tsx'),
    'utf8'
  );

  assert.ok(typesSrc.includes('fallback_active?: boolean'));
  assert.ok(typesSrc.includes('fallback_count?: number'));
  assert.ok(metricsSrc.includes('isFallbackActive'));
  assert.ok(metricsSrc.includes('Degraded Fallback'));
});
