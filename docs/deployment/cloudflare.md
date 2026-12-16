# Cloudflare (optional)

**Not required.** Render (`*.onrender.com`) and Vercel (`*.vercel.app`) already serve valid HTTPS, and Telegram Mini Apps accept those URLs.
Use Cloudflare only if you want a custom domain. Nothing here has been applied. Do not change DNS without the domain owner's approval.

## Custom domain (example names only)
| Record | Type | Target | Proxy |
|---|---|---|---|
| `app.example.com` | CNAME | the value Vercel shows under Project → Domains | **DNS only** (grey cloud) — Vercel's recommendation |
| `api.example.com` | CNAME | `english-bot-api.onrender.com` | DNS only, or proxied with SSL/TLS **Full (strict)** |

1. Add the domain to Cloudflare and switch nameservers at the registrar. Wait until the zone shows **Active**.
2. Add the domain in **Vercel** (Project → Settings → Domains) and **Render** (Service → Settings → Custom Domains) **first**. Then create the records they show.
3. When proxying, set SSL/TLS mode to **Full (strict)**. "Flexible" breaks HTTPS to Render and Vercel.
4. After it works, update:
   - `MINIAPP_URL` on Render
   - the @BotFather Mini App URL
   - the rewrite destinations in `frontend/vercel.json` (if the API gets a custom domain)
   - `PUBLIC_BASE_URL`

## Security rules
- **Do not cache** `/api/*`. It is authenticated, per-user data. Add a Cache Rule "bypass cache" for `api.example.com/*` when proxied.
- If you add WAF or bot-fight rules, make sure Vercel's rewrite traffic to the API (server-to-server) is not challenged, or the Mini App breaks.
- Telegram webhooks are not used (polling). If webhook mode is enabled later, do not challenge `POST /telegram/webhook`. It is protected by `X-Telegram-Bot-Api-Secret-Token`.

## Not recommended
- **R2:** only needed if uploaded media must outgrow one Render disk. Not required today.
- **Workers:** the Python bot, scheduler and API are long-running processes and do not fit Cloudflare Workers.
