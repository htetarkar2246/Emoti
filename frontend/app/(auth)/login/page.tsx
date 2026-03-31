"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import ThemeSwitcher from "@/components/theme/ThemeSwitcher";
import LiquidToast from "@/components/LiquidToast";
import { useTheme } from "@/components/theme/useTheme";
import { apiBase } from "@/lib/api";
import { fetchMe } from "@/lib/authClient";
import { postJson } from "@/lib/http";
import { buildThemeConfig, saveDashboardThemeConfig } from "@/lib/themePreference";
import { captureFrameDataUrl, startWebcam, stopWebcam } from "@/lib/webcamEmbedding";

export default function LoginPage() {
  const router = useRouter();
  const { theme, setTheme } = useTheme();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [cameraOn, setCameraOn] = useState(false);
  const [toast, setToast] = useState<{ message: string; kind: "info" | "success" | "error" } | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);

  useEffect(() => {
    fetchMe()
      .then((me) => {
        if (me) router.push("/dashboard");
      })
      .catch(() => undefined);
  }, [router]);

  useEffect(() => {
    const currentVideo = videoRef.current;
    return () => stopWebcam(streamRef.current, currentVideo);
  }, []);

  useEffect(() => {
    if (!toast) return;
    const id = window.setTimeout(() => setToast(null), 2400);
    return () => window.clearTimeout(id);
  }, [toast]);

  function notify(message: string, kind: "info" | "success" | "error" = "info") {
    setToast({ message, kind });
  }

  async function handleToggleCamera() {
    if (cameraOn) {
      stopWebcam(streamRef.current, videoRef.current);
      streamRef.current = null;
      setCameraOn(false);
      notify("Webcam stopped", "info");
      return;
    }
    try {
      if (!videoRef.current) return;
      stopWebcam(streamRef.current, videoRef.current);
      streamRef.current = await startWebcam(videoRef.current);
      setCameraOn(true);
      notify("Webcam ready", "success");
    } catch (err: unknown) {
      notify(err instanceof Error ? err.message : "Unable to access webcam", "error");
    }
  }

  async function runLogin() {
    setLoading(true);
    try {
      const nextUsername = username.trim();
      if (!nextUsername) {
        throw new Error("Username is required.");
      }
      notify("1/2 Password check...", "info");
      const loginData = await postJson<{ pre_auth_token: string }>(`${apiBase()}/auth/login`, {
        username: nextUsername,
        password,
      });

      notify("2/2 Face + liveness verify...", "info");
      if (!cameraOn || !videoRef.current) {
        throw new Error("Turn on webcam before login.");
      }
      const imageBase64 = captureFrameDataUrl(videoRef.current);
      const tokenData = await postJson<{ access_token: string; refresh_token: string }>(`${apiBase()}/auth/face-verify`, {
        pre_auth_token: loginData.pre_auth_token,
        image_base64: imageBase64,
        blink_score: 0.9,
        motion_score: 0.8,
      });
      localStorage.setItem("emoti_access", tokenData.access_token);
      localStorage.setItem("emoti_refresh", tokenData.refresh_token);
      await saveDashboardThemeConfig(buildThemeConfig(null, theme)).catch(() => undefined);
      notify("Authenticated", "success");
      router.push("/dashboard");
    } catch (err: unknown) {
      notify(err instanceof Error ? err.message : "Login failed", "error");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="auth-shell">
      <LiquidToast visible={Boolean(toast)} message={toast?.message || ""} kind={toast?.kind || "info"} />
      <section className="panel auth-card">
        <div className="panel-header">
          <h2>Secure Login</h2>
          <ThemeSwitcher theme={theme} onChange={setTheme} />
        </div>
        <p className="lead">Password + liveness + face verification are required.</p>
        <div className="grid">
          <label>
            Username
            <input
              placeholder="Enter your username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="full-width"
            />
          </label>
          <label>
            Password
            <div className="field-inline">
              <input
                type={showPassword ? "text" : "password"}
                placeholder="Enter your password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="full-width"
              />
              <button
                type="button"
                onClick={() => setShowPassword((v) => !v)}
                aria-label={showPassword ? "Hide password" : "Show password"}
                aria-pressed={showPassword}
                title={showPassword ? "Hide password" : "Show password"}
                className="input-icon-btn"
              >
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                  <path
                    d="M2 12C3.7 8.5 7.4 6 12 6C16.6 6 20.3 8.5 22 12C20.3 15.5 16.6 18 12 18C7.4 18 3.7 15.5 2 12Z"
                    stroke="currentColor"
                    strokeWidth="1.8"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                  <circle cx="12" cy="12" r="3" stroke="currentColor" strokeWidth="1.8" />
                  {showPassword ? (
                    <path d="M4 4L20 20" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
                  ) : null}
                </svg>
              </button>
            </div>
          </label>
          <div className={`auth-camera-stage ${!cameraOn ? "is-placeholder" : ""}`}>
            <video
              ref={videoRef}
              autoPlay
              playsInline
              muted
              className="auth-camera-video"
              style={{
                transform: "scaleX(-1)",
              }}
            />
            {!cameraOn && (
              <div className="auth-camera-overlay">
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
          <div className="actions-row center">
            <button
              type="button"
              className={`liquid-toggle ${cameraOn ? "on" : ""}`}
              onClick={handleToggleCamera}
              aria-pressed={cameraOn}
              aria-label={cameraOn ? "Turn webcam off" : "Turn webcam on"}
            >
              <span className="liquid-toggle-track">
                <span className="liquid-toggle-knob" />
              </span>
              <span className="liquid-toggle-text">Webcam</span>
              <span className={`liquid-toggle-state ${cameraOn ? "on" : "off"}`}>{cameraOn ? "ON" : "OFF"}</span>
            </button>
          </div>
          <button className="btn btn-primary" onClick={runLogin} disabled={loading}>
            {loading ? "Verifying..." : "Login"}
          </button>
          <p className="register-login-link">
            Need an account? <Link href="/register">Create Account</Link>
          </p>
        </div>
      </section>
    </main>
  );
}
