<!-- record: {"title": "How Long Will a Power Station Run a Refrigerator? A Worked Calculator Guide", "slug": "how-long-will-a-power-station-run-a-refrigerator-a-worked-calculator-guide", "publication": "power-station-weekly", "status": "published", "created_at": "2026-10-16T04:38:15+00:00", "published_at": "2026-10-22T04:23:29+00:00", "meta_description": "Step-by-step formula to estimate how long a portable power station runs your fridge, with worked run-time examples and the surge and heat caveats that shrink real numbers.", "factcheck_verdict": "pass", "open_issues": 0} -->
# How Long Will a Power Station Run a Refrigerator? A Worked Calculator Guide

The honest answer depends on how much energy your fridge uses in a day, not on the big wattage number stamped on its back. Using published efficiency data and Jackery's own run-time formula, our worked examples land here:

- A typical ENERGY STAR full-size fridge gets roughly **16 hours** from a ~1 kWh power station.
- The same fridge gets about **31 hours** from a ~2 kWh unit and about **54 hours** from a ~3.6 kWh unit.
- A compact fridge stretches those numbers roughly two to three times.

Those are on-paper estimates. Startup surge, inverter overhead and hot weather all shrink them. Below is the method, step by step, so you can plug in your own fridge.

## The one formula you need

