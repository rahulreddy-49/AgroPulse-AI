export type CropVisualCategory =
  | 'grain'
  | 'spice'
  | 'produce'
  | 'pulse'
  | 'fiber'
  | 'horticulture';

export type AgriSceneId =
  | 'farm-panorama'
  | 'mandi-market'
  | 'weather-sky'
  | 'soil-parcels'
  | 'geo-atlas'
  | 'assistant-pulse';

export interface CropCategoryMeta {
  id: CropVisualCategory;
  label: string;
  cssColorVar: string;
  softBgVar: string;
  examples: string;
  photoSrc: string;
  photoAlt: string;
}

export interface AgriSceneMeta {
  id: AgriSceneId;
  title: string;
  subtitle: string;
  accentHex: string;
  secondaryHex: string;
  photoSrc?: string;
  photoAlt?: string;
}

export const CROP_CATEGORY_META: Record<CropVisualCategory, CropCategoryMeta> = {
  grain: {
    id: 'grain',
    label: 'Cereals & Grains',
    cssColorVar: 'var(--ap-crop-grain)',
    softBgVar: 'var(--ap-accent-gold-soft)',
    examples: 'Wheat, Paddy, Maize, Bajra',
    photoSrc: '/assets/agri/crop-wheat-grain.webp',
    photoAlt: 'Sunlit golden wheat heads representing cereals and grains',
  },
  spice: {
    id: 'spice',
    label: 'Spices & Condiments',
    cssColorVar: 'var(--ap-crop-spice)',
    softBgVar: 'var(--ap-accent-orange-soft)',
    examples: 'Turmeric, Chilli, Coriander, Cumin',
    photoSrc: '/assets/agri/crop-turmeric-spice.webp',
    photoAlt: 'Fresh harvested golden-orange turmeric rhizomes with green leaves',
  },
  produce: {
    id: 'produce',
    label: 'Vegetables & Produce',
    cssColorVar: 'var(--ap-crop-produce)',
    softBgVar: 'var(--ap-accent-coral-soft)',
    examples: 'Onion, Tomato, Potato, Garlic',
    photoSrc: '/assets/agri/crop-tomato-produce.webp',
    photoAlt: 'Vine-ripened red tomatoes and purple-red Indian onions',
  },
  pulse: {
    id: 'pulse',
    label: 'Pulses & Oilseeds',
    cssColorVar: 'var(--ap-crop-pulse)',
    softBgVar: 'var(--ap-accent-teal-soft)',
    examples: 'Soyabean, Chana, Mustard, Tur',
    photoSrc: '/assets/agri/farm-field-morning.webp',
    photoAlt: 'Healthy green cultivated crop rows in warm morning sunlight',
  },
  fiber: {
    id: 'fiber',
    label: 'Fiber & Industrial',
    cssColorVar: 'var(--ap-crop-fiber)',
    softBgVar: 'var(--ap-accent-blue-soft)',
    examples: 'Cotton, Groundnut, Sugarcane, Jute',
    photoSrc: '/assets/agri/crop-cotton-fiber.webp',
    photoAlt: 'Open pure-white cotton bolls on green stems in golden sunlight',
  },
  horticulture: {
    id: 'horticulture',
    label: 'Fruits & Orchards',
    cssColorVar: 'var(--ap-crop-horticulture)',
    softBgVar: 'var(--ap-accent-violet-soft)',
    examples: 'Mango, Banana, Apple, Pomegranate',
    photoSrc: '/assets/agri/hero-farm-aerial.webp',
    photoAlt: 'Lush terraced green agricultural farmland in morning light',
  },
};

