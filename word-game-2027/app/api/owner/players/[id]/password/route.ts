import { requireOwner, resetPassword } from "@/lib/auth";
import { getOwnerState } from "@/lib/game";
import { route } from "@/lib/http";

export const POST = route(async (_request, { params }: { params: Promise<{ id: string }> }) => {
  const owner = await requireOwner();
  const password = await resetPassword(owner, (await params).id);
  return { password, state: await getOwnerState() };
});
