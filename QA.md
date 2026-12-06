# Judge Q&A: 10 likely questions

Ash: answers 1, 2, 4 and 6 describe your code. Read them against the final build before 4:00 and fix anything that's off.

**1. Why is there no LLM in the core path?**
The verdict comes from fixed rules over tool results, so the same inputs always give the same answer and every number traces to a call in the log. An LLM in that path could invent a saving, and the house rule is no hallucinated savings.

**2. What does VERIFIED mean on your screen?**
A verification tool call returned that fact during this run, and the chip opens to show the source and the time. Everything else carries a weaker label: GROUNDED, ATHLETE_DATA, SELF_REPORTED, PAGE_DATA, HEURISTIC or UNVERIFIED.

**3. Are you allowed to use Strava data like this?**
We read only the signed-in athlete's own gear and runs, and show them only to that athlete on their own screen. It sits in a 15-minute local cache, never goes to any AI model, and is never combined with anyone else's data.

**4. What happens when you hit `rate_capped`?**
The run keeps going without new promo checks. A banner says the cap was hit, the deal card says no code was tested, and that item lands in "What we couldn't verify". We never reuse an old result as if it were fresh.

**5. Why would a shopping tool say WAIT?**
Because the runner's question is "do I need shoes yet", and the mileage answers it. If the pair has 150 miles left, a sale today costs you money you didn't need to spend this month. Telling people that is why they'd trust the BUY NOW.

**6. How do you use all 5 deals tools?**
`axioms_resolve_checkout` finds the merchant and its offers with reveal links. `get_merchant_verification` tells us how recently its codes were tested, which feeds the ranking. `get_merchant_codes` lists the codes, `verify_promo_code` checks the one we'd recommend, and `report_code_outcome` sends back what happened at checkout.

**7. What couldn't you verify?**
Whether a code applies to this exact shoe, since exclusions aren't always in the proof. The final price after the code, so we show the page price and stop there. And any merchant the tools don't know. All of it is listed in the footer panel on every run.

**8. Where does the price come from, and how fresh is it?**
From the store's own product page, read at run time from the JSON-LD the store publishes, with the timestamp shown next to it. If the page gives no price we show none. Some big stores block plain requests, and for those we say "price unavailable".

**9. How do you decide when a shoe is done?**
A mileage range, labeled HEURISTIC, because shoes don't die at an exact number. We project the date from the runner's last 4 weeks on that pair. Body weight, surface and how the shoe feels aren't in the model yet, and the verdict card says what would change it.

**10. What's next?**
A watch on your shoe: MileCheck re-checks as your miles climb and tells you the week a verified price shows up. Then more gear with a wear clock, like tires and chains for cyclists.
