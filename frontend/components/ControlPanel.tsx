"use client";

type Props = {
  onSend: (cmd: string, payload?: Record<string, unknown>) => void;
};

export default function ControlPanel({ onSend }: Props) {
  return (
    <div className="panel control-panel">
      <h3>Robot Control</h3>
      <p className="lead">Directional motion commands over secure live channel.</p>
      <div className="control-grid">
        <div />
        <button className="btn btn-primary" onClick={() => onSend("move", { direction: "forward" })}>
          Forward
        </button>
        <div />
        <button className="btn btn-primary" onClick={() => onSend("turn", { direction: "left" })}>
          Left
        </button>
        <button className="btn btn-warn" onClick={() => onSend("stop")}>
          Stop
        </button>
        <button className="btn btn-primary" onClick={() => onSend("turn", { direction: "right" })}>
          Right
        </button>
        <div />
        <button className="btn btn-primary" onClick={() => onSend("move", { direction: "backward" })}>
          Back
        </button>
      </div>
    </div>
  );
}
