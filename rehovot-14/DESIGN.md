# Design direction

Reading this as: a single-purpose tracker for someone at a bus stop in Rehovot, phone in one hand, in a cut-orange visual language, dial ENERGY 2 / RHYTHM 2 / MOTION 2.

The owner chose the first screen: the loop dial, with your stop at the top, buses circling towards it, and the minutes in the middle. Everything else follows from that choice and from the subject.

## The idea

Line 14 is a loop of about 50 minutes in a city whose emblem carries oranges. A loop cut into 5-minute pieces has about ten of them, and so does an orange. The dial is a cut orange, and the segments still full are the time left to wait. When the bus reaches you, the orange is empty.

- The outer ring is the road. One full turn is one full loop, measured in minutes, so equal distances on the ring are equal waits.
- The ring turns the way the bus really drives: 14 counter-clockwise, 14א clockwise.
- The leaf at the top is your stop. The gap in the ring is Weisgal Center, where every trip starts and ends.
- Bright segments mean a bus that is sending its position. Pale segments mean the number comes from the timetable. The word in the middle says the same.

## Decisions and reasons

| Decision | Reason |
| --- | --- |
| Deep leaf green field behind the dial | It is what an orange hangs in, and the orange reads at 4.9:1 on it |
| One accent, peel orange, for the wait and the bus you are waiting for | The eye should land on the answer; every other bus is dark |
| White page under the green field, green-black at night | Stop names and times are for reading, so they get plain contrast |
| Follows the phone's light or dark setting, with a switch in the footer | People use this in noon sun and at a dark stop |
| Rubik for everything | Drawn for Hebrew and Latin together, so a stop's two names carry equal weight; its blunt corners match the segments |
| Every stop shows its English name, Hebrew name and number | The pole outside shows Hebrew and the number |
| 14א is set right to left, letter on the left | That is how the sign on the bus reads |
| Each direction is described by the next landmark after your stop | On a loop there is no last stop to name |
| Dial and stop stay in view on wide screens while the map and lists scroll | The minutes are the reason the page is open |
| Our own street map instead of tiles | Same colours as the page, works when a tile server does not, and nobody's location goes to a third party |
| Dotted green areas on the map | Orchards, drawn the way printed maps draw them, from the real land-use data |
| Round corners only on things that are round in life: segments, stops, bus plates | Panels, rows and the map stay square, so round means "part of the line" |
| Motion only where something moved: buses along the ring, segments emptying, the map changing view | All of it stops under reduced motion |

## Colours

| Name | Light | Dark | Used for |
| --- | --- | --- | --- |
| Grove | `#12402B` | `#0B2C1D` | Field behind the dial |
| Line | `#12402B` | `#7FCFA0` | The route on the map and in the stop list |
| Peel | `#FF8A1F` | `#FF8A1F` | Wait segments, the bus you are waiting for |
| Pale peel | `#FFC48A` | `#FFC48A` | Wait segments that come from the timetable |
| Location blue | `#1F6FEB` | `#1F6FEB` | You, on the map only: the colour every map uses for this |
| Pith | `#FFFFFF` | `#FFF1E0` | The inside of the orange |
| Paper | `#FFFFFF` | `#0A1711` | Page under the field |
| Ink | `#10241A` | `#EAF3EC` | Text |

## Words

Short, plain, sentence case. Say where a number comes from. When something fails, say what still works and what happens next. No em dashes.
