/* Video player: provider-agnostic. Direct HTML5 + official YouTube IFrame API.
   Tracks TECHNICAL playback progress (not attention). Resume + captions. */

import { useEffect, useRef, useState, type MutableRefObject } from "react";
import { useLang } from "../i18n/context";
import { haptic } from "../telegram/webapp";
import { Icon } from "./ma/icons";

export interface VideoSource {
  provider: string;
  embed_url?: string | null;
  direct_url?: string | null;
  hls_url?: string | null;
  external_url?: string | null;
  poster_url?: string | null;
  embed_allowed?: boolean;
  captions?: { lang?: string; label?: string; vtt_url?: string | null; content?: string }[] | null;
  duration_seconds?: number | null;
  note?: string | null;
}

interface Props {
  source: VideoSource;
  startAt?: number;
  onProgress?: (p: { position_sec: number; duration_sec: number; watched_ratio: number }) => void;
  fallbackLabel?: string;
  /** Lets the page jump to the moment a question is about. */
  seekRef?: MutableRefObject<((seconds: number) => void) | null>;
}

const SPEEDS = [0.75, 1, 1.25, 1.5];

declare global { interface Window { YT?: any; onYouTubeIframeAPIReady?: () => void; } }

let ytApiPromise: Promise<void> | null = null;
function loadYouTubeApi(): Promise<void> {
  if (ytApiPromise) return ytApiPromise;
  ytApiPromise = new Promise((resolve) => {
    if (window.YT && window.YT.Player) return resolve();
    const tag = document.createElement("script");
    tag.src = "https://www.youtube.com/iframe_api";
    window.onYouTubeIframeAPIReady = () => resolve();
    document.head.appendChild(tag);
  });
  return ytApiPromise;
}

