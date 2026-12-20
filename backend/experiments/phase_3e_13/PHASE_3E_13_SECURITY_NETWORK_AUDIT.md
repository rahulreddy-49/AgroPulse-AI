# AgroPulse-AI — Phase 3E.13 Security, HTTPS & Network Control Audit

**Phase:** 3E.13 — Staging Deployment Preparation & Controlled Infrastructure Validation  
**Baseline Commit:** `c0e2a99f76308a419345f9ef651d6575ac97ad8f`  
**Network Verification Scope:** Application security verified live; reverse proxy & TLS verified via configuration audit only (`PUBLIC_DNS_MODIFIED = FALSE`, no external domain/IP provisioned).

---

## 1. Network Topology & Reverse Proxy Design ([nginx-spa.conf.template](file:///c:/AgroPulseAI/AgroPulse-AI/deploy/nginx-spa.conf.template))

```text
Internet Browser (HTTPS :443 ONLY)
        │
        ▼
  Nginx TLS 1.2/1.3 Reverse Proxy (HSTS, CSP, X-Frame-Options DENY, nosniff)
   ├── /                     ──▶ /var/www/agropulse/dist/index.html (SPA fallback)
   ├── /assets/*             ──▶ Immutable static bundles (Cache-Control: public, max-age=1y)
   ├── /\.(?!well-known), *.db, *.env, *.bak  ──▶ 404 DENY ALL
   └── /api/* , /health*     ──▶ proxy_pass http://127.0.0.1:8000 (loopback ONLY; port 8000 firewalled)
```

---

## 2. Security & Access Control Checklist

| Security Control | Implementation & Verification | Status |
| :--- | :--- | :---: |
| **No Direct Public Backend Exposure** | [agropulse-backend.service.template](file:///c:/AgroPulseAI/AgroPulse-AI/deploy/agropulse-backend.service.template) binds Uvicorn strictly to `127.0.0.1:8000` (`Host` firewall blocks external `:8000`). | **READY (Template)** |
| **HTTP -> HTTPS Enforcement** | Port `80` redirects `301` to `https://$host$request_uri`; `443` enforces `TLSv1.2`/`TLSv1.3` + `Strict-Transport-Security`. | **READY (Template — Needs Domain & Certbot)** |
| **Security Response Headers** | `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, and `Content-Security-Policy` configured in Nginx template. | **READY (Template)** |
| **Explicit CORS Allowlist** | Verified live in staging Uvicorn: allowlisted origin returned `200` + exact origin header; untrusted origin returned `400` with `null` `Access-Control-Allow-Origin`. Wildcard `*` rejected. | **VERIFIED LIVE** |
| **Admin Endpoint Auth (`/upload`)** | Missing key -> `401`; wrong key -> `403`; placeholder/short `ADMIN_API_KEY` blocks strict startup; HMAC constant-time comparison (`hmac.compare_digest`). | **VERIFIED LIVE** |
| **Debug / Docs Suppression** | Verified live under `ENV=staging`, `ENABLE_API_DOCS=false`: `/docs`, `/redoc`, `/openapi.json` all return `404`. No `--reload` debug mode in systemd unit. | **VERIFIED LIVE** |
| **Health Endpoint Information Hygiene** | Verified live: `GET /health` & `/health/ready` report boolean states and exception type name ONLY (`database_error`), never filesystem paths or secrets. | **VERIFIED LIVE** |
| **Frontend Bundle Secret & URL Hygiene** | Vite production build (`frontend/dist`) contains **zero** `localhost:8000`, API tokens, or source-map secrets (`LOC_HITS=0`), and fails closed if `VITE_API_URL` is invalid (`apiConfig.ts`). | **VERIFIED IN BUILD** |
