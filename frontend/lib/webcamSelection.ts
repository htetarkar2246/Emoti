export type WebcamSelectionMode = "default" | "usb-only";

export type WebcamSelectionDevice = {
  deviceId: string;
  label: string;
};

export type VideoInputDevice = WebcamSelectionDevice & {
  isPreferred: boolean;
};

type CameraClassification = "external" | "internal" | "unknown";

type UsbSelectionSuccess = {
  ok: true;
  device: WebcamSelectionDevice;
};

type UsbSelectionFailure = {
  ok: false;
  message: string;
};

const INTERNAL_CAMERA_KEYWORDS = [
  "integrated",
  "internal",
  "built-in",
  "builtin",
  "built in",
  "facetime",
  "facetime hd",
  "apple",
  "macbook",
  "continuity camera",
  "laptop",
  "notebook",
  "truevision",
  "ir camera",
  "integrated ir",
  "front camera",
];

const EXTERNAL_CAMERA_KEYWORDS = [
  "32e6:9221",
  "webcameraa",
  "logitech",
  "usb",
  "uvc",
  "webcam",
  "external",
];

function normalizeLabel(label: string): string {
  return label.trim().toLowerCase();
}

function isGenericCameraLabel(label: string, index: number): boolean {
  return label.trim() === `Camera ${index + 1}`;
}

function classifyCameraLabel(label: string): CameraClassification {
  const normalized = normalizeLabel(label);
  if (!normalized) return "unknown";
  if (INTERNAL_CAMERA_KEYWORDS.some((keyword) => normalized.includes(keyword))) {
    return "internal";
  }
  if (EXTERNAL_CAMERA_KEYWORDS.some((keyword) => normalized.includes(keyword))) {
    return "external";
  }
  return "unknown";
}

function scoreVideoInput(label: string): number {
  const normalized = normalizeLabel(label);
  let score = 0;
  if (normalized.includes("32e6:9221")) score += 24;
  if (normalized.includes("webcameraa")) score += 20;
  if (normalized.includes("logitech")) score += 16;
  if (normalized.includes("usb")) score += 12;
  if (normalized.includes("uvc")) score += 10;
  if (normalized.includes("webcam")) score += 8;
  if (normalized.includes("external")) score += 8;
  if (normalized.includes("camera")) score += 2;
  if (normalized.includes("hd")) score += 2;
  if (normalized.includes("integrated")) score -= 10;
  if (normalized.includes("internal")) score -= 10;
  if (normalized.includes("built-in")) score -= 10;
  if (normalized.includes("builtin")) score -= 10;
  if (normalized.includes("facetime")) score -= 10;
  if (normalized.includes("front")) score -= 6;
  if (normalized.includes("laptop")) score -= 8;
  if (normalized.includes("notebook")) score -= 8;
  if (normalized.includes("truevision")) score -= 10;
  if (normalized.includes("integrated ir")) score -= 12;
  if (normalized.includes("ir camera")) score -= 12;
  return score;
}

function describeAvailableCameras(devices: WebcamSelectionDevice[]): string {
  if (!devices.length) {
    return "Available cameras: none";
  }
  return `Available cameras: ${devices.map((device) => device.label || "(unlabeled device)").join(", ")}`;
}

function hasOnlyGenericLabels(devices: WebcamSelectionDevice[]): boolean {
  return devices.length > 0 && devices.every((device, index) => isGenericCameraLabel(device.label, index));
}

export function listDevicesForDisplay(devices: WebcamSelectionDevice[]): VideoInputDevice[] {
  const sorted = devices
    .map((device, index) => ({
      deviceId: device.deviceId,
      label: device.label || `Camera ${index + 1}`,
      score: scoreVideoInput(device.label || ""),
    }))
    .sort((left, right) => right.score - left.score || left.label.localeCompare(right.label));

  return sorted.map((device, index) => ({
    deviceId: device.deviceId,
    label: device.label,
    isPreferred: index === 0,
  }));
}

export function rememberableDeviceId(
  devices: WebcamSelectionDevice[],
  activeDeviceId: string | undefined,
): string {
  if (!activeDeviceId) return "";
  const matched = devices.find((device) => device.deviceId === activeDeviceId);
  if (!matched) return "";
  return classifyCameraLabel(matched.label) === "unknown" ? "" : matched.deviceId;
}

type DefaultSelectionOptions = {
  requestedDeviceId?: string;
  rememberedDeviceId?: string;
  platform?: "mac" | "other";
};

function firstInternalDevice(devices: WebcamSelectionDevice[]): WebcamSelectionDevice | undefined {
  return devices.find((device) => classifyCameraLabel(device.label) === "internal");
}

export function pickPreferredDefaultDevice(
  devices: WebcamSelectionDevice[],
  options?: string | DefaultSelectionOptions,
): WebcamSelectionDevice | undefined {
  const normalizedOptions: DefaultSelectionOptions =
    typeof options === "string" ? { requestedDeviceId: options } : options || {};
  const { requestedDeviceId, rememberedDeviceId, platform = "other" } = normalizedOptions;

  if (requestedDeviceId) {
    const requested = devices.find((device) => device.deviceId === requestedDeviceId);
    if (requested) return requested;
  }

  if (rememberedDeviceId) {
    const remembered = devices.find((device) => device.deviceId === rememberedDeviceId);
    if (remembered && classifyCameraLabel(remembered.label) !== "unknown") {
      return remembered;
    }
  }

  if (platform === "mac") {
    const internalDevice = firstInternalDevice(devices);
    if (internalDevice) {
      return internalDevice;
    }
  }

  const firstExternal = devices.find((device) => classifyCameraLabel(device.label) === "external");
  return firstExternal || firstInternalDevice(devices) || devices[0];
}

export function pickUsbOnlyDevice(
  devices: WebcamSelectionDevice[],
  rememberedDeviceId?: string,
): UsbSelectionSuccess | UsbSelectionFailure {
  if (!devices.length) {
    return {
      ok: false,
      message: "No camera device detected.",
    };
  }

  if (hasOnlyGenericLabels(devices)) {
    return {
      ok: false,
      message: `Browser exposed only generic camera labels; external camera selection cannot be trusted. ${describeAvailableCameras(devices)}`,
    };
  }

  const externalDevices = devices.filter((device) => classifyCameraLabel(device.label) === "external");
  if (rememberedDeviceId) {
    const rememberedExternal = externalDevices.find((device) => device.deviceId === rememberedDeviceId);
    if (rememberedExternal) {
      return { ok: true, device: rememberedExternal };
    }
  }

  if (externalDevices.length === 1) {
    return { ok: true, device: externalDevices[0] };
  }

  if (externalDevices.length === 0) {
    return {
      ok: false,
      message: `No external USB webcam detected. ${describeAvailableCameras(devices)}`,
    };
  }

  return {
    ok: false,
    message: `Multiple external webcams detected; connect only one or update matching rules. ${describeAvailableCameras(externalDevices)}`,
  };
}
