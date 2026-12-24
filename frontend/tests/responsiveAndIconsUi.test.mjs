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

function buildReactMock() {
  const reactMock = {
    default: null,
    createElement: (type, props, ...children) => ({ type, props: props || {}, children }),
    Fragment: 'Fragment',
    useState: (initial) => [initial, () => {}],
    useEffect: () => {},
    useCallback: (fn) => fn,
    useMemo: (fn) => fn(),
  };
  reactMock.default = reactMock;
  return reactMock;
}

test('resolveWeatherIconKind maps exact WMO codes and uses explicit fallback without temperature inference', async () => {
  const mod = await compileTsModule('src/utils/weatherIcons.tsx', (id) => {
    if (id === 'react') return buildReactMock();
    if (id === 'lucide-react') return new Proxy({}, { get: (_, n) => n });
    return {};
  });

  const { resolveWeatherIconKind, WeatherConditionIcon } = mod;

  assert.equal(resolveWeatherIconKind({ weatherCode: 0 }), 'sun');
  assert.equal(resolveWeatherIconKind({ weatherCode: 1 }), 'sun-medium');
  assert.equal(resolveWeatherIconKind({ weatherCode: 2 }), 'cloud-sun');
  assert.equal(resolveWeatherIconKind({ weatherCode: 3 }), 'cloud');
  assert.equal(resolveWeatherIconKind({ weatherCode: 45 }), 'cloud-fog');
  assert.equal(resolveWeatherIconKind({ weatherCode: 48 }), 'cloud-fog');
  assert.equal(resolveWeatherIconKind({ weatherCode: 61 }), 'cloud-rain');
  assert.equal(resolveWeatherIconKind({ weatherCode: 80 }), 'cloud-rain');
  assert.equal(resolveWeatherIconKind({ weatherCode: 73 }), 'cloud-snow');
  assert.equal(resolveWeatherIconKind({ weatherCode: 95 }), 'cloud-lightning');
  assert.equal(resolveWeatherIconKind({ weatherCode: 99 }), 'cloud-lightning');

  // Unknown codes must resolve to explicit fallback ('cloud')
  assert.equal(resolveWeatherIconKind({ weatherCode: 999 }), 'cloud');
  assert.equal(resolveWeatherIconKind({ weatherCode: null, condition: '', conditionIcon: '' }), 'cloud');
  assert.equal(resolveWeatherIconKind({ weatherCode: undefined, condition: 'Unknown Condition' }), 'cloud');

  // Condition text & fallback icon codes work cleanly
  assert.equal(resolveWeatherIconKind({ condition: 'Clear Sky' }), 'sun');
  assert.equal(resolveWeatherIconKind({ condition: 'Light Drizzle' }), 'cloud-rain');
  assert.equal(resolveWeatherIconKind({ conditionIcon: '11d' }), 'cloud-lightning');

  // Vector icon component renders locally with data-weather-icon & zero <img> URLs
  const iconTree = JSON.stringify(WeatherConditionIcon({ weatherCode: 61, condition: 'Light Rain' }));
  assert.ok(iconTree.includes('"data-weather-icon":"cloud-rain"'));
  assert.ok(iconTree.includes('CloudRain'));
  assert.equal(iconTree.includes('<img'), false);
});

test('WeatherPanel removes external weather images and renders WeatherStat with responsive non-overlapping regions', async () => {
  const weatherPanelSrc = fs.readFileSync(path.resolve('src/components/WeatherPanel.tsx'), 'utf8');
  assert.equal(weatherPanelSrc.includes('openweathermap.org'), false, 'External openweathermap URL must be removed');
  assert.equal(weatherPanelSrc.includes('flaticon.com'), false, 'External flaticon fallback URL must be removed');
  assert.ok(weatherPanelSrc.includes('@container'), 'WeatherPanel must use CSS container queries for narrow columns');
  assert.ok(weatherPanelSrc.includes('@[500px]:flex-row'));
  assert.ok(weatherPanelSrc.includes('@[260px]:grid-cols-2'));

  const provMod = await compileTsModule('src/utils/provenance.ts');
  const iconsMod = await compileTsModule('src/utils/weatherIcons.tsx', (id) => {
    if (id === 'react') return buildReactMock();
    if (id === 'lucide-react') return new Proxy({}, { get: (_, n) => n });
    return {};
  });

  const panelMod = await compileTsModule('src/components/WeatherPanel.tsx', (id) => {
    if (id === 'react') return buildReactMock();
    if (id === 'react-router-dom') return { useLocation: () => ({ search: '' }) };
    if (id === 'framer-motion') return { motion: new Proxy({}, { get: (_, t) => t }) };
    if (id === 'lucide-react') return new Proxy({}, { get: (_, n) => n });
    if (id === '../utils/provenance') return provMod;
    if (id === '../utils/weatherIcons') return iconsMod;
    if (id === './WeatherGraphs') return () => null;
    if (id === '../api/service') {
      return {
        getWeather: async () => ({}),
        getAdvice: async () => ({}),
        fetchWeatherHistory: async () => ({}),
      };
    }
    if (id === '../services/demoService') {
      return { getDemoWeatherData: () => ({}), getDemoAdvice: () => ({}) };
    }
    return {};
  });

  const statTree = JSON.stringify(
    panelMod.WeatherStat({
      icon: 'RainIcon',
      label: 'Cumulative 24h Precipitation Depth',
      value: '124.85 mm/day (Excessive Runoff Alert)',
      color: 'text-sky-600 dark:text-sky-400',
    })
  );
  assert.ok(statTree.includes('min-w-0'));
  assert.ok(statTree.includes('shrink-0'));
  assert.ok(statTree.includes('break-words'));
  assert.ok(statTree.includes('Cumulative 24h Precipitation Depth'));
  assert.ok(statTree.includes('124.85 mm/day (Excessive Runoff Alert)'));

  const nullStatTree = JSON.stringify(
    panelMod.WeatherStat({
      icon: 'TempIcon',
      label: 'UV Index',
      value: null,
      color: 'text-orange-600 dark:text-orange-400',
    })
  );
  assert.ok(nullStatTree.includes('N/A'));
  assert.ok(nullStatTree.includes('dark:text-white'));
});
