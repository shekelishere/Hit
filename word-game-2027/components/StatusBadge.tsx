export function StatusBadge({ out, active = "לא פסול" }: { out: boolean; active?: string }) {
  return <span className={out ? "badge badge-out" : "badge"}>{out ? "פסול" : active}</span>;
}
