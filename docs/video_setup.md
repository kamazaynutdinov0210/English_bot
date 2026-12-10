# Video setup (VideoProvider)

Lessons provider-agnostic; `VideoAsset` per lesson; one `VideoProvider`-shaped output. Providers:

| provider | use | notes |
|---|---|---|
| `none` | transcript-only lesson | still quiz + completion; no embedded video |
| `direct` | mp4/webm (+optional `hls_url`) | your **licensed**/original media on CDN/local `/media`; `<video>`; `<track>` captions; not verified across all Telegram WebViews |
| `hls` | adaptive HLS | provider/CDN; native HLS + fallback; quality depends on provider; not self-built for MVP |
| `youtube` | YouTube | **official YouTube IFrame Player API**; `youtube-nocookie` embed; only embed if `embed_allowed`; **external-link fallback**; **no downloading/re-hosting**; respect owner |

## Embedding note (from requirements)

Main scenario = play **inside** Mini App. External open is fallback. **Check provider terms + owner restrictions + region**; don't bypass. Compare current pricing/limits/CDN/subtitles/analytics/protection before choosing managed hosting; costs only from verified sources; **not hard-locked**. (No verified commercial pricing asserted here.)

## Captions/transcript

`subtitles_json.tracks[]` (`lang`,`label`,`vtt_url`/`content`), `transcript`; optional external `<track>`. Caption languages if available.

## Progress (technical, not attention)

`VideoProgress`: last/max position, `watched_ratio`, playback events, resume; `watch_condition_met = watched_ratio >= min_watch_ratio`. **Cannot prove attention.** Completion = watch condition **+** quiz if `require_quiz_pass`. `min_watch_ratio` per lesson. No repeat-blocking.

## Admin

set provider, id/url/HLS, poster, duration, embed flag, captions/transcript, license; **secure upload** (mime/size, no SSRF); publish. 

## Player UX

responsive, play/pause/seek/volume/fullscreen (if platform), captions, loading/error, resume, retry; **fallback** external + transcript-only path. **Not verified on real Android/iOS/Desktop Telegram** here (no live client/token) — documented Not-run.
