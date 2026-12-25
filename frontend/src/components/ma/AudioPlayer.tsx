/* Audio player: play/pause, seek, 10s replay and playback speed. */
import { useEffect, useRef, useState } from "react";
import { useLang } from "../../i18n/context";
import { Icon } from "./icons";

const SPEEDS = [1, 0.75, 1.25];
const clock = (s: number) => (Number.isFinite(s) ? `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}` : "–:––");

export function AudioPlayer({ src, label }: { src: string; label: string }) {
  const { t } = useLang();
  const audio = useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = useState(false);
  const [time, setTime] = useState(0);
  const [duration, setDuration] = useState(NaN);
  const [speed, setSpeed] = useState(0);
  const [failed, setFailed] = useState(false);

  useEffect(() => { setPlaying(false); setTime(0); setDuration(NaN); setFailed(false); }, [src]);
  useEffect(() => { if (audio.current) audio.current.playbackRate = SPEEDS[speed]; }, [speed, src]);

  const toggle = () => {
    const a = audio.current;
    if (!a) return;
    if (a.paused) { a.playbackRate = SPEEDS[speed]; void a.play().catch(() => setFailed(true)); } else a.pause();
  };
  const known = Number.isFinite(duration) && duration > 0;

  return (
    <div className="m-player" role="group" aria-label={label}>
      <audio ref={audio} src={src} preload="metadata"
        onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} onEnded={() => setPlaying(false)}
        onTimeUpdate={(e) => setTime(e.currentTarget.currentTime)}
        onDurationChange={(e) => setDuration(e.currentTarget.duration)}
        onError={() => setFailed(true)} />
      <button type="button" className="m-play" onClick={toggle} aria-label={playing ? t("pause") : t("play_audio")}>
        <Icon name={playing ? "pause" : "play"} />
      </button>
      <div className="m-grow">
        <input type="range" aria-label={t("seek")} min={0} max={known ? duration : 1} step={0.1} value={known ? Math.min(time, duration) : 0} disabled={!known}
          onChange={(e) => { const v = Number(e.target.value); setTime(v); if (audio.current) audio.current.currentTime = v; }} />
        <div className="m-row-flex m-between m-muted m-num">
          <span>{clock(time)}</span>
          <span>{failed ? t("no_audio") : clock(duration)}</span>
        </div>
      </div>
      <button type="button" className="m-iconbtn" onClick={() => { if (audio.current) audio.current.currentTime = Math.max(0, audio.current.currentTime - 10); }} aria-label={t("back_10s")}>
        <Icon name="replay" size={19} />
      </button>
      <button type="button" className="m-chip m-num" onClick={() => setSpeed((s) => (s + 1) % SPEEDS.length)} aria-label={`${t("playback_speed")}: ${SPEEDS[speed]}×`}>
        {SPEEDS[speed]}×
      </button>
    </div>
  );
}
