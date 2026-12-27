import { NextResponse } from "next/server";
import { GameError } from "./errors";

/** Wraps a route handler: rejects cross-site writes and turns errors into Hebrew JSON messages. */
export function route<Context>(handler: (request: Request, context: Context) => Promise<unknown>) {
  return async (request: Request, context: Context) => {
    try {
      if (request.method !== "GET" && !isSameSite(request)) {
        throw new GameError(403, "CROSS_SITE", "הבקשה נחסמה");
      }
      return NextResponse.json(await handler(request, context), { headers: { "Cache-Control": "no-store" } });
    } catch (error) {
      if (error instanceof GameError) {
        return NextResponse.json(
          { code: error.code, message: error.message, fields: error.fields },
          { status: error.status },
        );
      }
      console.error(error);
      return NextResponse.json(
        { code: "SERVER_ERROR", message: "משהו השתבש אצלנו. אפשר לנסות שוב בעוד רגע" },
        { status: 500 },
      );
    }
  };
}

function isSameSite(request: Request) {
  const site = request.headers.get("sec-fetch-site");
  return site === null || site === "same-origin" || site === "none";
}

export async function readJson(request: Request): Promise<unknown> {
  return request.json().catch(() => {
    throw new GameError(400, "INVALID", "הבקשה לא תקינה");
  });
}
