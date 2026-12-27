import pg from "pg";

// Reused across hot reloads in development and across requests in a warm function.
const globalForDb = globalThis as unknown as { wordGamePool?: pg.Pool };

function getPool(): pg.Pool {
  if (!globalForDb.wordGamePool) {
    const connectionString = process.env.DATABASE_URL || process.env.POSTGRES_URL;
    if (!connectionString) throw new Error("DATABASE_URL is not set");
    const pool = new pg.Pool({ connectionString, max: 5, idleTimeoutMillis: 10_000 });
    // An idle connection dropped by the database must not crash the process.
    pool.on("error", (error) => console.error("Idle database connection failed", error));
    globalForDb.wordGamePool = pool;
  }
  return globalForDb.wordGamePool;
}

export async function query<T extends pg.QueryResultRow>(
  text: string,
  values: unknown[] = [],
): Promise<T[]> {
  return (await getPool().query<T>(text, values)).rows;
}

export async function transaction<T>(run: (client: pg.PoolClient) => Promise<T>): Promise<T> {
  const client = await getPool().connect();
  try {
    await client.query("BEGIN");
    const result = await run(client);
    await client.query("COMMIT");
    return result;
  } catch (error) {
    await client.query("ROLLBACK").catch(() => {});
    throw error;
  } finally {
    client.release();
  }
}
