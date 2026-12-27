import { requireOwner } from "@/lib/auth";
import { getOwnerState } from "@/lib/game";
import { route } from "@/lib/http";

export const GET = route(async () => {
  await requireOwner();
  return getOwnerState();
});
