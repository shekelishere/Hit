import { requireOwner } from "@/lib/auth";
import { getOwnerState, liftBan } from "@/lib/game";
import { route } from "@/lib/http";

export const DELETE = route(async (_request, { params }: { params: Promise<{ id: string }> }) => {
  const owner = await requireOwner();
  await liftBan(owner, (await params).id);
  return getOwnerState();
});
