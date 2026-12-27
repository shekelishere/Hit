import { signIn } from "@/lib/auth";
import { readJson, route } from "@/lib/http";

export const POST = route(async (request) => {
  await signIn(await readJson(request));
  return { ok: true };
});
