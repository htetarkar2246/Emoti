"use client";

import { ThemeName } from "@/lib/theme";

const items: { value: ThemeName; label: string }[] = [
  { value: "mission", label: "Mission" },
  { value: "space", label: "Space" },
  { value: "amber", label: "Amber" },
  { value: "forest", label: "Forest" },
  { value: "mono", label: "Mono" },
];

type Props = {
  theme: ThemeName;
  onChange: (theme: ThemeName) => void;
  className?: string;
  disabled?: boolean;
};

export default function ThemeSwitcher({ theme, onChange, className, disabled = false }: Props) {
  return (
    <div className={`theme-switcher ${className || ""}`} role="group" aria-label="Theme selector">
      {items.map((item) => (
        <button
          key={item.value}
          type="button"
          className={`theme-chip ${theme === item.value ? "active" : ""}`}
          onClick={() => onChange(item.value)}
          aria-pressed={theme === item.value}
          disabled={disabled}
        >
          {item.label}
        </button>
      ))}
    </div>
  );
}
