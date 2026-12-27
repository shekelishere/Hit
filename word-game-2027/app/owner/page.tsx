import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { OwnerPanel } from "@/components/OwnerPanel";
import { currentPlayer, isOwner } from "@/lib/auth";
import { getOwnerState } from "@/lib/game";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "ניהול | משחק המילים 2027" };

export default async function Page() {
  const player = await currentPlayer();
  if (!player || !isOwner(player)) redirect("/");
  return <OwnerPanel initial={await getOwnerState()} />;
}
