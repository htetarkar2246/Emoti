"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import ThemeSwitcher from "@/components/theme/ThemeSwitcher";
import { useTheme } from "@/components/theme/useTheme";
import { apiBase, bearerHeaders, controlHmacSecret, wsBase } from "@/lib/api";
import { authenticatedFetch, fetchMe, logoutToLogin } from "@/lib/authClient";
import { signControlPacket } from "@/lib/hmac";
import CameraToolkit from "@/components/CameraToolkit";
import { DEFAULT_THEME, normalizeTheme, ThemeName } from "@/lib/theme";
import { captureFrameDataUrl, startWebcam, stopWebcam } from "@/lib/webcamEmbedding";
import {
  buildThemeConfig,
  DEFAULT_THEME_CONFIG,
  fetchDashboardThemeConfig,
  saveDashboardThemeConfig,
} from "@/lib/themePreference";
import {
  CameraCapabilities,
  fetchCameraCapabilities,
  fetchSnapshotBlob,
  fetchStreamSourceInfo,
  runCameraMove as sendCameraMove,
  runCameraZoom as sendCameraZoom,
} from "@/lib/ipcam";

type DashboardConfig = {
  layout: Record<string, unknown>;
  theme: string;
  widgets: Record<string, boolean>;
};

const defaultConfig: DashboardConfig = DEFAULT_THEME_CONFIG;
const LOCAL_EMOTION_POLL_MS = 350;

type LocalEmotionStatus = "camera_off" | "ready" | "detecting" | "detected" | "no_face" | "backend_unavailable" | "error";

type LocalEmotionResponse = {
  status: "ok" | "no_face" | "error";
  emotion: "angry" | "surprised" | "happy" | "sad" | "neutral" | null;
  confidence: number | null;
  raw_emotions?: Record<string, number> | null;
  latency_ms: number;
};

