"use client";

import { CameraCapabilities } from "@/lib/ipcam";

type Props = {
  capabilities: CameraCapabilities;
  virtualPtz: boolean;
  virtualPanX: number;
  virtualPanY: number;
  virtualZoom: number;
  busy: boolean;
  streamEnabled: boolean;
  onResetView: () => void;
  onVirtualPanChange: (x: number, y: number) => void;
  onVirtualZoomChange: (zoom: number) => void;
};

export default function CameraToolkit({
  virtualPtz,
  virtualPanX,
  virtualPanY,
  virtualZoom,
  busy,
  streamEnabled,
  onResetView,
  onVirtualPanChange,
  onVirtualZoomChange,
}: Props) {
  return (
    <div className="camera-tools-card">
      {virtualPtz && (
        <div className="camera-tools-section virtual-crop-panel">
          <div className="virtual-crop-head">
            <p className="camera-tools-caption">Virtual Crop & Zoom</p>
            <button type="button" className="liquid-audio-btn camera-reset-btn" disabled={!streamEnabled || busy} onClick={onResetView}>
              Reset
            </button>
          </div>
          <div className="virtual-crop-grid">
            <label className="virtual-crop-label">
              <span className="virtual-crop-name">Crop X</span>
              <input
                type="range"
                min={-100}
                max={100}
                value={virtualPanX}
                disabled={!streamEnabled || busy}
                onChange={(e) => onVirtualPanChange(Number(e.target.value), virtualPanY)}
              />
              <span className="virtual-crop-value">{virtualPanX}</span>
            </label>
            <label className="virtual-crop-label">
              <span className="virtual-crop-name">Crop Y</span>
              <input
                type="range"
                min={-100}
                max={100}
                value={virtualPanY}
                disabled={!streamEnabled || busy}
                onChange={(e) => onVirtualPanChange(virtualPanX, Number(e.target.value))}
              />
              <span className="virtual-crop-value">{virtualPanY}</span>
            </label>
            <label className="virtual-crop-label">
              <span className="virtual-crop-name">Zoom</span>
              <input
                type="range"
                min={100}
                max={300}
                value={Math.round(virtualZoom * 100)}
                disabled={!streamEnabled || busy}
                onChange={(e) => onVirtualZoomChange(Number(e.target.value) / 100)}
              />
              <span className="virtual-crop-value">{Math.round(virtualZoom * 100)}%</span>
            </label>
          </div>
        </div>
      )}
    </div>
  );
}
