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
import { captureFrameDataUrl, startWebcam, stopWebcam } from "@/lib/webcamEmbedding";

export default function RegisterPage() {
  const router = useRouter();
  const { theme, setGuestTheme } = useTheme();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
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

  async function runRegister() {
    setLoading(true);
    try {
      const nextUsername = username.trim();
      if (nextUsername.length < 3) {
        throw new Error("Username must be at least 3 characters.");
      }
      if (password !== confirmPassword) {
        throw new Error("Passwords do not match");
      }
      if (password.length < 8) {
        throw new Error("Password must be at least 8 characters.");
      }
      if (!cameraOn || !videoRef.current) {
        throw new Error("Turn on webcam before registering.");
      }
      const imageBase64 = captureFrameDataUrl(videoRef.current);

      notify("Creating account...", "info");
      await postJson(`${apiBase()}/auth/register`, { username: nextUsername, password, image_base64: imageBase64 });
      notify("Account created. Redirecting to login...", "success");
      stopWebcam(streamRef.current, videoRef.current);
      streamRef.current = null;
      setCameraOn(false);
      router.replace("/login");
    } catch (err: unknown) {
      notify(err instanceof Error ? err.message : "Registration failed", "error");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="auth-shell auth-shell-register">
      <LiquidToast visible={Boolean(toast)} message={toast?.message || ""} kind={toast?.kind || "info"} />
      <section className="panel auth-card register-card">
        <div className="panel-header register-header">
          <div className="register-title-wrap">
            <p className="auth-eyebrow">Onboarding</p>
            <h2>Create Account</h2>
            <p className="lead register-lead">
              Set your account details, then turn on the webcam to capture a face profile for sign-in.
            </p>
            <p className="lead register-lead">
              The very first account registered becomes the admin account. Accounts created later are standard users.
            </p>
          </div>
          <ThemeSwitcher theme={theme} onChange={setGuestTheme} />
        </div>

        <div className="register-layout">
          <section className="register-block">
            <div className="register-block-head">
              <p className="auth-eyebrow">Step 1</p>
              <h3>Account Details</h3>
              <p className="lead">Choose a username and a password you can confirm immediately.</p>
            </div>

            <div className="grid register-form-grid">
              <label>
                <div className="register-label-row">
                  <span>Username</span>
                  <span className="register-field-hint">3+ chars</span>
                </div>
                <input
                  placeholder="Choose a username"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="full-width"
                />
                <p className="register-field-note">Letters, numbers, dot, underscore, and hyphen are supported.</p>
                <p className="register-field-note">The first successful registration becomes admin. Later registrations stay regular users.</p>
              </label>

              <div className="register-password-grid">
                <label>
                  <div className="register-label-row">
                    <span>Password</span>
                    <span className="register-field-hint">8+ chars</span>
                  </div>
                  <div className="field-inline">
                    <input
                      type={showPassword ? "text" : "password"}
                      placeholder="Create a password"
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

                <label>
                  <div className="register-label-row">
                    <span>Confirm Password</span>
                    <span className="register-field-hint">Must match</span>
                  </div>
                  <div className="field-inline">
                    <input
                      type={showConfirmPassword ? "text" : "password"}
                      placeholder="Re-enter your password"
                      value={confirmPassword}
                      onChange={(e) => setConfirmPassword(e.target.value)}
                      className="full-width"
                    />
                    <button
                      type="button"
                      onClick={() => setShowConfirmPassword((v) => !v)}
                      aria-label={showConfirmPassword ? "Hide password" : "Show password"}
                      aria-pressed={showConfirmPassword}
                      title={showConfirmPassword ? "Hide password" : "Show password"}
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
                        {showConfirmPassword ? (
                          <path d="M4 4L20 20" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
                        ) : null}
                      </svg>
                    </button>
                  </div>
                </label>
              </div>
            </div>
          </section>

          <section className="register-block register-face-block">
            <div className="register-block-head">
              <p className="auth-eyebrow">Step 2</p>
              <h3>Face Setup</h3>
              <p className="lead">Turn on the webcam and keep one face centered in the preview before registering.</p>
            </div>

            <div className="register-camera-wrap">
              <div className={`auth-camera-stage register-camera-stage ${!cameraOn ? "is-placeholder" : ""}`}>
                <video
                  ref={videoRef}
                  autoPlay
                  playsInline
                  muted
                  className="auth-camera-video"
                  style={{ transform: "scaleX(-1)" }}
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

              <div className="register-camera-actions">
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
            </div>
          </section>

          <section className="register-footer">
            <div className="register-footer-copy">
              <p className="auth-eyebrow">Step 3</p>
              <p className="lead">When the preview looks correct, submit to create the account and store the face profile.</p>
            </div>
            <div className="register-footer-actions">
              <button className="btn btn-primary register-submit" onClick={runRegister} disabled={loading}>
                {loading ? "Creating..." : "Create Account"}
              </button>
              <p className="register-login-link">
                Already have an account? <Link href="/login">Go to login</Link>
              </p>
            </div>
          </section>
        </div>
      </section>
    </main>
  );
}
