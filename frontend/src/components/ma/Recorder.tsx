/* Microphone recorder with timer and live waveform. Audio stays in memory until the student sends it. */
import { useEffect, useRef, useState } from "react";
import { useLang } from "../../i18n/context";
import { haptic } from "../../telegram/webapp";
import { Icon } from "./icons";

const MAX_SECONDS = 300;

export function Recorder({ hintSeconds, onRecorded, onError }: { hintSeconds: number; onRecorded: (blob: Blob) => void; onError: (msg: string) => void }) {
  const { t } = useLang();
  const [recording, setRecording] = useState(false);
  const [starting, setStarting] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const canvas = useRef<HTMLCanvasElement>(null);
  const cleanup = useRef<(() => void) | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const alive = useRef(true);

  // leaving the screen must release the microphone and discard the take
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
      if (recorder.current && recorder.current.state !== "inactive") recorder.current.stop();
      cleanup.current?.();
    };
  }, []);

  function meter(stream: MediaStream): () => void {
    let frame = 0;
    let ctx: AudioContext | null = null;
    try {
      ctx = new AudioContext();
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 256;
      ctx.createMediaStreamSource(stream).connect(analyser);
      const data = new Uint8Array(analyser.fftSize);
      const levels: number[] = [];
      let last = 0;
      const draw = (now: number) => {
        frame = requestAnimationFrame(draw);
        const el = canvas.current;
        const g = el?.getContext("2d");
        if (!el || !g || now - last < 60) return;
        last = now;
        analyser.getByteTimeDomainData(data);
        let sum = 0;
        for (const v of data) sum += ((v - 128) / 128) ** 2;
        levels.push(Math.min(1, Math.sqrt(sum / data.length) * 3.5));
        const dpr = window.devicePixelRatio || 1;
        const w = el.clientWidth, h = el.clientHeight;
        if (el.width !== w * dpr) { el.width = w * dpr; el.height = h * dpr; }
        g.setTransform(dpr, 0, 0, dpr, 0, 0);
        g.clearRect(0, 0, w, h);
        const bars = Math.floor(w / 6);
        while (levels.length > bars) levels.shift();
        g.fillStyle = "#45d8ff";
        levels.forEach((v, i) => {
          const bh = Math.max(3, v * h);
          g.fillRect((bars - levels.length + i) * 6, (h - bh) / 2, 3, bh);
        });
      };
      frame = requestAnimationFrame(draw);
    } catch { /* waveform is optional; recording still works */ }
    return () => { cancelAnimationFrame(frame); void ctx?.close().catch(() => {}); };
  }

  async function start() {
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") { onError(t("speaking_unsupported")); return; }
    setStarting(true);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!alive.current) { stream.getTracks().forEach((x) => x.stop()); return; }
      const mr = new MediaRecorder(stream);
      const chunks: BlobPart[] = [];
      const stopMeter = meter(stream);
      const startedAt = Date.now();
      const tick = window.setInterval(() => {
        const s = Math.floor((Date.now() - startedAt) / 1000);
        setSeconds(s);
        if (s >= MAX_SECONDS) stop();
      }, 250);
      cleanup.current = () => {
        cleanup.current = null;
        window.clearInterval(tick);
        stopMeter();
        stream.getTracks().forEach((x) => x.stop());
      };
      mr.ondataavailable = (e) => { if (e.data.size) chunks.push(e.data); };
      mr.onstop = () => {
        cleanup.current?.();
        if (alive.current) { setRecording(false); onRecorded(new Blob(chunks, { type: mr.mimeType || "audio/webm" })); }
      };
      recorder.current = mr;
      mr.start();
      setSeconds(0);
      setRecording(true);
      haptic("light");
    } catch {
      onError(t("speaking_microphone_denied"));
    } finally { setStarting(false); }
  }

  function stop() {
    if (recorder.current && recorder.current.state !== "inactive") recorder.current.stop();
    haptic("light");
  }

  const mm = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;

  return (
    <div className="m-panel m-recorder">
      <p className="m-timer" role="timer">{mm}</p>
      <canvas ref={canvas} className="m-wave" aria-hidden="true" style={{ visibility: recording ? "visible" : "hidden" }} />
      <button type="button" className={"m-mic" + (recording ? " is-live" : "")} disabled={starting} onClick={recording ? stop : start}
        aria-label={recording ? t("speaking_stop") : t("speaking_record")}>
        <Icon name={recording ? "stop" : "mic"} size={34} />
      </button>
      <p className="m-sub" role="status">
        {recording ? (seconds >= hintSeconds ? t("target_reached") : t("speaking_recording")) : t("speaking_record")}
      </p>
    </div>
  );
}
