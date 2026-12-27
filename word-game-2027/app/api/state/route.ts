import { getState } from "@/lib/game";
import { route } from "@/lib/http";

export const GET = route(getState);
