const EMBEDDING_SIZE = 16;
const LAST_CAMERA_STORAGE_KEY = "emoti_last_camera_device_id";

import {
  listDevicesForDisplay,
  pickPreferredDefaultDevice,
  pickUsbOnlyDevice,
  rememberableDeviceId,
  type VideoInputDevice,
  type WebcamSelectionDevice,
} from "@/lib/webcamSelection";

export type StartWebcamOptions = {
  deviceId?: string;
  mode?: "default" | "usb-only";
};

function loadRememberedDeviceId(): string {
  try {
    return window.localStorage.getItem(LAST_CAMERA_STORAGE_KEY) || "";
  } catch {
    return "";
  }
}

function rememberDeviceId(deviceId: string | undefined): void {
  if (!deviceId) return;
  try {
    window.localStorage.setItem(LAST_CAMERA_STORAGE_KEY, deviceId);
  } catch {
    // Ignore storage failures; webcam access should still work.
  }
}

function defaultDeviceLabel(index: number): string {
  return `Camera ${index + 1}`;
}

function detectPlatform(): "mac" | "other" {
  if (typeof navigator === "undefined") {
    return "other";
  }
  const platform = `${navigator.platform || ""} ${navigator.userAgent || ""}`.toLowerCase();
  return /mac|iphone|ipad|ios/.test(platform) ? "mac" : "other";
}

export async function listVideoInputDevices(): Promise<VideoInputDevice[]> {
  if (!navigator.mediaDevices?.enumerateDevices) {
    return [];
  }

  const devices = await navigator.mediaDevices.enumerateDevices();
  const inputs: WebcamSelectionDevice[] = devices
    .filter((device) => device.kind === "videoinput")
    .map((device, index) => ({
      deviceId: device.deviceId,
      label: device.label || defaultDeviceLabel(index),
    }));

  return listDevicesForDisplay(inputs);
}

function mapWebcamError(err: unknown): string {
  const name = typeof err === "object" && err && "name" in err ? String((err as { name?: string }).name) : "";
  if (!window.isSecureContext) {
    return "Camera requires a secure origin. Open the app on http://localhost:3000";
  }
  if (name === "NotAllowedError" || name === "SecurityError") {
    return "Camera permission denied. Allow camera access in browser site settings.";
  }
  if (name === "NotFoundError" || name === "DevicesNotFoundError") {
    return "No camera device detected.";
  }
  if (name === "NotReadableError" || name === "TrackStartError") {
    return "Camera is busy in another app. Close Zoom/Meet/Camera and try again.";
  }
  if (name === "OverconstrainedError" || name === "ConstraintNotSatisfiedError") {
    return "Camera constraints are not supported by this device.";
  }
  return "Unable to access webcam";
}

export async function startWebcam(video: HTMLVideoElement, options?: string | StartWebcamOptions): Promise<MediaStream> {
  if (!navigator.mediaDevices?.getUserMedia) {
    throw new Error("Browser does not support webcam access");
  }
  if (!window.isSecureContext) {
    throw new Error("Camera requires a secure origin. Open the app on http://localhost:3000");
  }

  const normalizedOptions: StartWebcamOptions =
    typeof options === "string" ? { deviceId: options } : options || {};
  const mode = normalizedOptions.mode || "default";
  const requestedDeviceId = normalizedOptions.deviceId;
  const rememberedDeviceId = loadRememberedDeviceId();
  let discoveredDevices: WebcamSelectionDevice[] = [];

  const attachStream = async (stream: MediaStream): Promise<MediaStream> => {
    video.srcObject = stream;
    await video.play();
    const nextRememberedDeviceId = rememberableDeviceId(
      discoveredDevices,
      stream.getVideoTracks()[0]?.getSettings().deviceId,
    );
    if (nextRememberedDeviceId) {
      rememberDeviceId(nextRememberedDeviceId);
    }
    return stream;
  };

  const openStream = async (preferredDeviceId?: string): Promise<MediaStream> => {
    return navigator.mediaDevices.getUserMedia({
      video: preferredDeviceId
        ? { deviceId: { exact: preferredDeviceId }, width: { ideal: 640 }, height: { ideal: 480 } }
        : { width: { ideal: 640 }, height: { ideal: 480 } },
      audio: false,
    });
  };

  try {
    if (mode === "usb-only") {
      const probeStream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
      try {
        discoveredDevices = (await listVideoInputDevices()).map((device) => ({
          deviceId: device.deviceId,
          label: device.label,
        }));
      } finally {
        probeStream.getTracks().forEach((track) => track.stop());
      }
      const selection = pickUsbOnlyDevice(discoveredDevices, rememberedDeviceId);
      if (!selection.ok) {
        throw new Error(selection.message);
      }
      return attachStream(await openStream(selection.device.deviceId));
    }

    discoveredDevices = (await listVideoInputDevices()).map((device) => ({
      deviceId: device.deviceId,
      label: device.label,
    }));
    const preferredDevice = pickPreferredDefaultDevice(discoveredDevices, {
      requestedDeviceId,
      rememberedDeviceId,
      platform: detectPlatform(),
    });
    return attachStream(await openStream(preferredDevice?.deviceId));
  } catch (initialError) {
    if (initialError instanceof Error && mode === "usb-only") {
      throw initialError;
    }
    try {
      const fallback = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
      discoveredDevices = (await listVideoInputDevices()).map((device) => ({
        deviceId: device.deviceId,
        label: device.label,
      }));
      return attachStream(fallback);
    } catch (err) {
      throw new Error(mapWebcamError(err));
    }
  }
}

export function stopWebcam(stream: MediaStream | null, video?: HTMLVideoElement | null) {
  if (stream) {
    for (const track of stream.getTracks()) {
      track.stop();
    }
  }
  if (video) {
    video.pause();
    video.srcObject = null;
    video.load();
  }
}

export function captureEmbedding(video: HTMLVideoElement): number[] {
  if (!video.videoWidth || !video.videoHeight) {
    throw new Error("Webcam not ready");
  }

  const canvas = document.createElement("canvas");
  const size = 64;
  canvas.width = size;
  canvas.height = size;

  const ctx = canvas.getContext("2d");
  if (!ctx) {
    throw new Error("Canvas not available");
  }

  ctx.drawImage(video, 0, 0, size, size);
  const { data } = ctx.getImageData(0, 0, size, size);

  // Deterministic 16-dim normalized intensity profile from live frame.
  const buckets = new Array<number>(EMBEDDING_SIZE).fill(0);
  let bucketCount = 0;

  for (let i = 0; i < data.length; i += 4) {
    const r = data[i];
    const g = data[i + 1];
    const b = data[i + 2];
    const gray = 0.299 * r + 0.587 * g + 0.114 * b;
    const bucket = Math.min(EMBEDDING_SIZE - 1, Math.floor((gray / 256) * EMBEDDING_SIZE));
    buckets[bucket] += 1;
    bucketCount += 1;
  }

  const normalized = buckets.map((v) => Number((v / bucketCount).toFixed(6)));
  return normalized;
}

export function captureFrameDataUrl(video: HTMLVideoElement, type = "image/jpeg", quality = 0.82): string {
  if (!video.videoWidth || !video.videoHeight) {
    throw new Error("Webcam not ready");
  }

  const canvas = document.createElement("canvas");
  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;

  const ctx = canvas.getContext("2d");
  if (!ctx) {
    throw new Error("Canvas not available");
  }

  ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL(type, quality);
}

export function embeddingToText(embedding: number[]): string {
  return embedding.map((v) => v.toFixed(6)).join(",");
}