Jackery publishes this run-time formula: [Working Hours = capacity in Wh × 0.85 ÷ operating wattage](https://www.jackery.com/blogs/buying-advice/can-jackery-power-a-furnace). The 0.85 accounts for power loss.

The catch is the 'operating wattage' part. A fridge doesn't draw power nonstop. As TCNJ's energy guide explains, refrigerators are always 'on' but [cycle on and off as needed to hold their interior temperature](https://energy.tcnj.edu/help/estimate-your-energy-use-at-home/). So the number to divide by is the fridge's **average** draw over a full day:

**Run time (hours) = battery Wh × 0.85 ÷ fridge's average watts**

You get average watts from daily energy use. That's step one.

## Step 1: Find your fridge's daily energy use

### Method A (best): Use the annual kWh rating

If your fridge is in ENERGY STAR's database, it has a tested annual energy figure. One listed compact refrigerator, for example, is rated at [213 kWh per year, against a 238 kWh/yr federal standard](https://www.energystar.gov/productfinder/product/certified-residential-refrigerators/details/2210399). Some compacts go much lower. ENERGY STAR lists a [Liebherr UR3750 (4.7 cu ft) at 115 kWh/yr and a Fisher & Paykel RS2435SB* (4.6 cu ft) at 106 kWh/yr](https://www.energystar.gov/productfinder/product/certified-residential-refrigerators/results).

Convert annual kWh to daily watt-hours like this:

**kWh per year × 1,000 ÷ 365 = Wh per day**

For the 213 kWh compact: 213 × 1,000 ÷ 365 ≈ **584 Wh per day**.

For full-size fridges, BKV Energy, a retail electricity provider, analyzed [2,450 ENERGY STAR-certified refrigerators at least 60 inches tall and found an average of 493 kWh per year](https://bkvenergy.com/blog/how-much-electricity-does-refrigerator-use/). By style, it found averages of [286 kWh for freezerless models, 381 for top-freezer, 563 for bottom-freezer and 636 for side-by-side](https://bkvenergy.com/blog/how-much-electricity-does-refrigerator-use/).

### Method B: Nameplate watts × duty cycle

No rating? Virginia Tech Extension says wattage is usually [stamped on the bottom or back of the appliance or on its nameplate](https://www.pubs.ext.vt.edu/2901/2901-9014/2901-9014.html). If only amps are listed, you can measure current with a clamp-on ammeter. Most US appliances run on 120 volts, so watts ≈ amps × 120.

To account for cycling, Virginia Tech's guidance says to [divide the total time the fridge is plugged in by three](https://www.pubs.ext.vt.edu/content/dam/pubs_ext_vt_edu/2901/2901-9014/BSE-301.pdf) to estimate the hours it actually runs at full wattage. Over 24 hours, that means about 8 hours of compressor time.

Honda's generator table lists a refrigerator at [200 running watts](https://powerequipment.honda.com/generators/generator-power-management). Here's the math:

- **Running a third of the time:** 200 W × 8 h = **1,600 Wh per day**
- **Running half the time (a cautious stress case):** 200 W × 12 h = **2,400 Wh per day**

We include the half-time case as a buffer for hot days and frequent door openings. We found no field study that pins down how much duty cycle actually rises in those conditions.

### Why nameplate numbers can mislead

Nameplate and generator-chart figures are built for sizing, not for estimating energy use. Virginia Tech's typical-wattage list gives [725 W for a 16 cu ft frost-free refrigerator](https://www.pubs.ext.vt.edu/2901/2901-9014/2901-9014.html). Run that through the divide-by-three rule and you get 5,800 Wh per day. That's more than four times BKV's ENERGY STAR full-size average. A Florida co-op's generator worksheet uses [700 running watts for a refrigerator/freezer](https://www.lcec.net/wp-content/uploads/Wattage-Worksheet.pdf), and those figures are deliberately conservative.

By contrast, BKV estimates an average full-size fridge draws [roughly 168 W while the compressor runs](https://bkvenergy.com/blog/how-much-electricity-does-refrigerator-use/). That's close to Honda's 200 W and Queensland's [180 W normal running](https://www.electricalsafety.qld.gov.au/powering-appliances-generators). Use a measured annual figure whenever you can.

## Step 2: Convert to average watts

Divide daily watt-hours by 24. All figures below are our arithmetic from the cited inputs:

| Fridge profile | Daily energy | Average draw |
|---|---|---|
| Compact (213 kWh/yr) | ~584 Wh | ~24 W |
| Top-freezer average (381 kWh/yr) | ~1,044 Wh | ~43 W |
| Full-size ENERGY STAR average (493 kWh/yr) | ~1,351 Wh | ~56 W |
| Side-by-side average (636 kWh/yr) | ~1,742 Wh | ~73 W |
| 200 W fridge, runs 1/3 of the time | ~1,600 Wh | ~67 W |
| 200 W fridge, runs 1/2 of the time | ~2,400 Wh | ~100 W |

Our ~56 W full-size figure matches BKV's own estimate of [about 56 W continuous](https://bkvenergy.com/blog/how-much-electricity-does-refrigerator-use/).

## Step 3: Work out usable battery energy

Multiply rated capacity by 0.85. We used Jackery models because they're the only capacities we've verified. The same math works for any brand: just swap in the capacity from its spec sheet.

| Power station | Rated capacity | Usable at ×0.85 |
|---|---|---|
| Explorer 1000 v2 | [1,070 Wh](https://www.jackery.com/blogs/buying-advice/can-jackery-power-a-circular-saw) | ~910 Wh |
| Explorer 1000 Plus | [1,264 Wh](https://www.jackery.com/blogs/buying-advice/can-jackery-power-a-circular-saw) | ~1,074 Wh |
| Explorer 2000 Plus | [2,042.8 Wh](https://www.jackery.com/blogs/buying-advice/can-jackery-power-a-circular-saw) | ~1,736 Wh |
| HomePower 3600 Plus | [3,584 Wh](https://www.jackery.com/blogs/buying-advice/how-long-will-a-jackery-run-a-refrigerator) | ~3,046 Wh |

## Step 4: Estimate run time

Divide usable Wh by average watts. Again, this is our own arithmetic, rounded:

| Fridge profile | ~1,070 Wh | ~1,264 Wh | ~2,043 Wh | ~3,584 Wh |
|---|---|---|---|---|
| Compact (~24 W avg) | ~37 h | ~44 h | ~71 h | ~125 h |
| Top-freezer (~43 W avg) | ~21 h | ~25 h | ~40 h | ~70 h |
| Full-size average (~56 W avg) | ~16 h | ~19 h | ~31 h | ~54 h |
| Side-by-side (~73 W avg) | ~12.5 h | ~15 h | ~24 h | ~42 h |
| 200 W fridge, 1/3 duty | ~13.6 h | ~16 h | ~26 h | ~46 h |
| 200 W fridge, 1/2 duty | ~9.1 h | ~10.7 h | ~17 h | ~30 h |

In plain English:

- **~1 kWh units** can carry a compact fridge for about a day and a half on paper. They can get an efficient full-size fridge through an overnight outage.
- **~2 kWh units** take most full-size fridges through about a day.
- **~3.6 kWh units** stretch an average full-size fridge past two days on paper.

## Why your real number will be lower

### Startup surge can stop the fridge from starting at all

Compressors pull a big burst of power to start. Honda lists [1,600 starting watts vs. 200 running](https://powerequipment.honda.com/generators/generator-power-management). Queensland's regulator says [around 1,800 starting watts](https://www.electricalsafety.qld.gov.au/powering-appliances-generators). The LCEC worksheet allows [2,200 additional starting watts](https://www.lcec.net/wp-content/uploads/Wattage-Worksheet.pdf).

If the power station's inverter can't supply that surge, the fridge may not start, no matter how much battery is left. Check the surge rating on the specific model's spec sheet before you buy. Honda also advises [starting high-surge appliances at different times](https://powerequipment.honda.com/generators/generator-power-management), so don't plug the fridge in at the same moment as a microwave or space heater.

### Overhead the 0.85 factor may not capture

The 0.85 covers conversion loss. Other drains come out of the same battery:

- the inverter's own draw while the compressor is idle
- any low-battery cutoff that holds energy in reserve
- anything else you plug in

We couldn't find per-model figures for these, so treat the table as a ceiling, not a promise.

### Heat and door openings

ENERGY STAR ratings come from standardized testing. We found no reliable source on how much higher real use runs in a hot garage or a summer outage. Assume it's worse, and lean on the half-duty row when it's hot.

## Why Jackery's own tables look so much shorter

Jackery's fridge tables assume the fridge draws a fixed wattage nonstop. For the HomePower 3600 Plus, it estimates [1.04 days at 100 W, 18.0 h at 150 W, 13.7 h at 200 W and 9.5 h at 300 W](https://www.jackery.com/blogs/buying-advice/how-long-will-a-jackery-run-a-refrigerator). For a 100 W single-door fridge, it lists [7.6 hours on the 1000 v2 and 8.8 hours on the 1000 Plus](https://www.jackery.com/blogs/buying-advice/how-long-will-a-jackery-run-a-refrigerator). Elsewhere, Jackery says the 1000-class units may be [limited to 1–9 hours depending on fridge size](https://www.jackery.com/blogs/buying-advice/can-jackery-power-refrigerators-and-freezers).

These are cautious numbers, and some don't match Jackery's own formula. For example, 1,070 Wh × 0.85 ÷ 100 W works out to about 9.1 hours, not 7.6. Meanwhile, Jackery also markets the 3600 Plus as offering ['up to 14 days of fridge backup'](https://www.jackery.com/blogs/buying-advice/can-jackery-power-refrigerators-and-freezers). We couldn't confirm the assumptions behind that claim, so treat it as a best case.

Our take: treat Jackery's continuous-draw tables as a cautious lower bound and our duty-cycle math as an optimistic on-paper ceiling. Plan somewhere in between, closer to the low end in hot weather.

## Who this setup is NOT for

- **Anyone wanting to wire a power station into home circuits.** Transfer switches and any home-circuit connection are a job for a licensed electrician. This guide covers plugging the fridge straight into the unit only.
- **Large side-by-side owners expecting multi-day outages.** Even a ~3.6 kWh unit gets roughly 42 hours on paper, before real-world losses.
- **Owners of old or unknown fridges.** Without a rating or a measurement, your estimate could be off by a wide margin.

## Your next step

1. Look up your fridge's annual kWh in ENERGY STAR's product finder, or read its nameplate.
2. Convert to Wh per day, then divide by 24 for average watts.
3. Multiply the power station's capacity by 0.85.
4. Divide usable Wh by average watts.
5. Cut the result for heat and overhead, and confirm the surge rating clears roughly 1,600–2,200 W.

If the number covers your typical outage with room to spare, you've found your size.

## Sources

- [Virginia Tech Extension: Estimating Appliance and Home Electronic Energy Use (PDF)](https://www.pubs.ext.vt.edu/content/dam/pubs_ext_vt_edu/2901/2901-9014/BSE-301.pdf)
- [Virginia Tech Extension: Estimating Appliance and Home Electronic Energy Use (HTML)](https://www.pubs.ext.vt.edu/2901/2901-9014/2901-9014.html)
- [TCNJ Energy: Estimate Your Energy Use at Home](https://energy.tcnj.edu/help/estimate-your-energy-use-at-home/)
- [Honda Power Equipment: Generator Power Management](https://powerequipment.honda.com/generators/generator-power-management)
- [Electrical Safety Office Queensland: Powering appliances with generators](https://www.electricalsafety.qld.gov.au/powering-appliances-generators)
- [LCEC Wattage Worksheet (PDF)](https://www.lcec.net/wp-content/uploads/Wattage-Worksheet.pdf)
- [ENERGY STAR Certified Refrigerators – compact refrigerator detail](https://www.energystar.gov/productfinder/product/certified-residential-refrigerators/details/2210399)
- [ENERGY STAR Certified Refrigerators – results](https://www.energystar.gov/productfinder/product/certified-residential-refrigerators/results)
- [BKV Energy: How Much Electricity Does a Refrigerator Use?](https://bkvenergy.com/blog/how-much-electricity-does-refrigerator-use/)
- [Jackery: How Long Will a Jackery Run a Refrigerator](https://www.jackery.com/blogs/buying-advice/how-long-will-a-jackery-run-a-refrigerator)
- [Jackery: Can Jackery Power Refrigerators and Freezers?](https://www.jackery.com/blogs/buying-advice/can-jackery-power-refrigerators-and-freezers)
- [Jackery: What Can Jackery 1000 Run?](https://www.jackery.com/blogs/buying-advice/what-can-jackery-1000-run)
- [Jackery: Can Jackery Power a Furnace?](https://www.jackery.com/blogs/buying-advice/can-jackery-power-a-furnace)
- [Jackery: Can Jackery Power a Circular Saw?](https://www.jackery.com/blogs/buying-advice/can-jackery-power-a-circular-saw)

<!-- data: {"seo": {"title_tag": "How Long Will a Power Station Run a Refrigerator?", "meta_description": "Step-by-step formula to estimate how long a portable power station runs your fridge, with worked run-time examples and the surge and heat caveats that shrink real numbers.", "primary_keyword": "how long will a power station run a refrigerator", "secondary_keywords": ["portable power station run time calculator", "power station fridge run time", "fridge kWh per year", "run time formula watt-hours", "refrigerator average watts", "refrigerator surge watts", "solar generator refrigerator"], "internal_links": [], "faq": [{"question": "How long will a 1 kWh power station run a typical full-size fridge?", "answer": "Using the article's worked example, a typical ENERGY STAR full-size fridge gets roughly 16 hours from a power station rated around 1 kWh. Real results will be shorter once startup surge, inverter losses and hot weather are included."}, {"question": "What formula should I use to estimate fridge run time?", "answer": "Use run time in hours = battery watt-hours × 0.85 ÷ the fridge's average watts. The 0.85 accounts for roughly 15% lost converting battery DC power to household AC. Average watts should come from the fridge's daily energy use, since a fridge cycles on and off rather than running continuously."}, {"question": "Why shouldn't I use the fridge's nameplate wattage in the calculation?", "answer": "Nameplate and generator-chart wattages are meant for sizing equipment, not estimating energy use. The article shows that a 725 W figure for a 16 cu ft fridge, run through the divide-by-three rule, implies about 5,800 Wh per day, more than four times the ENERGY STAR full-size average. An annual kWh rating from ENERGY STAR is the better starting point."}], "newsletter_blurb": "How long will a power station really keep your fridge cold? Hint: ignore the big wattage number on the back. We walk through a simple four-step formula using ENERGY STAR data and Jackery's own math. On paper, an average full-size fridge gets roughly 16 hours from a ~1 kWh unit and about 54 hours from a ~3.6 kWh unit. Plus: why startup surge can keep a fridge from starting at all, and why Jackery's own tables look so much shorter."}, "distribution": {"posts": [{"channel": "reddit", "community": "r/preppers", "text": "Quick math check for anyone sizing a power station for a fridge during outages. The fridge's wattage sticker is the wrong number to use. A full-size ENERGY STAR fridge averages roughly 1.3 kWh a day, because the compressor cycles on and off. Run time is about battery Wh x 0.85 / average watts, and average watts is daily Wh divided by 24. So a ~1 kWh unit gives roughly 16 hours on paper, and a ~2 kWh unit roughly 31 hours. Startup surge, hot weather and frequent door openings all cut into that, so plan with some margin. Best input is the annual kWh figure on the EnergyGuide label or in the ENERGY STAR database. If you only have nameplate watts, a common rule of thumb is to assume the compressor runs about a third of the day. I can share the full worked calculator if mods allow links."}, {"channel": "reddit", "community": "r/GoRVing", "text": "If you're thinking about running your RV fridge off a portable power station, the number that matters is daily energy use, not the big wattage on the label. A compact fridge can use a few hundred watt-hours a day, while a full-size residential fridge can use over 1 kWh. Take the battery's watt-hours, multiply by about 0.85 for inverter losses, and divide by the fridge's average watts (daily Wh / 24). That gives a realistic run time. Add margin for hot days and for the fridge running more when you open the door a lot. Check the fridge's energy rating before you buy, because that will tell you more than the power station's marketing."}, {"channel": "youtube-shorts", "community": "", "text": "How long will a power station run your fridge? Don't use the wattage sticker. Use daily energy. A typical full-size ENERGY STAR fridge uses about 1.3 kilowatt-hours a day because it cycles. Take the battery's watt-hours, multiply by 0.85, then divide by the fridge's average watts, which is daily watt-hours divided by 24. A 1 kilowatt-hour battery gives about 16 hours. A 2 kilowatt-hour battery gives about 31 hours. Hot weather and door openings reduce that, so leave some buffer. For the full worked math, check the full article on Power Station Weekly."}]}, "factcheck": {"verdict": "pass", "issues": []}} -->
