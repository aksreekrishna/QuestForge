import type { ReactNode } from "react";
import { ApiError } from "./api";

export function ErrorBanner({ error }: { error: unknown }) {
  if (!error) return null;
  const e = error instanceof ApiError ? error : new ApiError(0, "unknown", "Something unexpected happened.");
  return (
    <div className="banner" role="alert">
      {e.details?.length ? e.details.map((d) => <div key={d.field + d.message}>{d.field ? `${d.field}: ` : ""}{d.message}</div>) : e.message}
      {e.requestId !== "-" && <small>Reference: {e.requestId}</small>}
    </div>
  );
}
export const Spinner = ({ label }: { label: string }) => <p role="status"><span className="spin" aria-hidden="true" />{label}</p>;
export const Empty = ({ children }: { children: ReactNode }) => <div className="empty">{children}</div>;
