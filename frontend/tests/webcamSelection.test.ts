import test from "node:test";
import assert from "node:assert/strict";

import {
  pickUsbOnlyDevice,
  pickPreferredDefaultDevice,
  rememberableDeviceId,
  type WebcamSelectionDevice,
} from "../lib/webcamSelection";

function device(deviceId: string, label: string): WebcamSelectionDevice {
  return { deviceId, label };
}

test("usb-only selects the single external webcam when one external and one internal are present", () => {
  const result = pickUsbOnlyDevice(
    [
      device("internal-1", "Integrated Camera"),
      device("external-1", "USB 2.0 Webcam"),
    ],
    "",
  );

  assert.equal(result.ok, true);
  if (result.ok) {
    assert.equal(result.device.deviceId, "external-1");
  }
});

test("usb-only fails closed when only internal cameras are present", () => {
  const result = pickUsbOnlyDevice(
    [
      device("internal-1", "Integrated Camera"),
      device("internal-2", "Integrated IR Camera"),
    ],
    "",
  );

  assert.equal(result.ok, false);
  if (!result.ok) {
    assert.match(result.message, /No external USB webcam detected/i);
    assert.match(result.message, /Integrated Camera/i);
  }
});

test("default selection keeps a remembered built-in camera when it is still available", () => {
  const result = pickPreferredDefaultDevice(
    [
      device("internal-1", "Integrated Camera"),
      device("external-1", "Logitech USB Webcam"),
    ],
    { rememberedDeviceId: "internal-1" },
  );

  assert.equal(result?.deviceId, "internal-1");
});

test("usb-only fails when multiple external webcams are present", () => {
  const result = pickUsbOnlyDevice(
    [
      device("external-1", "Logitech USB Webcam"),
      device("external-2", "External UVC Camera"),
      device("internal-1", "Integrated Camera"),
    ],
    "",
  );

  assert.equal(result.ok, false);
  if (!result.ok) {
    assert.match(result.message, /Multiple external webcams detected/i);
    assert.match(result.message, /Logitech USB Webcam/i);
    assert.match(result.message, /External UVC Camera/i);
  }
});

test("usb-only rejects generic labels because selection is not trustworthy", () => {
  const result = pickUsbOnlyDevice(
    [
      device("cam-1", "Camera 1"),
      device("cam-2", "Camera 2"),
    ],
    "",
  );

  assert.equal(result.ok, false);
  if (!result.ok) {
    assert.match(result.message, /generic camera labels/i);
  }
});

test("usb-only prefers remembered external device when it is still available", () => {
  const result = pickUsbOnlyDevice(
    [
      device("external-1", "USB Webcam"),
      device("external-2", "Logitech Webcam"),
    ],
    "external-2",
  );

  assert.equal(result.ok, true);
  if (result.ok) {
    assert.equal(result.device.deviceId, "external-2");
  }
});

test("recognized built-in and external devices can be remembered for future sessions", () => {
  const devices = [
    device("internal-1", "FaceTime HD Camera"),
    device("external-1", "USB Webcam"),
    device("unknown-1", "Camera 3"),
  ];

  assert.equal(rememberableDeviceId(devices, "internal-1"), "internal-1");
  assert.equal(rememberableDeviceId(devices, "external-1"), "external-1");
  assert.equal(rememberableDeviceId(devices, "unknown-1"), "");
});

test("default selection prefers MacBook built-in camera on mac platforms", () => {
  const result = pickPreferredDefaultDevice(
    [
      device("external-1", "Logitech USB Webcam"),
      device("internal-1", "FaceTime HD Camera"),
    ],
    { platform: "mac" },
  );

  assert.equal(result?.deviceId, "internal-1");
});
