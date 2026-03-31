import test from "node:test";
import assert from "node:assert/strict";

import {
  pickUsbOnlyDevice,
  pickPreferredDefaultDevice,
  rememberableExternalDeviceId,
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

test("default selection ignores remembered built-in device when an external webcam is present", () => {
  const result = pickPreferredDefaultDevice(
    [
      device("internal-1", "Integrated Camera"),
      device("external-1", "Logitech USB Webcam"),
    ],
    undefined,
    "internal-1",
  );

  assert.equal(result?.deviceId, "external-1");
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

test("only external devices are remembered for future sessions", () => {
  const devices = [
    device("internal-1", "Integrated Camera"),
    device("external-1", "USB Webcam"),
  ];

  assert.equal(rememberableExternalDeviceId(devices, "internal-1"), "");
  assert.equal(rememberableExternalDeviceId(devices, "external-1"), "external-1");
});
