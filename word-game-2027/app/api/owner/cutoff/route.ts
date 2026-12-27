import { requireOwner } from "@/lib/auth";
import { getOwnerState, setCutoffOverride } from "@/lib/game";
import { readJson, route } from "@/lib/http";

export const PUT = route(async (request) => {
  const owner = await requireOwner();
  const body = (await readJson(request)) as { override?: unknown } | null;
  await setCutoffOverride(owner, body?.override);
  return getOwnerState();
});
