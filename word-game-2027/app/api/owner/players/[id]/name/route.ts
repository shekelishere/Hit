import { requireOwner } from "@/lib/auth";
import { getOwnerState, renamePlayer } from "@/lib/game";
import { readJson, route } from "@/lib/http";

export const PUT = route(async (request, { params }: { params: Promise<{ id: string }> }) => {
  const owner = await requireOwner();
  await renamePlayer(owner, (await params).id, await readJson(request));
  return getOwnerState();
});
