import type { ReactNode } from "react";

interface NoticeProps {
  tone: "error" | "refusal" | "info";
  title: string;
  children?: ReactNode;
  action?: { label: string; onClick: () => void };
}

export function Notice({ tone, title, children, action }: NoticeProps) {
  return (
    <div className={`notice notice--${tone}`} role={tone === "error" ? "alert" : undefined}>
      <div>
        <strong className="notice__title">{title}</strong>
        {children && <div className="notice__body">{children}</div>}
      </div>
      {action && (
        <button type="button" className="button" onClick={action.onClick}>
          {action.label}
        </button>
      )}
    </div>
  );
}
