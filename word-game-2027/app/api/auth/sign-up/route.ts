import { signUp } from "@/lib/auth";
import { readJson, route } from "@/lib/http";

export const POST = route(async (request) => {
  await signUp(await readJson(request));
  return { ok: true };
});
