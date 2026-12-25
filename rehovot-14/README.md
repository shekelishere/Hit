# Bus 14, Rehovot

One web page that shows where buses 14 and 14א are right now and how many minutes until the next one reaches your stop.

Open `index.html`. It is a single file with nothing to install, and it works from any web host or straight from disk.

## What it shows

- **The dial.** Line 14 is a loop, so the ring is the whole route with your stop at the top. Buses move towards it, and the orange segments are the time left to wait, about 5 minutes each. Bright orange means the bus is sending its position. Pale orange means the time comes from the timetable.
- **The map.** The route on a street map of Rehovot, with the same buses. It can show the whole loop, your stop, or the next bus.
- **Stop by stop.** When the next bus reaches each stop.
- **The timetable** at your stop, for every day of the week.

"Nearest stop to me" uses your location to pick the closest stop and shows you on the map. The page remembers your stop. A link such as `index.html#14-31100` opens a given stop, and `#14a-31100` opens it for 14א.

## Where the data comes from

| What | Source |
| --- | --- |
| Bus positions | Ministry of Transport, through the [Open Bus Stride API](https://open-bus-stride-api.hasadna.org.il/docs) run by Hasadna |
| Route, stops, timetable | Ministry of Transport GTFS feed, stored in `src/data/route.json` |
| Travel times between stops | Past bus positions from the same API, stored in `src/data/pace.json` |
| Streets | OpenStreetMap contributors, through Overture Maps, stored in `src/data/streets.json` |

The page asks only the Stride API, about every 30 seconds while it is on screen. Your location, if you share it, stays in the browser.

## How the minutes are worked out

A position is matched to the loop using the bus's recent track, its heading and its departure time, because the route passes some streets twice. The time left is how long buses really take from there to your stop, less the age of the position. Those travel times are measured from past trips, by hour of the day, because the timetable is too optimistic. If a bus sends nothing for 7 minutes, the page stops calling it live.

## Working on it

Needs Node 22 or later. There are no dependencies, except Playwright for the browser tests.

```sh
npm run build       # src/ into index.html
npm test            # tracking logic
npm run test:page   # the page in a real browser, against a fake feed
```

When the route or timetable changes, rebuild the data and the page:

```sh
python3 tools/route_data.py
node tools/pace_data.mjs 2026-12-14 2026-12-25   # two recent weeks; takes about 15 minutes
npm run build
```

`tools/street_data.py` rebuilds the streets, which is rarely needed. The reasons behind the design are in [DESIGN.md](DESIGN.md).

Rubik is by The Rubik Project Authors, under the [SIL Open Font License](src/fonts/OFL.txt).
