# Deploying the Mini App on Vercel

`frontend/` is a real Vite + React + TypeScript SPA (the Telegram Mini App), so Vercel is suitable.
Only the static frontend goes on Vercel. **The bot, scheduler and API stay on Render**: never run Telegram polling in Vercel Functions.

The app requests `/api`, `/media` and `/seed-assets` **on its own origin**. `frontend/vercel.json` rewrites those paths to the Render API, so the browser never calls Render directly: no CORS setup, and no code change.

## Steps

1. Deploy Render first and note the API host, e.g. `english-bot-api.onrender.com`.
2. In `frontend/vercel.json`, replace `REPLACE-WITH-RENDER-API-HOST.onrender.com` (3 places) with that host. Commit.
3. https://vercel.com/dashboard → **Add New → Project** → import `kamazaynutdinov0210/English_bot`.
4. **Root Directory:** `frontend`. The framework should be detected as **Vite**; `vercel.json` sets install `npm ci`, build `npm run build` and output `dist`.
5. **Environment variables:** none needed. Never add a bot token or API key: `VITE_*` values are compiled into public JavaScript.
6. Deploy a **Preview**. Open `https://<preview>.vercel.app/api/courses`: it must return **JSON** from Render (401 is fine without a session), not the HTML of `index.html`.
7. Promote to **Production**, then:
   - set Render's `MINIAPP_URL` (API, bot and scheduler) to the production Vercel URL and redeploy them
   - in @BotFather → your bot → **Bot Settings → Menu Button / Configure Mini App**, set the same URL

## Verify
- Open the Mini App **from Telegram**. It needs Telegram's `initData`, so a plain browser will show the not-in-Telegram state.
- Onboarding loads; vocabulary images load from `/seed-assets/...`; an API call returns 200.
- Reload on a deep route: the SPA fallback serves `index.html`, not a 404.

## Alternative
A Render **Static Site** with the same three rewrite rules (plus `/* → /index.html`) works just as well and keeps everything in one dashboard. Use one or the other, not both.
