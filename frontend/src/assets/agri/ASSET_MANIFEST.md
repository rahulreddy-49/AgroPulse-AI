# AgroPulse-AI Original Visual Asset System (`frontend/src/assets/agri/`)

All visual illustrations and crop emblems in this directory are **100% original AgroPulse-AI vector assets** designed specifically for the platform's Light and Dark `--ap-*` token system.

## 1. Asset Inventory & Ownership
| File / Symbol | Variant | Domain Role | Attribution & Usage Policy |
| :--- | :--- | :--- | :--- |
| `cropVisuals.ts` (`grain`) | Vector Emblem | Cereals, Wheat, Paddy/Rice, Maize | Original AgroPulse vector artwork; clean crisp contrast in Light & Dark modes |
| `cropVisuals.ts` (`spice`) | Vector Emblem | Turmeric, Red Chilli, Black Pepper, Ginger | Original AgroPulse vector artwork; no copyrighted third-party images |
| `cropVisuals.ts` (`produce`) | Vector Emblem | Onion, Tomato, Potato, Fresh Vegetables | Original AgroPulse vector artwork; zero baked-in synthetic numbers |
| `cropVisuals.ts` (`pulse`) | Vector Emblem | Soyabean, Chana, Bengal Gram, Tur Dal | Original AgroPulse vector artwork; semantic category accent |
| `cropVisuals.ts` (`fiber`) | Vector Emblem | Cotton, Groundnut, Oilseeds | Original AgroPulse vector artwork; semantic category accent |
| `cropVisuals.ts` (`horticulture`) | Vector Emblem | Mango, Banana, Apple, Orchards | Original AgroPulse vector artwork; semantic category accent |
| `cropVisuals.ts` (`farm-panorama`) | Scene Illustration | Dashboard & Workspace hero headers | Original layered field & sky SVG scene (`--ap-*` aligned) |
| `cropVisuals.ts` (`mandi-market`) | Scene Illustration | Market Intelligence & Compare headers | Original mandi canopy & price curve motif |
| `cropVisuals.ts` (`weather-sky`) | Scene Illustration | Weather & Climate hero banners | Original agro-meteorology sky & rain arc motif |
| `cropVisuals.ts` (`soil-parcels`) | Scene Illustration | Crop, Soil & Agronomy preview banners | Original terraced crop parcel & moisture motif |
| `cropVisuals.ts` (`geo-atlas`) | Scene Illustration | Global Explorer & Coverage banners | Original geodesic latitude/pin boundary motif |
| `cropVisuals.ts` (`assistant-pulse`) | Scene Illustration | AI Strategy Assistant & Advice cards | Original grounded agronomy pulse motif |

## 2. Design & Provenance Guardrails
- Zero third-party scraped photos or trademarked UI badges (`Helios`, `Ez.Farm`, `Aura`, `Validio`, `Farmering`, `GROEW`, `AgriAI`) are included anywhere in this directory.
- Visual assets never embed synthetic prices, yields, weather temperatures, or fake verification percentages; all quantitative indicators come strictly from live components/props.
- Fallback behavior: Unknown commodity strings gracefully map to `grain` via `resolveCropCategory()`, and unknown scene IDs resolve to `farm-panorama`.
