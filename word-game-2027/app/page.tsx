import { GameApp } from "@/components/GameApp";
import { getState } from "@/lib/game";

export const dynamic = "force-dynamic";

export default async function Page() {
  return <GameApp initial={await getState()} />;
}
