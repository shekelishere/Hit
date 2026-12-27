import { requireOwner } from "@/lib/auth";
import { getOwnerState, updatePlayer } from "@/lib/game";
import { readJson, route } from "@/lib/http";

export const PATCH = route(async (request, { params }: { params: Promise<{ id: string }> }) => {
  const owner = await requireOwner();
  await updatePlayer(owner, (await params).id, await readJson(request));
  return getOwnerState();
});