export default function DashboardPage() {
  const router = useRouter();
  const { theme, setUserTheme, resetToGuestTheme } = useTheme();
  const [username, setUsername] = useState("");
  const [isAdmin, setIsAdmin] = useState(false);
  const [config, setConfig] = useState<DashboardConfig>(defaultConfig);
  const [wsState, setWsState] = useState("disconnected");
  const [wsReconnectAttempt, setWsReconnectAttempt] = useState(0);
  const [message, setMessage] = useState("Ready");
  const [streamEnabled, setStreamEnabled] = useState(true);
  const [streamState, setStreamState] = useState<"loading" | "live" | "reconnecting">("loading");
  const [streamNonce, setStreamNonce] = useState(0);
  const [cameraCaps, setCameraCaps] = useState<CameraCapabilities>({
    snapshot: true,
    move: false,
    zoom_in: false,
    zoom_out: false,
    zoom_set: false,
  });
  const [cameraActionBusy, setCameraActionBusy] = useState(false);
  const [streamFps, setStreamFps] = useState<number | null>(null);
  const [streamLatencyMs, setStreamLatencyMs] = useState<number | null>(null);
  const [hasStreamFrame, setHasStreamFrame] = useState(false);
  const [virtualPanX, setVirtualPanX] = useState(0);
  const [virtualPanY, setVirtualPanY] = useState(0);
  const [virtualZoom, setVirtualZoom] = useState(1);
  const [streamReconnectAttempt, setStreamReconnectAttempt] = useState(0);
  const [mixedContentIssue, setMixedContentIssue] = useState(false);
  const [audioNonce, setAudioNonce] = useState(0);
  const [audioPlaying, setAudioPlaying] = useState(false);
  const [incomingAudioAvailable, setIncomingAudioAvailable] = useState(false);
  const [audioMuted, setAudioMuted] = useState(false);
  const [audioVolume, setAudioVolume] = useState(0.8);
  const [audioReady, setAudioReady] = useState(false);
  const [audioConnection, setAudioConnection] = useState<"connecting" | "connected" | "unavailable">("unavailable");
  const [audioState, setAudioState] = useState<"loading" | "live" | "error" | "unavailable">("unavailable");
  const [audioReconnectAttempt, setAudioReconnectAttempt] = useState(0);
  const [talkState, setTalkState] = useState<"idle" | "recording" | "sending" | "error">("idle");
  const [talkInputGain, setTalkInputGain] = useState(1);
  const [talkSupported, setTalkSupported] = useState(true);
  const [telemetry, setTelemetry] = useState<Record<string, unknown>>({});
  const [localCamOn, setLocalCamOn] = useState(false);
  const [localEmotionStatus, setLocalEmotionStatus] = useState<LocalEmotionStatus>("camera_off");
  const [localEmotionLabel, setLocalEmotionLabel] = useState<LocalEmotionResponse["emotion"]>(null);
  const [localEmotionConfidence, setLocalEmotionConfidence] = useState<number | null>(null);
  const [localEmotionLatencyMs, setLocalEmotionLatencyMs] = useState<number | null>(null);
  const [localEmotionUpdatedAt, setLocalEmotionUpdatedAt] = useState<number | null>(null);
  const [security, setSecurity] = useState("token:unknown");
  const [session, setSession] = useState<{ id: number; token: string } | null>(null);
  const [themeSaving, setThemeSaving] = useState(false);
  const seqRef = useRef(0);
  const themeSaveSeqRef = useRef(0);
  const wsRef = useRef<WebSocket | null>(null);
  const streamStageRef = useRef<HTMLDivElement | null>(null);
  const streamImageRef = useRef<HTMLImageElement | null>(null);
  const localVideoRef = useRef<HTMLVideoElement | null>(null);
  const localStreamRef = useRef<MediaStream | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const talkMicStreamRef = useRef<MediaStream | null>(null);
  const talkSendingRef = useRef(false);
  const talkEnabledRef = useRef(false);
  const talkAudioContextRef = useRef<AudioContext | null>(null);
  const talkGainNodeRef = useRef<GainNode | null>(null);
  const talkSourceNodeRef = useRef<MediaStreamAudioSourceNode | null>(null);
  const talkScriptProcessorRef = useRef<ScriptProcessorNode | null>(null);
  const talkPcmChunksRef = useRef<Float32Array[]>([]);
  const talkFlushTimerRef = useRef<number | null>(null);
  const localEmotionTimerRef = useRef<number | null>(null);
  const localEmotionAbortRef = useRef<AbortController | null>(null);
  const localEmotionInFlightRef = useRef(false);

  const streamUrl = useMemo(() => `${apiBase()}/stream/robot`, []);
  const audioUrl = useMemo(() => `${apiBase()}/stream/robot-audio`, []);
  const audioPercent = Math.round(audioVolume * 100);
  const talkInputPercent = Math.round(talkInputGain * 100);
  const talkActive = talkState === "recording" || talkState === "sending";
  const zoomSafe = Math.max(1, virtualZoom);
  const panXNorm = Math.max(-100, Math.min(100, virtualPanX));
  const panYNorm = Math.max(-100, Math.min(100, virtualPanY));
  const panActive = Math.abs(panXNorm) > 0 || Math.abs(panYNorm) > 0;
  // Ensure virtual pan has actual crop room on both axes when user pans at zoom=1.
  const effectiveZoom = panActive ? Math.max(zoomSafe, 1.12) : zoomSafe;
  const maxPanPct = ((effectiveZoom - 1) / 2) * 100;
  const panXPct = (panXNorm / 100) * maxPanPct;
  const panYPct = (panYNorm / 100) * maxPanPct;
  const showEmotion = config.widgets.emotion !== false;
  const showStreamPlaceholder = !streamEnabled || streamState !== "live";
  const showDashboardMessage =
    !message.toLowerCase().includes("play() request was interrupted") &&
    !message.toLowerCase().includes("play request was interrupted");
  const canCaptureScreenshot = streamEnabled && (cameraCaps.snapshot || hasStreamFrame);
  const localEmotionConfidencePercent = localEmotionConfidence === null ? null : Math.round(localEmotionConfidence * 100);
  const formattedLocalEmotionLabel = localEmotionLabel ? `${localEmotionLabel.charAt(0).toUpperCase()}${localEmotionLabel.slice(1)}` : null;
  const localEmotionTitle = (() => {
    switch (localEmotionStatus) {
      case "camera_off":
        return "Camera off";
      case "ready":
        return "Ready";
      case "detecting":
        return formattedLocalEmotionLabel || "Emotion";
      case "no_face":
        return "No face";
      case "backend_unavailable":
        return "Backend unavailable";
      case "error":
        return "Analysis error";
      default:
        return formattedLocalEmotionLabel || "Detected";
    }
  })();
  const localEmotionNote = (() => {
    switch (localEmotionStatus) {
      case "camera_off":
        return "Turn on the local camera to start DeepFace analysis.";
      case "ready":
        return "Camera is ready. The detector will begin analyzing frames automatically.";
      case "detecting":
        return "";
      case "no_face":
        return "No face detected in the current frame.";
      case "backend_unavailable":
        return "DeepFace is unavailable on the backend right now.";
      case "error":
        return "Emotion analysis failed for the latest frame.";
      default:
        return "";
    }
  })();
  const streamSrc = useMemo(() => {
    const params = new URLSearchParams();
    if (streamNonce) params.set("v", String(streamNonce));
    const query = params.toString();
    return query ? `${streamUrl}?${query}` : streamUrl;
  }, [streamUrl, streamNonce]);
  const audioSrc = useMemo(() => {
    const params = new URLSearchParams();
    if (streamNonce) params.set("v", String(streamNonce));
    if (audioNonce) params.set("a", String(audioNonce));
    const query = params.toString();
    return query ? `${audioUrl}?${query}` : audioUrl;
  }, [audioUrl, streamNonce, audioNonce]);

  useEffect(() => {
    async function init() {
      const me = await fetchMe();
      if (!me) {
        logoutToLogin();
        return;
      }
      setUsername(me.username);
      setIsAdmin(Boolean(me.is_admin));
      const cfg = await fetchDashboardThemeConfig();
      if (cfg) {
        const savedTheme = normalizeTheme(cfg.theme);
        setUserTheme(savedTheme);
        setConfig({
          layout: cfg.layout || {},
          widgets: cfg.widgets || defaultConfig.widgets,
          theme: savedTheme,
        });
      }
      try {
        const caps = await fetchCameraCapabilities();
        setCameraCaps(caps);
      } catch {
        setCameraCaps((prev) => ({ ...prev, move: false, zoom_in: false, zoom_out: false, zoom_set: false }));
        setMessage((prev) => (prev === "Ready" ? "Camera capability probe failed. Stream tools will use frame-based fallback." : prev));
      }
      try {
        const source = await fetchStreamSourceInfo();
        const hasIncomingAudio = source.mode !== "usb" && Boolean(source.audio_url?.trim());
        setIncomingAudioAvailable(hasIncomingAudio);
        setAudioConnection(hasIncomingAudio ? "connecting" : "unavailable");
        setAudioState(hasIncomingAudio ? "loading" : "unavailable");
      } catch {
        setIncomingAudioAvailable(false);
        setAudioConnection("unavailable");
        setAudioState("unavailable");
      }
      const controlRes = await fetch(`${apiBase()}/control/session/start`, {
        method: "POST",
        headers: { ...bearerHeaders() }
      });
      if (!controlRes.ok) {
        setMessage("Connected, but control session is unavailable.");
        return;
      }
      const control = await controlRes.json();
      setSession({ id: control.session_id, token: control.control_token });
      setWsReconnectAttempt(0);
      setSecurity(`token:active ttl=${control.ttl_seconds}s`);
      setMessage("Dashboard online");
    }
    init().catch(() => setMessage("Unable to initialize dashboard"));
  }, [router, setUserTheme]);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const api = apiBase();
    setMixedContentIssue(window.location.protocol === "https:" && api.startsWith("http://"));
  }, []);

  useEffect(() => {
    if (!streamEnabled) {
      setHasStreamFrame(false);
    }
  }, [streamEnabled, streamNonce]);

  useEffect(() => {
    if (!session) return;
    let reconnectTimer: number | null = null;
    setWsState("connecting");
    const ws = new WebSocket(`${wsBase()}/control/live`);
    wsRef.current = ws;
    ws.onopen = () => {
      setWsState("connected");
      ws.send(JSON.stringify({ session_id: session.id, control_token: session.token }));
    };
    ws.onmessage = (event) => {
      const msg = JSON.parse(event.data);
      if (msg.type === "ack") {
        setTelemetry(msg.telemetry || {});
        setSecurity("ws:ok");
      }
      if (msg.type === "reject") {
        setSecurity(`reject:${msg.reason}`);
      }
      if (msg.type === "error") {
        setSecurity(`error:${msg.detail || "unknown"}`);
      }
    };
    ws.onerror = () => setWsState("error");
    ws.onclose = () => {
      wsRef.current = null;
      setWsState("closed");
      reconnectTimer = window.setTimeout(() => {
        setWsReconnectAttempt((value) => value + 1);
      }, Math.min(8000, 1000 + wsReconnectAttempt * 700));
    };
    return () => {
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
      ws.close();
    };
  }, [session, wsReconnectAttempt]);

  useEffect(() => {
    const supported =
      typeof window !== "undefined" &&
      Boolean(navigator.mediaDevices?.getUserMedia);
    setTalkSupported(supported);
  }, []);

  useEffect(() => {
    return () => {
      if (localEmotionTimerRef.current !== null) window.clearTimeout(localEmotionTimerRef.current);
      localEmotionAbortRef.current?.abort();
      stopTalkback();
      stopWebcam(localStreamRef.current, localVideoRef.current);
      localStreamRef.current = null;
      if (talkAudioContextRef.current) {
        talkAudioContextRef.current.close().catch(() => undefined);
        talkAudioContextRef.current = null;
      }
    };
  }, []);

  async function handleToggleLocalCam() {
    if (localCamOn) {
      if (localEmotionTimerRef.current !== null) window.clearTimeout(localEmotionTimerRef.current);
      localEmotionAbortRef.current?.abort();
      stopWebcam(localStreamRef.current, localVideoRef.current);
      localStreamRef.current = null;
      setLocalCamOn(false);
      setLocalEmotionStatus("camera_off");
      setLocalEmotionLabel(null);
      setLocalEmotionConfidence(null);
      setLocalEmotionLatencyMs(null);
      setLocalEmotionUpdatedAt(null);
      return;
    }
    try {
      const video = localVideoRef.current;
      if (!video) {
        throw new Error("Local webcam view is unavailable");
      }
      const stream = await startWebcam(video);
      localStreamRef.current = stream;
      setLocalCamOn(true);
      setLocalEmotionStatus("ready");
    } catch {}
  }

  useEffect(() => {
    if (!localCamOn) {
      if (localEmotionTimerRef.current !== null) {
        window.clearTimeout(localEmotionTimerRef.current);
        localEmotionTimerRef.current = null;
      }
      localEmotionAbortRef.current?.abort();
      localEmotionAbortRef.current = null;
      localEmotionInFlightRef.current = false;
      return;
    }

    let cancelled = false;
    const scheduleNext = () => {
      if (cancelled) return;
      localEmotionTimerRef.current = window.setTimeout(runAnalysis, LOCAL_EMOTION_POLL_MS);
    };

    const runAnalysis = async () => {
      if (cancelled || !localCamOn || localEmotionInFlightRef.current) {
        scheduleNext();
        return;
      }
      const video = localVideoRef.current;
      if (!video || !video.videoWidth || !video.videoHeight) {
        scheduleNext();
        return;
      }

      localEmotionInFlightRef.current = true;
      if (localEmotionStatus === "ready" || localEmotionStatus === "camera_off") {
        setLocalEmotionStatus("detecting");
      }

      const controller = new AbortController();
      localEmotionAbortRef.current = controller;

      try {
        const payload = {
          image_base64: captureFrameDataUrl(video, "image/jpeg", 0.76),
          stream_key: "local-camera",
        };
        const res = await authenticatedFetch(`${apiBase()}/dashboard/emotion/analyze`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
          signal: controller.signal,
        });
        if (res.status === 401) {
          handleLogout();
          return;
        }
        const body = (await res.json().catch(() => ({}))) as Partial<LocalEmotionResponse> & { detail?: string };
        if (!res.ok) {
          setLocalEmotionStatus(res.status === 503 ? "backend_unavailable" : "error");
          setLocalEmotionLatencyMs(null);
          return;
        }
        if (body.status === "no_face") {
          setLocalEmotionStatus("no_face");
          setLocalEmotionLatencyMs(typeof body.latency_ms === "number" ? body.latency_ms : null);
          return;
        }
        if (body.status === "ok") {
          setLocalEmotionStatus("detected");
          setLocalEmotionLabel(body.emotion ?? null);
          setLocalEmotionConfidence(typeof body.confidence === "number" ? body.confidence : null);
          setLocalEmotionLatencyMs(typeof body.latency_ms === "number" ? body.latency_ms : null);
          setLocalEmotionUpdatedAt(Date.now());
          return;
        }
        setLocalEmotionStatus("error");
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setLocalEmotionStatus("backend_unavailable");
      } finally {
        localEmotionInFlightRef.current = false;
        if (!cancelled && localCamOn) {
          scheduleNext();
        }
      }
    };

    runAnalysis().catch(() => undefined);
    return () => {
      cancelled = true;
      if (localEmotionTimerRef.current !== null) {
        window.clearTimeout(localEmotionTimerRef.current);
        localEmotionTimerRef.current = null;
      }
      localEmotionAbortRef.current?.abort();
      localEmotionAbortRef.current = null;
      localEmotionInFlightRef.current = false;
    };
  }, [localCamOn]);

  useEffect(() => {
    if (!streamEnabled) return;
    if (streamState !== "reconnecting") return;
    const delay = Math.min(8000, 1000 + streamReconnectAttempt * 700);
    const id = window.setTimeout(() => {
      setStreamState("loading");
      setStreamNonce((n) => n + 1);
      setAudioNonce((n) => n + 1);
    }, delay);
    return () => window.clearTimeout(id);
  }, [streamState, streamEnabled, streamReconnectAttempt]);

  useEffect(() => {
    if (!streamEnabled || streamState !== "live") {
      setStreamFps(null);
      return;
    }
    const sampleCanvas = document.createElement("canvas");
    sampleCanvas.width = 32;
    sampleCanvas.height = 18;
    const ctx = sampleCanvas.getContext("2d", { willReadFrequently: true });
    if (!ctx) return;

    let lastHash = "";
    let changes = 0;
    let windowStart = performance.now();
    const id = window.setInterval(() => {
      const img = streamImageRef.current;
      if (!img || !img.naturalWidth || !img.naturalHeight) return;
      try {
        ctx.drawImage(img, 0, 0, sampleCanvas.width, sampleCanvas.height);
        const data = ctx.getImageData(0, 0, sampleCanvas.width, sampleCanvas.height).data;
        let hash = 0;
        for (let i = 0; i < data.length; i += 16) hash = (hash + data[i]) % 100000;
        const sig = String(hash);
        if (lastHash && sig !== lastHash) changes += 1;
        lastHash = sig;
        const now = performance.now();
        const elapsed = now - windowStart;
        if (elapsed >= 2000) {
          setStreamFps(Number((changes / (elapsed / 1000)).toFixed(1)));
          changes = 0;
          windowStart = now;
        }
      } catch {
        setStreamFps(null);
      }
    }, 250);

    return () => window.clearInterval(id);
  }, [streamEnabled, streamState, streamNonce]);

  useEffect(() => {
    if (!streamEnabled || !cameraCaps.snapshot || streamState !== "live") {
      setStreamLatencyMs(null);
      return;
    }
    let cancelled = false;
    const tick = async () => {
      const t0 = performance.now();
      try {
        await fetchSnapshotBlob();
        if (!cancelled) setStreamLatencyMs(Math.round(performance.now() - t0));
      } catch {
        if (!cancelled) setStreamLatencyMs(null);
      }
    };
    tick().catch(() => undefined);
    const id = window.setInterval(() => {
      tick().catch(() => undefined);
    }, 8000);
    return () => {
      cancelled = true;
      window.clearInterval(id);
    };
  }, [streamEnabled, cameraCaps.snapshot, streamNonce, streamState]);

  useEffect(() => {
    if (!audioRef.current) return;
    audioRef.current.volume = audioVolume;
  }, [audioVolume]);

  useEffect(() => {
    if (!audioRef.current) return;
    audioRef.current.muted = audioMuted;
  }, [audioMuted]);

  useEffect(() => {
    if (incomingAudioAvailable) return;
    const audio = audioRef.current;
    if (audio) {
      audio.pause();
      audio.removeAttribute("src");
      audio.load();
    }
    setAudioPlaying(false);
    setAudioReady(false);
    setAudioReconnectAttempt(0);
    setAudioConnection("unavailable");
    setAudioState("unavailable");
  }, [incomingAudioAvailable]);

  useEffect(() => {
    if (!talkGainNodeRef.current) return;
    talkGainNodeRef.current.gain.value = talkInputGain;
  }, [talkInputGain]);

  useEffect(() => {
    if (!streamEnabled || !incomingAudioAvailable) return;
    if (audioState !== "error") return;
    const delay = Math.min(8000, 1000 + audioReconnectAttempt * 700);
    const id = window.setTimeout(() => {
      setAudioConnection("connecting");
      setAudioState("loading");
      setAudioNonce((n) => n + 1);
      setAudioReconnectAttempt((n) => n + 1);
    }, delay);
    return () => window.clearTimeout(id);
  }, [audioState, streamEnabled, incomingAudioAvailable, audioReconnectAttempt]);

  async function saveConfig(next: DashboardConfig) {
    setConfig(next);
    return saveDashboardThemeConfig(next);
  }

  async function handleThemeChange(nextTheme: ThemeName) {
    const previousTheme = theme;
    if (nextTheme === previousTheme || themeSaving) return;

    const saveSeq = ++themeSaveSeqRef.current;
    const nextConfig: DashboardConfig = buildThemeConfig(config, nextTheme);
    setUserTheme(nextTheme);
    setConfig(nextConfig);
    setThemeSaving(true);
    setMessage("Saving theme...");

    try {
      await saveConfig(nextConfig);
      if (saveSeq !== themeSaveSeqRef.current) return;
      setMessage(`Theme saved: ${nextTheme}`);
    } catch {
      if (saveSeq !== themeSaveSeqRef.current) return;
      setUserTheme(previousTheme);
      setConfig((prev) => ({ ...prev, theme: previousTheme }));
      setMessage("Failed to save theme. Reverted to previous selection.");
    } finally {
      if (saveSeq === themeSaveSeqRef.current) {
        setThemeSaving(false);
      }
    }
  }

  async function sendCommand(cmd: string, payload: Record<string, unknown> = {}) {
    if (!wsRef.current || !session || wsRef.current.readyState !== WebSocket.OPEN) {
      setMessage("Control websocket is not connected");
      return;
    }
    seqRef.current += 1;
    const packet = {
      session_id: String(session.id),
      seq: seqRef.current,
      ts: Date.now(),
      cmd,
      payload,
    };
    try {
      const hmac = await signControlPacket(packet, controlHmacSecret());
      wsRef.current.send(JSON.stringify({ ...packet, hmac }));
    } catch {
      setMessage("Unable to sign control command");
      setSecurity("signing:failed");
    }
  }

  function handleLogout() {
    stopTalkback();
    stopWebcam(localStreamRef.current, localVideoRef.current);
    localStreamRef.current = null;
    setLocalCamOn(false);
    wsRef.current?.close();
    setSession(null);
    resetToGuestTheme();
    logoutToLogin();
  }

  function retryRobotStream() {
    setStreamState("loading");
    setStreamReconnectAttempt(0);
    setAudioReady(false);
    setAudioPlaying(false);
    setAudioConnection("connecting");
    setAudioState("loading");
    setAudioReconnectAttempt(0);
    setStreamNonce((n) => n + 1);
    setAudioNonce((n) => n + 1);
  }

  function toggleRobotStream() {
    if (streamEnabled) {
      setHasStreamFrame(false);
      setStreamEnabled(false);
      setStreamState("loading");
      setVirtualPanX(0);
      setVirtualPanY(0);
      setVirtualZoom(1);
      setAudioReconnectAttempt(0);
      return;
    }
    setHasStreamFrame(false);
    setStreamEnabled(true);
    setStreamState("loading");
    setStreamReconnectAttempt(0);
    setAudioReconnectAttempt(0);
  }

  function captureVisibleStreamBlob(): Promise<Blob> {
    const img = streamImageRef.current;
    if (!img || !img.naturalWidth || !img.naturalHeight) {
      throw new Error("Waiting for first video frame");
    }
    const canvas = document.createElement("canvas");
    canvas.width = img.naturalWidth;
    canvas.height = img.naturalHeight;
    const ctx = canvas.getContext("2d");
    if (!ctx) {
      throw new Error("Canvas is not available for screenshot capture");
    }
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
    return new Promise((resolve, reject) => {
      canvas.toBlob(
        (blob) => {
          if (!blob) {
            reject(new Error("Unable to generate screenshot"));
            return;
          }
          resolve(blob);
        },
        "image/jpeg",
        0.92
      );
    });
  }

  async function takeSnapshot() {
    if (!canCaptureScreenshot) {
      setMessage("Turn on robot video first");
      return;
    }
    try {
      let blob: Blob;
      try {
        blob = cameraCaps.snapshot ? await fetchSnapshotBlob() : await captureVisibleStreamBlob();
      } catch {
        if (!hasStreamFrame) {
          throw new Error("Waiting for first video frame");
        }
        blob = await captureVisibleStreamBlob();
        setMessage("Snapshot saved from visible stream frame");
      }
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `robot-snapshot-${Date.now()}.jpg`;
      a.click();
      URL.revokeObjectURL(url);
      setMessage((prev) => (prev === "Snapshot saved from visible stream frame" ? prev : "Snapshot saved"));
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Snapshot request failed");
    }
  }

  async function runCameraMove(x: number, y: number) {
    if (cameraActionBusy) return;
    if (!cameraCaps.move) {
      // Virtual PTZ fallback for non-PTZ cameras.
      // Keep virtual pan as normalized intent (-100..100); actual translate is clamped by zoom at render time.
      setVirtualPanX((v) => Math.max(-100, Math.min(100, x === 0 ? 0 : v + x)));
      setVirtualPanY((v) => Math.max(-100, Math.min(100, y === 0 ? 0 : v + y)));
      setMessage("Virtual camera move applied");
      return;
    }
    setCameraActionBusy(true);
    try {
      await sendCameraMove(x, y);
      setMessage(`Camera moved x=${x}, y=${y}`);
      retryRobotStream();
    } catch {
      setMessage("Camera move failed");
    } finally {
      setCameraActionBusy(false);
    }
  }

  async function runCameraZoom(action: "in" | "out" | "set", level?: number) {
    if (cameraActionBusy) return;
    if ((action === "in" || action === "out") && (!cameraCaps.zoom_in || !cameraCaps.zoom_out)) {
      setVirtualZoom((v) => {
        const next = action === "in" ? v + 0.08 : v - 0.08;
        return Math.max(1, Math.min(3, Number(next.toFixed(2))));
      });
      setMessage(`Virtual zoom ${action}`);
      return;
    }
    setCameraActionBusy(true);
    try {
      await sendCameraZoom(action, level);
      setMessage(action === "set" ? `Zoom set to ${level}` : `Zoom ${action}`);
      retryRobotStream();
    } catch {
      setMessage("Zoom command failed");
    } finally {
      setCameraActionBusy(false);
    }
  }

  function resetPtzView() {
    setVirtualPanX(0);
    setVirtualPanY(0);
    setVirtualZoom(1);
    runCameraMove(0, 0).catch(() => undefined);
  }

  function handleFullscreen() {
    const stage = streamStageRef.current;
    if (!stage) return;
    if (!document.fullscreenElement) {
      stage.requestFullscreen().catch(() => setMessage("Fullscreen is not available"));
      return;
    }
    document.exitFullscreen().catch(() => undefined);
  }

  async function startAudioPlayback() {
    const audio = audioRef.current;
    if (!audio || !incomingAudioAvailable) return;
    try {
      if (audio.readyState === 0) {
        audio.load();
      }
      await audio.play();
      setAudioPlaying(true);
      setAudioConnection("connected");
      setAudioState("live");
    } catch (error) {
      const blocked = error instanceof DOMException && error.name === "NotAllowedError";
      setAudioPlaying(false);
      setAudioConnection("connected");
      setAudioState(blocked ? "loading" : "error");
    }
  }

  function handleSpeakerToggle() {
    const nextMuted = !audioMuted;
    setAudioMuted(nextMuted);
    if (!nextMuted) {
      startAudioPlayback().catch(() => undefined);
    }
  }

  async function sendTalkChunk(blob: Blob) {
    const headers: Record<string, string> = {
      ...bearerHeaders(),
      "Content-Type": blob.type || "application/octet-stream",
    };
    const res = await fetch(`${apiBase()}/stream/robot-talk`, {
      method: "POST",
      headers,
      body: blob,
    });
    if (!res.ok) {
      let detail = "";
      try {
        detail = await res.text();
      } catch {
        detail = "";
      }
      setTalkState("error");
      setMessage(`Talkback failed (${res.status})${detail ? `: ${detail}` : ""}`);
      return;
    }
  }

  async function getTalkAudioContext(): Promise<AudioContext> {
    if (talkAudioContextRef.current) return talkAudioContextRef.current;
    const Ctx = window.AudioContext || (window as any).webkitAudioContext;
    if (!Ctx) {
      throw new Error("AudioContext is not supported");
    }
    const ctx = new Ctx();
    talkAudioContextRef.current = ctx;
    return ctx;
  }

  function encodeMonoWavPcm16(samples: Float32Array, sampleRate: number): Blob {
    const bytesPerSample = 2;
    const numChannels = 1;
    const blockAlign = numChannels * bytesPerSample;
    const byteRate = sampleRate * blockAlign;
    const dataSize = samples.length * bytesPerSample;
    const buffer = new ArrayBuffer(44 + dataSize);
    const view = new DataView(buffer);

    let offset = 0;
    const writeString = (value: string) => {
      for (let i = 0; i < value.length; i += 1) {
        view.setUint8(offset + i, value.charCodeAt(i));
      }
      offset += value.length;
    };

    writeString("RIFF");
    view.setUint32(offset, 36 + dataSize, true);
    offset += 4;
    writeString("WAVE");
    writeString("fmt ");
    view.setUint32(offset, 16, true);
    offset += 4;
    view.setUint16(offset, 1, true); // PCM
    offset += 2;
    view.setUint16(offset, numChannels, true);
    offset += 2;
    view.setUint32(offset, sampleRate, true);
    offset += 4;
    view.setUint32(offset, byteRate, true);
    offset += 4;
    view.setUint16(offset, blockAlign, true);
    offset += 2;
    view.setUint16(offset, 16, true);
    offset += 2;
    writeString("data");
    view.setUint32(offset, dataSize, true);
    offset += 4;

    for (let i = 0; i < samples.length; i += 1) {
      const s = Math.max(-1, Math.min(1, samples[i]));
      view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7fff, true);
      offset += 2;
    }

    return new Blob([buffer], { type: "audio/wav" });
  }

  function toMono(buffer: AudioBuffer): Float32Array {
    const length = buffer.length;
    if (buffer.numberOfChannels <= 1) {
      return buffer.getChannelData(0).slice();
    }
    const out = new Float32Array(length);
    for (let ch = 0; ch < buffer.numberOfChannels; ch += 1) {
      const data = buffer.getChannelData(ch);
      for (let i = 0; i < length; i += 1) {
        out[i] += data[i];
      }
    }
    const div = 1 / buffer.numberOfChannels;
    for (let i = 0; i < length; i += 1) {
      out[i] *= div;
    }
    return out;
  }

  function mergePcmChunks(chunks: Float32Array[]): Float32Array {
    let total = 0;
    for (const part of chunks) total += part.length;
    const merged = new Float32Array(total);
    let offset = 0;
    for (const part of chunks) {
      merged.set(part, offset);
      offset += part.length;
    }
    return merged;
  }

  function cleanupTalkbackAudioGraph() {
    if (talkScriptProcessorRef.current) {
      talkScriptProcessorRef.current.disconnect();
      talkScriptProcessorRef.current.onaudioprocess = null;
      talkScriptProcessorRef.current = null;
    }
    if (talkSourceNodeRef.current) {
      talkSourceNodeRef.current.disconnect();
      talkSourceNodeRef.current = null;
    }
    if (talkGainNodeRef.current) {
      talkGainNodeRef.current.disconnect();
      talkGainNodeRef.current = null;
    }
    if (talkFlushTimerRef.current !== null) {
      window.clearInterval(talkFlushTimerRef.current);
      talkFlushTimerRef.current = null;
    }
    talkPcmChunksRef.current = [];
    talkSendingRef.current = false;
  }

  async function startTalkback() {
    if (!talkSupported) {
      setMessage("Browser microphone upload is not supported.");
      return;
    }
    try {
      talkEnabledRef.current = true;
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!talkEnabledRef.current) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      talkMicStreamRef.current = stream;
      const ctx = await getTalkAudioContext();
      if (ctx.state === "suspended") {
        await ctx.resume().catch(() => undefined);
      }
      const source = ctx.createMediaStreamSource(stream);
      const gain = ctx.createGain();
      gain.gain.value = talkInputGain;
      source.connect(gain);
      const processor = ctx.createScriptProcessor(4096, 1, 1);
      gain.connect(processor);
      processor.connect(ctx.destination);
      talkSourceNodeRef.current = source;
      talkGainNodeRef.current = gain;
      talkScriptProcessorRef.current = processor;

      processor.onaudioprocess = (event) => {
        const input = event.inputBuffer.getChannelData(0);
        if (!input?.length) return;
        talkPcmChunksRef.current.push(input.slice());
      };

      talkFlushTimerRef.current = window.setInterval(() => {
        if (!talkEnabledRef.current) return;
        if (!talkPcmChunksRef.current.length) return;
        if (talkSendingRef.current) return;
        const merged = mergePcmChunks(talkPcmChunksRef.current);
        talkPcmChunksRef.current = [];
        const wav = encodeMonoWavPcm16(merged, ctx.sampleRate);
        talkSendingRef.current = true;
        setTalkState("sending");
        sendTalkChunk(wav)
          .catch(() => undefined)
          .finally(() => {
            talkSendingRef.current = false;
            if (!talkEnabledRef.current) return;
            setTalkState((prev) => (prev === "error" ? prev : "recording"));
          });
      }, 350);

      setTalkState("recording");
      setMessage("Talkback started.");
    } catch {
      talkEnabledRef.current = false;
      cleanupTalkbackAudioGraph();
      if (talkMicStreamRef.current) {
        talkMicStreamRef.current.getTracks().forEach((track) => track.stop());
        talkMicStreamRef.current = null;
      }
      setTalkState("error");
      setMessage("Unable to access microphone for talkback.");
    }
  }

  function stopTalkback() {
    talkEnabledRef.current = false;
    if (talkMicStreamRef.current) {
      talkMicStreamRef.current.getTracks().forEach((track) => track.stop());
      talkMicStreamRef.current = null;
    }
    cleanupTalkbackAudioGraph();
    setTalkState((prev) => (prev === "error" ? prev : "idle"));
  }

  function toggleTalkback() {
    if (talkState === "recording" || talkState === "sending") {
      stopTalkback();
      return;
    }
    startTalkback().catch(() => {
      setTalkState("error");
      setMessage("Unable to start talkback.");
    });
  }

  return (
    <main className="shell dashboard-shell">
      <section className="panel dashboard-hero">
        <div className="toolbar dashboard-hero-top">
          <h2 className="dashboard-title">Emoti Dashboard</h2>
          <ThemeSwitcher theme={theme} onChange={handleThemeChange} disabled={themeSaving} />
        </div>
        <div className="status-chips">
          <span className="status-chip">User: {username || "..."}</span>
          <span className={`status-chip ${isAdmin ? "good" : ""}`}>Role: {isAdmin ? "Admin" : "User"}</span>
          <span className={`status-chip ${wsState === "connected" ? "good" : "bad"}`}>WebSocket: {wsState}</span>
          <span className="status-chip">Theme: {theme}</span>
          <span className={`status-chip ${session ? "good" : "bad"}`}>Session: {session ? "active" : "none"}</span>
        </div>
        {showDashboardMessage && <p className="lead dashboard-hero-message">{message}</p>}
        <div className="dashboard-hero-actions-wrap">
          <div className="dashboard-hero-actions">
            {isAdmin && (
              <Link className="btn btn-ghost" href="/admin">
                Open Admin Dashboard
              </Link>
            )}
            <button className="btn btn-warn" type="button" onClick={handleLogout}>
              Logout
            </button>
          </div>
        </div>
      </section>

      <section className="grid two-col dashboard-cam-row">
        {config.widgets.stream !== false && (
          <div className="panel stream-panel">
            <div className="stream-topbar">
              <h3>Robot Camera Stream</h3>
              <button
                type="button"
                className={`audio-mute-toggle cam-toggle ${streamEnabled ? "" : "muted"}`}
                onClick={toggleRobotStream}
                aria-pressed={!streamEnabled}
                aria-label={streamEnabled ? "Turn video stream off" : "Turn video stream on"}
              >
                <span className="audio-mute-track">
                  <span className="audio-mute-knob" />
                </span>
                <span className="audio-mute-text">Camera</span>
                <span className={`audio-mute-state ${streamEnabled ? "live" : "muted"}`}>
                  {streamEnabled ? "LIVE" : "OFF"}
                </span>
              </button>
              <span className={`stream-badge ${streamEnabled && streamState === "live" ? "live" : "loading"}`}>
                {!streamEnabled ? "Off" : streamState === "live" ? "Live" : "Reconnecting..."}
              </span>
            </div>
            <div className="stream-workspace">
              <div className="stream-preview-col">
                <div ref={streamStageRef} className={`stream-stage ${showStreamPlaceholder ? "is-placeholder" : ""}`}>
                  {streamEnabled && (
                    <img
                      key={streamSrc}
                      ref={streamImageRef}
                      src={streamSrc}
                      alt="robot stream"
                      className="stream-media"
                      loading="eager"
                      referrerPolicy="no-referrer"
                      style={{
                        opacity: streamState === "live" ? 1 : 0,
                        objectPosition: "50% 50%",
                        transform: `translate3d(${panXPct}%, ${panYPct}%, 0) scale(${effectiveZoom})`,
                        transformOrigin: "50% 50%",
                      }}
                      onLoad={() => {
                        setHasStreamFrame(true);
                        setStreamState("live");
                        setStreamReconnectAttempt(0);
                      }}
                      onError={() => {
                        setHasStreamFrame(false);
                        setStreamState("reconnecting");
                        setStreamReconnectAttempt((n) => n + 1);
                      }}
                    />
                  )}
                  <div className="stream-frame-metrics" aria-label="Camera stream metrics">
                    <div className="stream-frame-metric" title="Frames per second">
                      <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                        <path
                          d="M5 6.5A2.5 2.5 0 0 1 7.5 4h9A2.5 2.5 0 0 1 19 6.5v11a2.5 2.5 0 0 1-2.5 2.5h-9A2.5 2.5 0 0 1 5 17.5v-11Z"
                          stroke="currentColor"
                          strokeWidth="1.7"
                          strokeLinejoin="round"
                        />
                        <path d="M8 9h8M8 12h5.5M8 15h3" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
                      </svg>
                      <span className="stream-frame-metric-label">FPS</span>
                      <span className="stream-frame-metric-value">{streamFps === null ? "--" : streamFps.toFixed(1)}</span>
                    </div>
                    <div className="stream-frame-metric" title="Stream latency">
                      <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                        <circle cx="12" cy="12" r="8" stroke="currentColor" strokeWidth="1.7" />
                        <path d="M12 7.6v4.8l3 1.8" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
                      </svg>
                      <span className="stream-frame-metric-label">Latency</span>
                      <span className="stream-frame-metric-value">{streamLatencyMs === null ? "--" : `${streamLatencyMs} ms`}</span>
                    </div>
                  </div>
                  <div className="stream-frame-actions" aria-label="Camera quick actions">
                    <button
                      type="button"
                      className="stream-frame-action"
                      onClick={takeSnapshot}
                      disabled={!canCaptureScreenshot}
                      aria-label={canCaptureScreenshot ? "Take screenshot" : "Wait for the robot stream before taking a screenshot"}
                      title={canCaptureScreenshot ? "Screenshot" : "Wait for the robot stream before taking a screenshot"}
                    >
                      <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                        <path
                          d="M4 8.5A2.5 2.5 0 0 1 6.5 6h2l1.1-1.3h4.8L15.5 6h2A2.5 2.5 0 0 1 20 8.5v8A2.5 2.5 0 0 1 17.5 19h-11A2.5 2.5 0 0 1 4 16.5v-8Z"
                          stroke="currentColor"
                          strokeWidth="1.7"
                          strokeLinecap="round"
                          strokeLinejoin="round"
                        />
                        <circle cx="12" cy="12.5" r="3.2" stroke="currentColor" strokeWidth="1.7" />
                      </svg>
                    </button>
                    <button
                      type="button"
                      className="stream-frame-action"
                      onClick={handleFullscreen}
                      disabled={!streamEnabled}
                      aria-label="Toggle fullscreen"
                      title="Fullscreen"
                    >
                      <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                        <path
                          d="M8 4H4v4M16 4h4v4M20 16v4h-4M4 16v4h4"
                          stroke="currentColor"
                          strokeWidth="1.8"
                          strokeLinecap="round"
                          strokeLinejoin="round"
                        />
                      </svg>
                    </button>
                  </div>
                  {showStreamPlaceholder && (
                    <div className="stream-overlay">
                      <div className="stream-empty">
                        <span className="stream-icon-wrap" aria-hidden="true">
                          <svg className="stream-icon stream-icon-muted" viewBox="0 0 24 24" fill="none">
                            <path
                              d="M3 8.5A2.5 2.5 0 0 1 5.5 6h8A2.5 2.5 0 0 1 16 8.5v7A2.5 2.5 0 0 1 13.5 18h-8A2.5 2.5 0 0 1 3 15.5v-7Z"
                              stroke="currentColor"
                              strokeWidth="1.7"
                              strokeLinecap="round"
                              strokeLinejoin="round"
                            />
                            <path
                              d="m16 10.2 4.3-2.4c.8-.4 1.7.2 1.7 1.1v6.2c0 .9-.9 1.5-1.7 1.1L16 13.8"
                              stroke="currentColor"
                              strokeWidth="1.7"
                              strokeLinecap="round"
                              strokeLinejoin="round"
                            />
                          </svg>
                        </span>
                      </div>
                    </div>
                  )}
                </div>
                <div className="stream-controls-wrap">
                  {mixedContentIssue && (
                    <p className="audio-hint mixed-content-hint">
                      Mixed-content issue detected: dashboard is HTTPS while API base is HTTP.
                    </p>
                  )}
                </div>
              </div>
              <div className="stream-control-col">
                <div className="stream-tool-section stream-tool-section-combined">
                  <div className="stream-tool-header">
                    <div>
                      <span className="audio-label">Stream Controls</span>
                      <p className="stream-tool-note">Camera framing and live audio stay together in one control surface.</p>
                    </div>
                  </div>
                  <div className="stream-tool-grid">
                    <div className="stream-tool-panel">
                      <CameraToolkit
                        capabilities={cameraCaps}
                        virtualPtz={!cameraCaps.move || (!cameraCaps.zoom_in && !cameraCaps.zoom_out)}
                        virtualPanX={virtualPanX}
                        virtualPanY={virtualPanY}
                        virtualZoom={virtualZoom}
                        busy={cameraActionBusy}
                        streamEnabled={streamEnabled}
                        onResetView={resetPtzView}
                        onVirtualPanChange={(x, y) => {
                          setVirtualPanX(Math.max(-100, Math.min(100, x)));
                          setVirtualPanY(Math.max(-100, Math.min(100, y)));
                        }}
                        onVirtualZoomChange={(zoom) => {
                          setVirtualZoom(Math.max(1, Math.min(3, Number(zoom.toFixed(2)))));
                        }}
                      />
                    </div>
                    <div className="stream-tool-panel">
                      <div className="audio-card audio-card-embedded">
                        <div className="audio-card-top">
                          <div className="audio-card-heading">
                            <span className="audio-label">Audio Monitor</span>
                          </div>
                          <span className={`audio-top-status ${audioConnection}`}>
                            {audioConnection === "connected"
                              ? "Connected"
                              : audioConnection === "unavailable"
                                ? "Unavailable"
                                : "Reconnecting..."}
                          </span>
                        </div>
                        {!incomingAudioAvailable && <p className="audio-note">Incoming camera audio is not available for the current stream source.</p>}
                        {incomingAudioAvailable && (
                          <audio
                            ref={audioRef}
                            preload="auto"
                            src={audioSrc}
                            onLoadStart={() => {
                              setAudioConnection("connecting");
                              setAudioState("loading");
                            }}
                            onCanPlay={() => {
                              setAudioReady(true);
                              setAudioConnection("connected");
                              startAudioPlayback().catch(() => undefined);
                            }}
                            onPlay={() => {
                              setAudioPlaying(true);
                              setAudioConnection("connected");
                              setAudioState("live");
                              setAudioReconnectAttempt(0);
                            }}
                            onPause={() => {
                              setAudioPlaying(false);
                              if (audioState !== "error") setAudioState("loading");
                            }}
                            onEnded={() => {
                              setAudioPlaying(false);
                              setAudioState("loading");
                            }}
                            onStalled={() => {
                              setAudioConnection("connecting");
                              setAudioState("error");
                            }}
                            onError={() => {
                              setAudioConnection("connecting");
                              setAudioState("error");
                            }}
                          >
                            Your browser does not support robot audio playback.
                          </audio>
                        )}
                        <div className="audio-controls audio-control-row">
                          <button
                            type="button"
                            className={`audio-icon-btn speaker ${audioMuted ? "muted" : ""}`}
                            onClick={handleSpeakerToggle}
                            disabled={!incomingAudioAvailable}
                            aria-pressed={audioMuted}
                            aria-label={audioMuted ? "Unmute audio" : "Mute audio"}
                            title={audioMuted ? "Unmute camera audio" : "Mute camera audio"}
                          >
                            <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                              <path d="M4 10v4h3.4l4.6 3.6V6.4L7.4 10H4Z" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" />
                              {audioMuted ? (
                                <path d="m16 9 5 6m0-6-5 6" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
                              ) : (
                                <path d="M16 9.5a4 4 0 0 1 0 5M18.8 7a7.5 7.5 0 0 1 0 10" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
                              )}
                            </svg>
                          </button>
                          <span className="audio-control-name">Speaker</span>
                          <div className="audio-volume">
                            <div className="audio-volume-glass">
                              <input
                                className="audio-volume-bar"
                                type="range"
                                min={0}
                                max={100}
                                value={audioPercent}
                                disabled={!incomingAudioAvailable}
                                onChange={(e) => setAudioVolume(Number(e.target.value) / 100)}
                                aria-label="Audio volume"
                                style={{ ["--audio-pct" as any]: `${audioPercent}%` }}
                              />
                            </div>
                            <span className="audio-level">{audioPercent}%</span>
                          </div>
                        </div>
                        <div className="talkback-input-row audio-control-row">
                          <button
                            type="button"
                            className={`audio-icon-btn mic ${talkActive ? "on" : "muted"}`}
                            onClick={toggleTalkback}
                            disabled={!talkSupported}
                            aria-pressed={talkActive}
                            aria-label={talkActive ? "Mute microphone" : "Unmute microphone"}
                            title={talkActive ? "Mute microphone (stop talkback)" : "Unmute microphone (start talkback)"}
                          >
                            <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                              <rect x="8" y="4" width="8" height="12" rx="4" stroke="currentColor" strokeWidth="1.8" />
                              <path d="M5 11.5a7 7 0 0 0 14 0M12 18v3M9.2 21h5.6" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
                              {talkActive ? (
                                <path d="M17.2 9.2a4 4 0 0 1 0 5.6" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
                              ) : (
                                <path d="M5 5 19 19" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
                              )}
                            </svg>
                          </button>
                          <span className="audio-control-name">Mic Input</span>
                          <div className="audio-volume">
                            <div className="audio-volume-glass talkback-input-glass">
                              <input
                                className="audio-volume-bar talkback-input-bar"
                                type="range"
                                min={0}
                                max={100}
                                value={Math.round(talkInputGain * 100)}
                                onChange={(e) => setTalkInputGain(Number(e.target.value) / 100)}
                                aria-label="Microphone input volume"
                                style={{ ["--audio-pct" as any]: `${talkInputPercent}%` }}
                              />
                            </div>
                            <span className="audio-level">{talkInputPercent}%</span>
                          </div>
                        </div>
                        {!talkSupported && <p className="audio-hint">This browser cannot capture microphone for talkback.</p>}
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}
        {showEmotion && (
          <div className="panel emotion-panel">
            <div className="stream-topbar emotion-topbar">
              <div>
                <h3>Emotion Camera</h3>
                <p className="stream-tool-note">Uses your browser camera for local emotion monitoring.</p>
              </div>
              <button
                type="button"
                className={`audio-mute-toggle cam-toggle ${localCamOn ? "" : "muted"}`}
                onClick={handleToggleLocalCam}
                aria-pressed={!localCamOn}
                aria-label={localCamOn ? "Turn local camera off" : "Turn local camera on"}
              >
                <span className="audio-mute-track">
                  <span className="audio-mute-knob" />
                </span>
                <span className="audio-mute-text">Camera</span>
                <span className={`audio-mute-state ${localCamOn ? "live" : "muted"}`}>
                  {localCamOn ? "LIVE" : "OFF"}
                </span>
              </button>
            </div>
            <div className="stream-workspace">
              <div className="stream-preview-col">
                <div className={`stream-stage ${localCamOn ? "" : "is-placeholder"}`} style={{ minHeight: 220 }}>
                  <video
                    ref={localVideoRef}
                    className="stream-media local-camera-video"
                    muted
                    playsInline
                    autoPlay
                    style={{ opacity: localCamOn ? 1 : 0 }}
                  />
                  {!localCamOn && (
                    <div className="stream-overlay">
                      <div className="stream-empty">
                        <span className="stream-icon-wrap" aria-hidden="true">
                          <svg className="stream-icon stream-icon-muted" viewBox="0 0 24 24" fill="none">
                            <path
                              d="M3 8.5A2.5 2.5 0 0 1 5.5 6h8A2.5 2.5 0 0 1 16 8.5v7A2.5 2.5 0 0 1 13.5 18h-8A2.5 2.5 0 0 1 3 15.5v-7Z"
                              stroke="currentColor"
                              strokeWidth="1.7"
                              strokeLinecap="round"
                              strokeLinejoin="round"
                            />
                            <path
                              d="m16 10.2 4.3-2.4c.8-.4 1.7.2 1.7 1.1v6.2c0 .9-.9 1.5-1.7 1.1L16 13.8"
                              stroke="currentColor"
                              strokeWidth="1.7"
                              strokeLinecap="round"
                              strokeLinejoin="round"
                            />
                          </svg>
                        </span>
                      </div>
                    </div>
                  )}
                </div>
              </div>
            </div>
            <div className="emotion-insight-grid emotion-local-result">
              <article className={`emotion-result-card ${localEmotionStatus === "detected" ? "detected" : localEmotionStatus}`}>
                <div className="emotion-result-head">
                  <div className="emotion-result-copy">
                    <p className="emotion-card-label">Local Result</p>
                    <h4 className="emotion-card-title">{localEmotionTitle}</h4>
                    {localEmotionNote ? <p className="emotion-card-note">{localEmotionNote}</p> : null}
                  </div>
                  {localEmotionConfidencePercent !== null ? (
                    <span className="emotion-confidence">
                      <span className="emotion-confidence-label">Confidence</span>
                      <span className="emotion-confidence-value">{localEmotionConfidencePercent}%</span>
                    </span>
                  ) : null}
                </div>
                <div className="emotion-result-meta">
                  <span className="status-chip emotion-meta-chip emotion-meta-chip-primary">Emotion: {localEmotionTitle}</span>
                  {localEmotionStatus !== "detecting" && localEmotionStatus !== "detected" ? (
                    <span className="status-chip emotion-meta-chip">State: {localEmotionStatus.replaceAll("_", " ")}</span>
                  ) : null}
                  {localEmotionLatencyMs !== null ? <span className="status-chip emotion-meta-chip">Latency: {localEmotionLatencyMs} ms</span> : null}
                  {localEmotionUpdatedAt ? (
                    <span className="status-chip emotion-meta-chip">Updated: {new Date(localEmotionUpdatedAt).toLocaleTimeString([], { hour: "numeric", minute: "2-digit", second: "2-digit" })}</span>
                  ) : null}
                </div>
              </article>
            </div>
          </div>
        )}
      </section>
    </main>
  );
}
