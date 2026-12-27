import { headers } from "next/headers";
import { isIPv6 } from "node:net";
import { query } from "./db";

/**
 * Vercel overwrites these headers, so a visitor can't fake them there. Behind another
 * proxy, make sure it does the same.
 */
export async function clientIp(): Promise<string> {
  const list = await headers();
  return normalizeIp(list.get("x-real-ip") ?? list.get("x-forwarded-for")?.split(",")[0].trim() ?? "local");
}

/** One IPv6 connection owns a whole /64 and changes address within it, so the /64 counts as the address. */
export function normalizeIp(ip: string): string {
  const mapped = /^::ffff:(\d+\.\d+\.\d+\.\d+)$/i.exec(ip);
  if (mapped) return mapped[1];
  if (!isIPv6(ip)) return ip;
  const [head, tail = ""] = ip.split("::").map((part) => part.split(":").filter(Boolean));
  const groups = [...head, ...Array(Math.max(0, 8 - head.length - tail.length)).fill("0"), ...tail];
  return `${groups.slice(0, 4).map((group) => parseInt(group, 16).toString(16)).join(":")}::/64`;
}

export async function isBanned(ip: string): Promise<boolean> {
  return (await query("SELECT 1 FROM ip_bans WHERE ip = $1", [ip])).length > 0;
}
