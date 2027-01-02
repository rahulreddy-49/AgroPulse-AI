# AgroPulse-AI Original Visual Asset System (`frontend/src/assets/agri/` & `frontend/public/assets/agri/`)

All visual illustrations, vector emblems, and generated editorial photographs are **100% original AgroPulse-AI vector assets and generated editorial photographs** designed specifically for the platform's Light and Dark `--ap-*` token system.

## 1. Original Vector Asset Inventory (`cropVisuals.ts`)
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

## 2. Original Generated Editorial Photography (`frontend/public/assets/agri/*.webp`)
| WebP Asset | Dimensions & Size | Intended Placement | Constraints Verified |
| :--- | :--- | :--- | :--- |
| `/assets/agri/hero-farm-aerial.webp` | `1344×756` (WebP) | Landing Page editorial hero & BotanicalFieldHero | Zero text, zero logos, zero watermarks, original Indian terraced paddy landscape |
| `/assets/agri/farm-field-morning.webp` | `1200×675` (WebP) | Secondary field panorama & overview hero cards | Zero text, zero logos, warm morning maize/cereal row daylight photo |
| `/assets/agri/crop-wheat-grain.webp` | `640×640` (WebP) | Cereals & Grains showcase cards & fallback (`grain`/`pulse`) | Illustrative crop photography only; never implies verified field/CV detection |
| `/assets/agri/crop-turmeric-spice.webp` | `640×640` (WebP) | Spices & Condiments showcase cards (`spice`) | Zero text/labels; clean natural-light turmeric harvest macro |
| `/assets/agri/crop-tomato-produce.webp` | `640×640` (WebP) | Vegetables & Produce showcase cards (`produce`/`horticulture`) | Zero text/labels; glossy vine tomato & red onion macro |
| `/assets/agri/crop-cotton-fiber.webp` | `640×640` (WebP) | Fiber & Cotton showcase cards (`fiber`) | Zero text/labels; sunlit open white cotton bolls close-up |

## 3. Design & Provenance Guardrails
- Zero third-party scraped photos or trademarked UI badges (`Helios`, `Ez.Farm`, `Aura`, `Validio`, `Farmering`, `GROEW`, `AgriAI`, `Emura`) are included anywhere.
- Visual assets never embed synthetic prices, yields, weather temperatures, or fake verification percentages; all quantitative indicators come strictly from live components/props.
- Fallback behavior: Unknown commodity strings gracefully map to `grain` via `resolveCropCategory()`, unknown scene IDs resolve to `farm-panorama`, and `<img onError>` degrades gracefully to the matching `--ap-*` vector SVG scene or emblem.
