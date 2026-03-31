"use client";

type ToastKind = "info" | "success" | "error";

type Props = {
  message: string;
  kind?: ToastKind;
  visible: boolean;
};

export default function LiquidToast({ message, kind = "info", visible }: Props) {
  return (
    <div className={`liquid-toast ${visible ? "show" : ""} ${kind}`} role="status" aria-live="polite">
      <span className="liquid-toast-dot" />
      <span>{message}</span>
    </div>
  );
}