export function VideoPlayer({ source, startAt = 0, onProgress, fallbackLabel, seekRef }: Props) {
  const { t } = useLang();
  const [speed, setSpeed] = useState(1);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const ytRef = useRef<HTMLDivElement | null>(null);
  const playerRef = useRef<any>(null);
  const [error, setError] = useState<string | null>(null);
  const provider = source.provider;
  const maxWatched = useRef(0);

  // ---- direct / hls HTML5 video
  useEffect(() => {
    if (provider !== "direct" && provider !== "hls" && provider !== "none") return;
    const v = videoRef.current;
    if (!v) return;
    const onTime = () => {
      const dur = v.duration || source.duration_seconds || 0;
      const pos = v.currentTime || 0;
      maxWatched.current = Math.max(maxWatched.current, pos);
      onProgress?.({ position_sec: pos, duration_sec: dur, watched_ratio: dur ? Math.min(1, maxWatched.current / dur) : 0 });
    };
    const onErr = () => setError("Video failed to load. You can open it externally or read the transcript.");
    v.addEventListener("timeupdate", onTime);
    v.addEventListener("ended", onTime);
    v.addEventListener("error", onErr);
    v.addEventListener("loadedmetadata", () => { if (startAt) { try { v.currentTime = startAt; } catch { /* ignore */ } } });
    return () => { v.removeEventListener("timeupdate", onTime); v.removeEventListener("ended", onTime); v.removeEventListener("error", onErr); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [provider, source.direct_url, source.hls_url]);

  // ---- YouTube IFrame API
  useEffect(() => {
    if (provider !== "youtube" || !source.embed_allowed) return;
    let cancelled = false;
    loadYouTubeApi().then(() => {
      if (cancelled || !ytRef.current || !window.YT) return;
      const videoId = extractYtId(source.embed_url ?? "");
      playerRef.current = new window.YT.Player(ytRef.current, {
        videoId,
        playerVars: { rel: 0, modestbranding: 1, start: Math.floor(startAt), playsinline: 1 },
        events: {
          onStateChange: (e: any) => {
            const p = playerRef.current;
            if (!p) return;
            const dur = p.getDuration?.() || source.duration_seconds || 0;
            const pos = p.getCurrentTime?.() || 0;
            maxWatched.current = Math.max(maxWatched.current, pos);
            onProgress?.({ position_sec: pos, duration_sec: dur, watched_ratio: dur ? Math.min(1, maxWatched.current / dur) : 0 });
            if (e.data === 0) haptic("success"); // ended
          },
          onError: () => setError("YouTube video can't be embedded. Open it externally."),
        },
      });
    }).catch(() => setError("YouTube player failed to load."));
    return () => { cancelled = true; try { playerRef.current?.destroy?.(); } catch { /* ignore */ } };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [provider, source.embed_url, source.embed_allowed]);

  const external = source.external_url || source.direct_url || source.embed_url;

  function seek(seconds: number) {
    if (provider === "youtube") { playerRef.current?.seekTo?.(seconds, true); playerRef.current?.playVideo?.(); return; }
    const v = videoRef.current;
    if (!v) return;
    v.currentTime = Math.max(0, seconds);
    void v.play().catch(() => {});
    v.scrollIntoView({ behavior: "smooth", block: "center" });
  }
  if (seekRef) seekRef.current = seek;

  function changeSpeed(next: number) {
    setSpeed(next);
    if (videoRef.current) videoRef.current.playbackRate = next;
    playerRef.current?.setPlaybackRate?.(next);
  }

  const controls = (
    <div className="m-row-flex m-wrap m-speeds" role="group" aria-label={t("playback_speed")}>
      <button type="button" className="m-chip" aria-label={t("back_10s")} onClick={() => seek((provider === "youtube" ? playerRef.current?.getCurrentTime?.() ?? 0 : videoRef.current?.currentTime ?? 0) - 10)}>
        <Icon name="replay" size={16} />10
      </button>
      {SPEEDS.map((s) => <button type="button" key={s} className="m-chip m-num" aria-pressed={speed === s} onClick={() => changeSpeed(s)}>{s}×</button>)}
    </div>
  );

  if (provider === "none") return null;

  if (provider === "youtube") {
    if (!source.embed_allowed) {
      return <Fallback external={external} label={fallbackLabel} note={source.note} />;
    }
    return (
      <div className="m-stack m-stack--tight">
        <div className="video-frame" data-testid="video-youtube">
          <div ref={ytRef} />
        </div>
        {controls}
        {error && <Fallback external={external} label={fallbackLabel} note={error} />}
      </div>
    );
  }

  // direct / hls
  const tracks = source.captions ?? [];
  return (
    <div className="m-stack m-stack--tight">
    <div className="video-frame" data-testid="video-direct">
      <video ref={videoRef} controls playsInline preload="metadata" poster={source.poster_url ?? undefined} crossOrigin="anonymous">
        {source.direct_url && <source src={source.direct_url} />}
        {source.hls_url && <source src={source.hls_url} type="application/x-mpegURL" />}
        {tracks.map((tr, i) => (
          tr.vtt_url ? <track key={i} kind="subtitles" srcLang={tr.lang ?? "en"} label={tr.label ?? tr.lang ?? "captions"} src={tr.vtt_url} /> : null
        ))}
        {/* inline VTT content as data URL */}
        {tracks.map((tr, i) => (tr.content ? <track key={`c${i}`} kind="subtitles" srcLang={tr.lang ?? "en"} label={tr.label ?? tr.lang ?? "captions"} src={"data:text/vtt;charset=utf-8," + encodeURIComponent(tr.content)} /> : null))}
      </video>
    </div>
    {controls}
    {error && <Fallback external={external} label={fallbackLabel} note={error} />}
    </div>
  );
}

function Fallback({ external, label, note }: { external?: string | null; label?: string; note?: string | null }) {
  return (
    <div className="m-note m-note--warn m-stack m-stack--tight">
      <p>{note ?? "Video can't be embedded here."}</p>
      {external && <a className="m-btn m-btn--sm" href={external} target="_blank" rel="noopener noreferrer">{label ?? "Open video"}</a>}
    </div>
  );
}

function extractYtId(embedUrl: string): string {
  const m = embedUrl.match(/embed\/([A-Za-z0-9_-]{11})/);
  return m ? m[1] : "";
}
