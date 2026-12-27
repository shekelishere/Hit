import { requirePlayer } from "@/lib/auth";
import { claimWord, getState } from "@/lib/game";
import { route } from "@/lib/http";

export const POST = route(async () => {
  await claimWord((await requirePlayer()).id);
  return getState();
});
