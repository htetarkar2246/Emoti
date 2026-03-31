import { apiBase, bearerHeaders } from "@/lib/api";

export type CameraCapabilities = {
  snapshot: boolean;
  move: boolean;
  zoom_in: boolean;
  zoom_out: boolean;
  zoom_set: boolean;
};

export type StreamSourceInfo = {
  mode?: "usb" | "proxy";
  source_url: string;
  audio_url: string;
  snapshot_url: string;
  username: string;
  has_password: boolean;
  candidates?: string[];
};

export async function fetchCameraCapabilities(): Promise<CameraCapabilities> {
  const res = await fetch(`${apiBase()}/stream/camera/capabilities`, {
    headers: bearerHeaders(),
  });
  if (!res.ok) {
    throw new Error(`Capabilities request failed (${res.status})`);
  }
  return (await res.json()) as CameraCapabilities;
}

export async function fetchStreamSourceInfo(): Promise<StreamSourceInfo> {
  const res = await fetch(`${apiBase()}/stream/source`, {
    headers: bearerHeaders(),
  });
  if (!res.ok) {
    throw new Error(`Source request failed (${res.status})`);
  }
  return (await res.json()) as StreamSourceInfo;
}

export async function resolveStreamSource() {
  const res = await fetch(`${apiBase()}/stream/source/resolve`, {
    method: "POST",
    headers: { ...bearerHeaders() },
  });
  if (!res.ok) {
    throw new Error(`Source resolve failed (${res.status})`);
  }
  return (await res.json()) as StreamSourceInfo;
}

export async function runCameraMove(x: number, y: number) {
  const res = await fetch(`${apiBase()}/stream/camera/move`, {
    method: "POST",
    headers: { ...bearerHeaders(), "Content-Type": "application/json" },
    body: JSON.stringify({ x, y }),
  });
  if (!res.ok) {
    throw new Error(`Move failed (${res.status})`);
  }
}

export async function runCameraZoom(action: "in" | "out" | "set", level?: number) {
  const res = await fetch(`${apiBase()}/stream/camera/zoom`, {
    method: "POST",
    headers: { ...bearerHeaders(), "Content-Type": "application/json" },
    body: JSON.stringify({ action, level }),
  });
  if (!res.ok) {
    throw new Error(`Zoom failed (${res.status})`);
  }
}

export async function fetchSnapshotBlob() {
  const res = await fetch(`${apiBase()}/stream/robot-snapshot?ts=${Date.now()}`, {
    headers: bearerHeaders(),
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`Snapshot failed (${res.status})`);
  }
  return res.blob();
}