export const AGRI_SCENE_META: Record<AgriSceneId, AgriSceneMeta> = {
  'farm-panorama': {
    id: 'farm-panorama',
    title: 'Cultivated Field Panorama',
    subtitle: 'Farm Operations & Crop Overview',
    accentHex: '#15803d',
    secondaryHex: '#10b981',
    photoSrc: '/assets/agri/hero-farm-aerial.webp',
    photoAlt: 'Aerial view of terraced emerald agricultural fields in morning sunlight',
  },
  'mandi-market': {
    id: 'mandi-market',
    title: 'Mandi Trade & Price Corridor',
    subtitle: 'Observed Spot & Benchmark Telemetry',
    accentHex: '#b45309',
    secondaryHex: '#15803d',
    photoSrc: '/assets/agri/crop-wheat-grain.webp',
    photoAlt: 'Sunlit golden wheat heads representing wholesale agricultural grain markets',
  },
  'weather-sky': {
    id: 'weather-sky',
    title: 'Agro-Meteorology Canopy',
    subtitle: 'Forecasts & Gridded Climatology',
    accentHex: '#0284c7',
    secondaryHex: '#38bdf8',
    photoSrc: '/assets/agri/farm-field-morning.webp',
    photoAlt: 'Open green farmland rows beneath bright early-morning sky',
  },
  'soil-parcels': {
    id: 'soil-parcels',
    title: 'Field Parcels & Soil Geometry',
    subtitle: 'Nutrient & Moisture Diagnostics',
    accentHex: '#15803d',
    secondaryHex: '#ca8a04',
    photoSrc: '/assets/agri/farm-field-morning.webp',
    photoAlt: 'Neat irrigated agricultural field rows extending toward the horizon',
  },
  'geo-atlas': {
    id: 'geo-atlas',
    title: 'Geospatial Corridor Atlas',
    subtitle: 'Verified Markets, LGD & Coverage',
    accentHex: '#15803d',
    secondaryHex: '#0284c7',
    photoSrc: '/assets/agri/hero-farm-aerial.webp',
    photoAlt: 'Terraced agricultural regions viewed from above in morning light',
  },
  'assistant-pulse': {
    id: 'assistant-pulse',
    title: 'Grounded Agronomy Signal',
    subtitle: 'Evidence-Anchored Advisory Copilot',
    accentHex: '#15803d',
    secondaryHex: '#0284c7',
    photoSrc: '/assets/agri/farm-field-morning.webp',
    photoAlt: 'Green cultivated agricultural rows in clear morning light',
  },
};

const CATEGORY_KEYWORDS: Array<{ category: CropVisualCategory; terms: string[] }> = [
  {
    category: 'spice',
    terms: ['turmeric', 'chilli', 'pepper', 'ginger', 'cardamom', 'cumin', 'coriander', 'jeera'],
  },
  {
    category: 'produce',
    terms: ['onion', 'tomato', 'potato', 'garlic', 'brinjal', 'cabbage', 'cauliflower', 'okra'],
  },
  {
    category: 'pulse',
    terms: ['soyabean', 'soybean', 'gram', 'chana', 'dal', 'lentil', 'moong', 'urad', 'mustard'],
  },
  {
    category: 'fiber',
    terms: ['cotton', 'kapas', 'groundnut', 'sugarcane', 'jute', 'castor'],
  },
  {
    category: 'horticulture',
    terms: ['mango', 'banana', 'apple', 'grape', 'pomegranate', 'orange', 'papaya', 'coconut'],
  },
  {
    category: 'grain',
    terms: ['wheat', 'rice', 'paddy', 'maize', 'corn', 'bajra', 'jowar', 'barley', 'ragi'],
  },
];

export function resolveCropCategory(commodityName?: string | null): CropVisualCategory {
  const normalized = (commodityName ?? '').trim().toLowerCase();
  if (!normalized) return 'grain';
  for (const entry of CATEGORY_KEYWORDS) {
    if (entry.terms.some((term) => normalized.includes(term))) {
      return entry.category;
    }
  }
  return 'grain';
}

export function getCropCategoryMeta(category?: string | null): CropCategoryMeta {
  if (category && category in CROP_CATEGORY_META) {
    return CROP_CATEGORY_META[category as CropVisualCategory];
  }
  return CROP_CATEGORY_META.grain;
}

export function getAgriSceneMeta(scene?: string | null): AgriSceneMeta {
  if (scene && scene in AGRI_SCENE_META) {
    return AGRI_SCENE_META[scene as AgriSceneId];
  }
  return AGRI_SCENE_META['farm-panorama'];
}
