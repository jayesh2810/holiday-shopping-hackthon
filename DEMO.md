# MileCheck demo script (2:30 live, 1:30 Q&A)

Ash drives and talks. Jay watches the clock and holds the backup laptop.

Before you walk up:

- Server running in LIVE mode, page open at 125% zoom, badge reads `IDLE`.
- Strava already authorized on this machine (`python scripts/strava_auth.py` done earlier today).
- One dry run finished in the last 20 minutes so you know the promo cap still has room.
- Phone hotspot on and joined as the second Wi-Fi network.
- Text in [brackets] gets read off the live screen. Never say a number from memory.

## 0:00 Hook

**Say:** "I'm Ash. I run in [shoe name from the Need card]. Every holiday sale tells me to replace them. So I built the thing that checks whether I should."

**Click:** nothing yet. Point at the product URL field.

**Say:** "This is the same shoe at Zappos. MileCheck answers one question: buy now, or wait? And it's allowed to say wait."

## 0:30 Live router and call log

**Click:** `Run MileCheck`.

**Say (as the Need card fills):** "First it reads my shoe from my own Strava. [N] miles on this pair, about [N] a week. That chip says ATHLETE_DATA, so you know where the number came from."

**Point right, at the call log.**

**Say:** "Every line here is a real call, live, with latency. Axioms grounds the claim. SimplyCodes finds the merchant and its codes. The yellow PROMO CAP tag marks the calls that spend our promo budget, and the meter above shows how much we've used."

**Say (Merchants card):** "3 retailers sell this shoe. They're ranked by what we could verify about them, and each one shows its evidence."

## 1:20 Proof capsule and one honest miss

**Point at the Deal card.**

**Say:** "Here's a code SimplyCodes verified on [date on the card]. This is the proof capsule: what was tested and when. I didn't write any of this text. It came back from the tool."

**Click:** the `VERIFIED` chip on the deal. The source and timestamp open underneath.

**Scroll to the footer panel, "What we couldn't verify".**

**Say:** "And this is the part I care about most. [Read the first item.] We couldn't verify that, so it says so. It never turns into a number in the verdict."

## 1:55 Verdict, checkout, report outcome

**Scroll to the Verdict card (or click the verdict pill in the header).**

**Say:** "Verdict: [BUY NOW / WAIT]. [Read the first 2 why bullets.] And here's what would change my mind."

If the verdict is WAIT, **say:** "A shopping tool just told me to keep my money. With [N] miles left, that's the right call."

**Click:** `Reveal code at SimplyCodes`. A new tab opens. Come straight back.

**Click:** `It worked` or `It did not work`, whichever is true. If you didn't check out, say so and skip the click.

**Say:** "That outcome goes back to SimplyCodes, so the next runner gets better evidence."

## 2:20 Roadmap, one line

**Say:** "Next: a watch on the shoe, so MileCheck pings you the week your miles and a verified price line up. Thanks."

Stop talking at 2:30.

## Break-glass plan

| What breaks | What you do | What you say |
|---|---|---|
| Venue Wi-Fi drops | Switch to the phone hotspot, press `Run again` | "Switching networks, one second." |
| Strava errors or times out | The manual form opens by itself. Type your shoe and miles, run again | "Strava's down, so I'll type my miles. Watch the chip change to SELF_REPORTED." |
| `rate_capped` banner | Keep going. The deal card will say no code was tested | "We hit the promo cap. So it tells you it couldn't test a code, and the verdict drops to UNVERIFIED on that point." |
| A store page blocks us | Pick Fleet Feet or Foot Locker from the URL dropdown, run again | "That store didn't give us a price, so we show none. Here's another retailer." |
| Axioms or SimplyCodes is down | Start the server in REPLAY mode from Ash's cassette. The badge must read `REPLAY` | "This is a recording of a real run from [time]. The badge says REPLAY so nobody mistakes it for live." |
| Laptop dies | Jay's laptop, same repo, REPLAY mode | Same line as above |
| Nothing runs at all | Show the backup screenshots (below) | "Here's the run from [time] today." |

Backup screenshots: after the last good LIVE dry run, Ash saves 4 full-page screenshots into `docs/backup/` (need, deal, verdict, footer). Take them from a LIVE or REPLAY run only.

The mock server (`mock/`) is synthetic. It never goes on the projector. If the badge reads `MOCK`, you're on the wrong port.

## Tab and window setup

1. Tab 1: MileCheck, LIVE.
2. Tab 2: empty (the reveal link lands here).
3. Terminal behind the browser, server logs visible, no keys on screen. Run `clear` first.
