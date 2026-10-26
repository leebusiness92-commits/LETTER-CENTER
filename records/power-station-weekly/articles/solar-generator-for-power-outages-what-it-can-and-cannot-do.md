<!-- record: {"title": "Solar Generator for Power Outages: What It Can and Cannot Do", "slug": "solar-generator-for-power-outages-what-it-can-and-cannot-do", "publication": "power-station-weekly", "status": "published", "created_at": "2026-10-26T13:06:51+00:00", "published_at": "2026-10-26T13:13:26+00:00", "meta_description": "Real solar recharge math for outage kits: panel watts x sun hours x efficiency, how many cloudy days a refill takes, and which loads a kit can carry.", "factcheck_verdict": "pass", "open_issues": 0} -->
# Solar Generator for Power Outages: What It Can and Cannot Do

A solar generator is a portable power station (a battery with built-in outlets) plus one or more folding solar panels. During an outage it can keep a modem, phones, lights, fans and a laptop going for days, and if you manage it carefully it can keep food cold. It cannot run your house. The gap between those two comes down to two numbers: how many watt-hours the battery holds, and how many watt-hours the panels can put back each day.

This guide walks through both, using real spec figures and simple arithmetic you can redo for your own kit.

## The three numbers that matter

- **Watts (W)** measure how fast a device uses power at a given moment. A laptop might draw 50 W.
- **Watt-hours (Wh)** measure energy over time. A 50 W laptop running for 2 hours uses 100 Wh.
- **Battery capacity (Wh)** is the size of the tank. For example, a [retail listing for the Jackery Explorer 1000 v2](https://slickdeals.net/f/19206622-jackery-explorer-1000-v2-new-version-1500-watts-portable-power-station-1-solar-panels-included-in-black-21-0009-000139-449) gives it 1070Wh of battery capacity and 3000W peak and 1500W running output.

The running (continuous) watt rating tells you the biggest load you can plug in. The Wh rating tells you how long you can keep it running. Virginia Cooperative Extension gives the basic energy formula: [wattage x hours used per day / 1000 = kilowatt-hours per day](https://pubs.ext.vt.edu/2901/2901-9014/2901-9014.html). For battery planning, skip the divide-by-1000 and stay in watt-hours.

## Solar recharge math: panel watts x peak sun hours x efficiency

The panel rating on the box is what the panel makes in ideal test conditions. Your daily harvest is roughly:

**Daily Wh into the battery = panel watts x peak sun hours x efficiency**

### Peak sun hours

A peak sun hour is one hour of full-strength sunlight. A day with long but weak winter light might add up to only a couple of peak sun hours, while a clear summer day adds up to many more. Location and season matter a lot. The U.S. Department of Energy notes that Denver, near 40 degrees latitude, gets [nearly three times more solar energy in June than in December](https://www.energy.gov/eere/solar/solar-radiation-basics). Weather matters even more: the same DOE page says clouds can block [up to 100% of direct-beam sunlight on thick, cloudy days](https://www.energy.gov/eere/solar/solar-radiation-basics), compared with about 10% on clear, dry days.

To see what your own location gets, plug your address into [NREL's PVWatts calculator](https://pvwatts.nlr.gov/pvwatts.php), which [estimates the electricity production of a grid-connected PV system from a few simple inputs](https://www.osti.gov/biblio/1158421). It is built for grid-connected systems, not portable kits, but its location-specific estimates are a good reality check on month-by-month sunlight.

### Efficiency

Panels never deliver their full rating all day. Even for a carefully installed rooftop system, PVWatts uses a [default of 14% system losses](https://pvwatts.nlr.gov/pvwatts.php). The open-source pvlib documentation lists the PVWatts loss categories, including [soiling 2%, shading 3%, mismatch 2%, wiring 2%, connections 0.5%, light-induced degradation 1.5%, nameplate rating 1% and availability 3%](https://pvlib-python.readthedocs.io/en/stable/reference/generated/pvlib.pvsystem.pvwatts_losses.html), combined multiplicatively. Those defaults multiply out to about 14%. Note that this list does not cover charging a battery.

A folding panel propped on a lawn chair, plus the station's charge electronics, usually does worse. The manufacturer's own charge-time claims give a useful clue. The Jackery listing says the 1070Wh unit charges [in 15 hours with a single 100W panel, or 3.8 hours with two 200W panels](https://slickdeals.net/f/19206622-jackery-explorer-1000-v2-new-version-1500-watts-portable-power-station-1-solar-panels-included-in-black-21-0009-000139-449). Work that backward: 1070 Wh / (100 W x 15 h) is about 0.71, and 1070 Wh / (400 W x 3.8 h) is about 0.70. So even the advertised best case implies roughly 70% of the panel rating ends up in the battery. **We use 0.7 as the planning factor below, and treat it as optimistic.**

### Worked example

A 200 W panel on a clear day with 5 peak sun hours:

200 W x 5 h x 0.7 = **700 Wh per day**

That refills about two-thirds of a 1070 Wh battery. With two 200 W panels (400 W), the same day yields about 1400 Wh, enough for a full refill.

## How many sunny days does a cloudy outage need?

Outages often come with storms, and storms come with clouds. The table below shows how long it takes to refill a 1070 Wh battery from empty at different daily sun levels, using the 0.7 factor. The sun-hour values are examples, not forecasts; check PVWatts for your area and season.

| Daily peak sun hours | 100 W panel | 200 W panel | 400 W of panels |
|---|---|---|---|
| 5 (clear summer day) | about 3 days | about 1.5 days | under 1 day |
| 3 (hazy or short day) | about 5 days | about 2.5 days | about 1.3 days |
| 1 (heavy overcast) | about 15 days | about 7.6 days | about 3.8 days |

The takeaway: under heavy clouds a single 100 W panel may add only about 70 Wh a day (100 W x 1 h x 0.7). That is enough to run a 50 W laptop for under an hour and a half, or a 10 W clock radio for about 7 hours, but not much more. If you live somewhere with gray winters, or you want to ride out multi-day storms, plan on more panel watts than the bundle includes, and enter the outage with a full battery.

A practical habit: if your station displays incoming solar watts, check it at midday during a cloudy outage. If it reads 40 W from a 200 W panel, you know your real harvest and can budget from there.

## Which loads a typical kit can actually carry

The wattages below are typical nameplate figures from [Virginia Cooperative Extension](https://pubs.ext.vt.edu/2901/2901-9014/2901-9014.html). Your devices may differ, so check labels or measure with a plug-in usage meter. Run times are the 1070 Wh battery divided by the load, before inverter losses, so real numbers will be somewhat shorter.

### Easy: small, steady loads

- **Laptop, 50 W:** about 21 hours.
- **Flat-screen TV, 120 W:** about 9 hours.
- **Ceiling fan, 65-175 W:** about 6 to 16 hours.
- **Clock radio, 10 W:** effectively days.

These are where a solar generator shines. A 200 W panel's 700 Wh good-sun day covers about 3 hours each of a laptop, a fan at the 65 W low end and a TV ((50 + 65 + 120) W x 3 h = 705 Wh), on every day with that much sun.

### Manageable with a plan: the refrigerator

The extension guide lists a 16-cubic-foot frost-free refrigerator at [725 W, and notes that refrigerators cycle on and off, so you can estimate run time by dividing plugged-in time by three](https://pubs.ext.vt.edu/2901/2901-9014/2901-9014.html). That works out to an average of about 242 W, or about 4.4 hours per 1070 Wh. Treat that as a cautious worst case; a newer fridge may draw less, which is why measuring matters.

You do not need to run the fridge nonstop. [Ready.gov says a refrigerator keeps food cold for about four hours and a full freezer holds its temperature for about 48 hours](https://www.ready.gov/power-outages) with the doors closed. Running the fridge in blocks, then letting it coast, stretches a battery much further than leaving it plugged in.

### Short bursts only

- **Microwave, 750-1100 W** and **coffee maker, 900-1200 W:** fine for a few minutes. Five minutes at 1100 W uses about 92 Wh.
- **Dehumidifier, 785 W:** about 1.4 hours per full battery.

### Not realistic

- **Portable space heater, 750-1500 W:** about 0.7 to 1.4 hours per full battery. Heat is the fastest way to drain a station.
- **Clothes dryer, 1800-5000 W** and **40-gallon water heater, 4500-5500 W:** beyond a 1500 W-output station entirely.

### Hardwired loads: call an electrician

The extension guide lists a [furnace fan at 750 W and a deep-well water pump at 250-1100 W](https://pubs.ext.vt.edu/2901/2901-9014/2901-9014.html). These are usually wired into the house, not plugged in. Powering them from a station requires a transfer switch or similar connection. **That work belongs to a licensed electrician.** Never try to feed power into a home circuit through an outlet; leave any connection to home wiring to the electrician.

## Safety notes

Unlike a gas generator, a battery station does not burn fuel. If you also own a fuel generator, Ready.gov says generators and fuel should be used outdoors and [at least 20 feet away from windows, doors and attached garages](https://www.ready.gov/power-outages), and warns that carbon monoxide is colorless and odorless. If anyone in the home relies on powered medical equipment, Ready.gov advises you to [talk to your medical provider about a power outage plan](https://www.ready.gov/power-outages). Do not let a solar kit be the only plan for life-critical devices.

## Who a solar generator is not for

- **Whole-home backup.** If you want lights, heat, well water and the fridge on automatically, you are shopping for a larger home battery or generator with a transfer switch installed by an electrician.
- **Electric heat in winter outages.** The math above shows why: heaters empty a 1 kWh class battery in about an hour.
- **Cloudy-climate users who will not add panels.** One 100 W panel under heavy overcast may add only about 70 Wh a day, so refilling a 1070 Wh battery could take about 15 days.

## Verdict: how to size your kit

1. **List your must-run loads** and their watts. Multiply by hours per day to get a daily Wh budget.
2. **Pick a battery** at least as large as one day of that budget, with continuous output above your biggest single load.
3. **Size panels to your worst realistic sun.** Daily Wh needed / (peak sun hours x 0.7) = panel watts. For a 700 Wh daily budget at 3 sun hours, that is about 333 W of panels.
4. **Test before the storm.** Run the kit for a weekend, watch the solar input readout if your station has one, and adjust.

Done that way, a solar generator is a quiet, fuel-free way to keep communications, light, airflow and food safety covered through a multi-day outage. Expect it to do those jobs, not to replace your utility.

## Sources

- [Slickdeals listing: Jackery Explorer 1000 v2 with solar panel](https://slickdeals.net/f/19206622-jackery-explorer-1000-v2-new-version-1500-watts-portable-power-station-1-solar-panels-included-in-black-21-0009-000139-449)
- [Virginia Cooperative Extension: Estimating Appliance and Home Electronic Energy Use (2020)](https://pubs.ext.vt.edu/2901/2901-9014/2901-9014.html)
- [U.S. Department of Energy: Solar Radiation Basics](https://www.energy.gov/eere/solar/solar-radiation-basics)
- [NREL PVWatts Calculator](https://pvwatts.nlr.gov/pvwatts.php)
- [OSTI: PVWatts Version 5 Manual (Dobos, 2014)](https://www.osti.gov/biblio/1158421)
- [pvlib documentation: pvwatts_losses](https://pvlib-python.readthedocs.io/en/stable/reference/generated/pvlib.pvsystem.pvwatts_losses.html)
- [Ready.gov: Power Outages](https://www.ready.gov/power-outages)

<!-- data: {"seo": {"meta_description": "Real solar recharge math for outage kits: panel watts x sun hours x efficiency, how many cloudy days a refill takes, and which loads a kit can carry.", "faq": [{"question": "How long does it take to recharge a 1000 Wh power station with solar?", "answer": "Use panel watts x peak sun hours x 0.7. A 200 W panel with 5 peak sun hours adds about 700 Wh, so a 1070 Wh battery takes about 1.5 clear days. Under heavy overcast (about 1 sun hour) the same panel needs about 7.6 days."}, {"question": "Can a solar generator run a refrigerator during a power outage?", "answer": "Yes, with a plan. A 725 W-rated 16 cu ft fridge averages about 242 W because it cycles, so a 1070 Wh battery runs it about 4.4 hours. Ready.gov says a closed fridge keeps food cold about four hours, so running it in blocks stretches the battery."}, {"question": "Does a 100 W solar panel produce 100 W?", "answer": "No. Real-world harvest is lower. Jackery's own charge-time claims imply about 70% of the panel rating reaches the battery, which we treat as optimistic."}, {"question": "Can a portable power station run a space heater?", "answer": "Only briefly. A 750-1500 W portable heater empties a 1070 Wh battery in about 0.7 to 1.4 hours."}, {"question": "Can I connect a power station to my home's wiring?", "answer": "Hardwired loads like furnace fans and well pumps need a transfer switch or similar connection, and that work belongs to a licensed electrician. Never feed power into a home circuit through an outlet."}], "newsletter_blurb": "A 200 W solar panel does not put 200 watts into your battery. Run the numbers honestly and a clear summer day might refill two-thirds of a 1 kWh power station, while a heavy overcast day could take a week or more. This week we show the simple recharge formula, a cloudy-day refill table, and which loads a typical solar-plus-station kit can really carry, from laptops and fans to the fridge. We also cover what belongs with a licensed electrician."}, "distribution": {"posts": [{"channel": "reddit", "community": "r/preppers", "text": "Ran the real numbers on solar recharge for outage kits. Formula: panel watts x peak sun hours x ~0.7. That 0.7 comes from working Jackery's own charge-time claims backward (1070 Wh in 15 h on a 100 W panel), so it's a best case.\n\nWhat it means for a ~1 kWh station:\n- 200 W panel, clear day (5 sun hours): ~700 Wh/day, about 1.5 days to refill\n- Same panel, heavy overcast (1 sun hour): ~140 Wh/day, about 7.6 days\n- One 100 W panel under heavy clouds: ~70 Wh/day\n\nFridge tip: a 725 W-rated fridge averages ~242 W since it cycles. Ready.gov says a closed fridge holds about 4 hours and a full freezer about 48, so run it in blocks.\n\nCheck your own sun hours with NREL's PVWatts: https://pvwatts.nlr.gov/pvwatts.php"}, {"channel": "reddit", "community": "r/SolarDIY", "text": "Quick sanity check on portable solar efficiency. PVWatts uses a 14% default system loss for rooftop systems (pvlib lists the defaults: soiling 2, shading 3, mismatch 2, wiring 2, connections 0.5, LID 1.5, nameplate 1, availability 3, multiplied together). That doesn't include battery charging.\n\nBackward-solving Jackery's advertised charge times for the Explorer 1000 v2 (1070 Wh in 15 h on 100 W, 3.8 h on 2x200 W) gives ~0.70-0.71 of panel rating actually stored. I use 0.7 as an optimistic planning factor.\n\nSizing: daily Wh needed / (sun hours x 0.7). 700 Wh/day at 3 sun hours = ~333 W of panels.\n\npvlib reference: https://pvlib-python.readthedocs.io/en/stable/reference/generated/pvlib.pvsystem.pvwatts_losses.html"}, {"channel": "reddit", "community": "r/GoRVing", "text": "For anyone sizing a portable station + panel for boondocking: plan with panel watts x peak sun hours x 0.7.\n\nOn a ~1070 Wh station:\n- 50 W laptop: ~21 hours\n- 120 W TV: ~9 hours\n- 65-175 W fan: ~6-16 hours\n- 1100 W microwave: 5 minutes uses ~92 Wh\n- 750-1500 W space heater: ~0.7-1.4 hours. Heat is the battery killer.\n\nA 200 W panel on a 5-sun-hour day gives ~700 Wh, roughly 3 hours each of a laptop, a 65 W fan and a TV. Gray days drop that hard: about 140 Wh from the same panel at 1 sun hour.\n\nCheck sun hours for where you're headed: https://pvwatts.nlr.gov/pvwatts.php"}, {"channel": "facebook-groups", "community": "", "text": "Thinking about a solar generator for outages? Here's the simple math. Daily energy in = panel watts x peak sun hours x about 0.7. A 200 W panel on a clear day adds about 700 Wh, around two-thirds of a 1 kWh station. On a heavy overcast day, the same panel adds about 140 Wh, so a full refill could take over a week.\n\nGood fits: laptops, phones, fans, a TV, the fridge in blocks. Poor fits: space heaters, dryers, water heaters. Anything wired into the house, like a furnace fan or well pump, needs a transfer switch installed by a licensed electrician.\n\nCheck your own sun hours here: https://pvwatts.nlr.gov/pvwatts.php"}, {"channel": "youtube-shorts", "community": "", "text": "Does a 200 watt solar panel put 200 watts in your battery? No. Use panel watts times sun hours times about 0.7. Clear summer day, 5 sun hours: about 700 watt-hours. Heavy overcast, 1 sun hour: about 140. So a 1 kWh station could take over a week to refill in storm weather. Space heater? About an hour. Laptop? Around 21 hours. Plan for cloudy days, not sunny ones. Check your sun hours: https://pvwatts.nlr.gov/pvwatts.php"}]}, "factcheck": {"verdict": "pass", "issues": []}} -->
