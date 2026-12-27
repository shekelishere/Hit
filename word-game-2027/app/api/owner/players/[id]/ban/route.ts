import { requireOwner } from "@/lib/auth";
import { banPlayerIp, getOwnerState } from "@/lib/game";
import { readJson, route } from "@/lib/http";

export const POST = route(async (request, { params }: { params: Promise<{ id: string }> }) => {
  const owner = await requireOwner();
  await banPlayerIp(owner, (await params).id, await readJson(request));
  return getOwnerState();
});
