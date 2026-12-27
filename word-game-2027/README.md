# משחק המילים 2027

A Hebrew (RTL) web game. Each player gets one forbidden word for 2027, locked to their name. Registration closes when the game starts.

Next.js (App Router) and PostgreSQL. No other services.

## Run locally

Needs Node 22+ and a Postgres database.

```bash
cd word-game-2027
npm install
cp .env.example .env.local   # fill in DATABASE_URL and the OWNER_* values
npm run db:setup             # creates the tables; safe to run again
npm run dev                  # http://localhost:3000
```

## Environment variables

| Variable | Meaning |
| --- | --- |
| `DATABASE_URL` | Postgres connection string. `POSTGRES_URL` also works. |
| `OWNER_FIRST_NAME`, `OWNER_LAST_NAME`, `OWNER_PASSWORD` | The owner account. The first name and password are required for the owner panel to exist. The last name may be empty. |
| `GAME_STARTS_AT` | Game start and registration cutoff, as local time. Default `2027-01-01T00:00:00`. |
| `GAME_TIMEZONE` | Time zone of `GAME_STARTS_AT`. Default `Asia/Jerusalem`. |
| `ALLOW_CUTOFF_OVERRIDE` | `true` lets the owner force registration open or closed, for testing. Always ignored when `VERCEL_ENV=production`. |

## Deploy to Vercel

1. Import the repository and set **Root Directory** to `word-game-2027`.
2. Add a Postgres database from the Vercel Marketplace (Neon sets `DATABASE_URL` for you).
3. Add the three `OWNER_*` variables. Leave `ALLOW_CUTOFF_OVERRIDE` out of Production.
4. Deploy. The build creates the tables before it builds the app.

Give Preview deployments their own database. A preview with the override switched on writes to whatever database it is connected to.

Supabase works too. If the connection fails on its certificate, add `?uselibpqcompat=true&sslmode=require` to the URL.

## The owner

Set the `OWNER_*` variables, then use **התחברות** on the home page with exactly those details. The account is created on first sign-in, and a **ניהול המשחק** link leads to `/owner`.

- The owner's name can't be registered by anyone else. If somebody took it before you set the variables, your first sign-in takes the account over, including any word it has, and signs them out.
- To change the owner's own name, change `OWNER_FIRST_NAME` and `OWNER_LAST_NAME`, redeploy and sign in with the new name. The account and its word are kept.
- To change the password, change `OWNER_PASSWORD`, redeploy and sign in. That signs out the owner's other sessions.
- The owner can play like anyone else, and appears on the board only once they have a word.
- The owner can change or assign any player's word at any time, including after the cutoff, and can disqualify or reinstate players.
- **לשנות שם** renames a player. They sign in with the new name from then on, with the same password.
- **למחוק מילה** removes a player's word. While registration is open they can draw again and get a different one. After the cutoff they can't draw, so the owner has to assign a word.
- **לאפס סיסמה** gives a player who forgot their password a new random one. It is shown once, so send it to them privately. It signs out their devices, and it stays their password. The owner's own password comes only from `OWNER_PASSWORD`.
- **לחסום IP** blocks the address the player last visited from. Everyone on that network loses access until you lift the block, except the owner, who can always sign in. It doesn't stop somebody who switches to another network, such as mobile data. An address the owner is using at that moment can't be blocked. The player it was aimed at is hidden from the board until the block is lifted, even if they switch networks. Others who share the address stay on it. The word and the disqualification status don't change.
- Every action is saved in `owner_actions`.

## How the rules are enforced

- **Cutoff:** a word can be claimed through 31.12.2026 23:59:59 in Jerusalem. The check uses the database clock, inside the same SQL statement that writes the word, so browser clocks don't matter. Sign-up closes at the same moment.
- **Names:** the full name must be unique, and the last name is optional. Signing in needs the same name that was used to sign up.
- **One word each:** the word is saved the moment the player presses the button. The API withholds it until the 30 seconds are over, and refreshing the page resumes the same draw. A draw that starts before midnight finishes after it.
- **No repeats:** words are drawn from those nobody has. Repeats start only after every word in `lib/words.ts` is taken.
- **IP addresses:** the last address of each player is stored in `players.last_ip` for blocking, and only the owner sees it. It comes from the `x-real-ip` and `x-forwarded-for` headers, which Vercel sets itself. Behind another proxy, make sure visitors can't set them.
- **Passwords** are hashed with scrypt, sessions are HTTP-only cookies, and repeated wrong passwords are blocked for 15 minutes.

The board and word tabs refresh every 10 seconds.

## Where to change things

| What | Where |
| --- | --- |
| Word pool | `lib/words.ts` |
| Rules text | `components/Rules.tsx` |
| Draw length | `REVEAL_SECONDS` in `lib/game.ts` and `DURATION` in `components/Ceremony.tsx` |
| Colours and type | top of `app/globals.css` |

## Tests

```bash
npm run build
TEST_DATABASE_URL=postgres://… npm test
```

The tests start the built app against a real Postgres database, in temporary schemas whose names start with `t_`, that they drop and recreate. Use a test database.
