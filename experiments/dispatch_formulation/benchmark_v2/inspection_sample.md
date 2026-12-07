# Inspection sample (generated): brief next to the facts it must state

## v2_wording

**v2_wording-0000/r0** (3x2, binding)

> Leaving a cargo unshipped is fine, but each cargo ships at most once. Each vessel has room for up to two cargoes. We have committed Larch to Bay. Among the acceptable plans, take the cheapest one.

facts: cover `at_most_once`, cap `2`, forbidden `[]`, required `[['Larch', 'Bay']]`, budget `None`

**v2_wording-0001/r0** (3x1, slack)

> Cost is what matters: pick the least expensive valid plan. Every cargo requires a vessel, and a single vessel suffices for each. No vessel gets a second cargo.

facts: cover `exactly_once`, cap `1`, forbidden `[]`, required `[]`, budget `None`

**v2_wording-0002/r0** (2x2, binding)

> Cost is what matters: pick the least expensive valid plan. Nettle definitely takes East. Shipping any given cargo is optional, though no cargo can go on two vessels. No vessel is to be loaded with more than a pair of cargoes. East can go on Nettle and on no other vessel.

facts: cover `at_most_once`, cap `2`, forbidden `[['Oak', 'East']]`, required `[['Nettle', 'East']]`, budget `None`

**v2_wording-0003/r0** (2x2, slack)

> Some cargoes can stay ashore. None may be double-booked onto two vessels. One cargo per vessel is the most any ship can handle. Among the acceptable plans, take the cheapest one.

facts: cover `at_most_once`, cap `1`, forbidden `[]`, required `[]`, budget `None`

## v2_distractor

**v2_distractor-0000/r0** (3x1, binding)

> Nothing prevents Hazel from carrying Reef. Each vessel can take at most one cargo. Put Reef on Thistle. Each cargo may be lifted at most once; cargoes may be left unassigned. Minimise total cost. Bunker prices are already included in the costs shown. The Reef receiver has asked for an early arrival, if possible. To repeat: Put Reef on Thistle.

facts: cover `at_most_once`, cap `1`, forbidden `[]`, required `[['Thistle', 'Reef']]`, budget `None`

**v2_distractor-0001/r0** (3x2, slack)

> No cargo should be carried more than once, and none is mandatory. West may go on Iris if that turns out cheapest. No vessel may carry more than two cargoes. Keep total cost as low as possible. Please reply before noon with the plan. To repeat: No cargo should be carried more than once, and none is mandatory.

facts: cover `at_most_once`, cap `2`, forbidden `[]`, required `[]`, budget `None`

**v2_distractor-0002/r0** (3x3, binding)

> Minimise total cost. Nettle must not be assigned Bay. Spend no more than USD 12 overall. Vessels are limited to two cargoes each. Nettle came out of dry dock last month. Nothing prevents Sorrel from carrying Coast. Nettle has to take the cargo for Coast. No cargo should be carried more than once, and none is mandatory. To repeat: Nettle has to take the cargo for Coast.

facts: cover `at_most_once`, cap `2`, forbidden `[['Nettle', 'Bay']]`, required `[['Nettle', 'Coast']]`, budget `12`

**v2_distractor-0003/r0** (3x2, slack)

> Vessels are limited to two cargoes each. Do not put Cape on Cedar. Cedar must not be assigned Point. Nothing prevents Sorrel from carrying Cape. Do not put Point on Sorrel. A cargo can be skipped, but never carried by two vessels. Keep total cost as low as possible. Bunker prices are already included in the costs shown.

facts: cover `at_most_once`, cap `2`, forbidden `[['Cedar', 'Cape'], ['Cedar', 'Point'], ['Sorrel', 'Point']]`, required `[]`, budget `None`

## v2_scale

**v2_scale-0000/r0** (4x4, binding)

> Oak must not be assigned Gulf. Total spend must not exceed USD 85. Do not put Shoal on Oak. Every cargo has to be lifted, and by one vessel only. A vessel lifts one cargo at most. Minimise total cost.

facts: cover `exactly_once`, cap `1`, forbidden `[['Oak', 'Gulf'], ['Oak', 'Shoal']]`, required `[]`, budget `85`

**v2_scale-0001/r0** (5x6, slack)

> Lift every cargo exactly once. A vessel may carry any number of cargoes. Put Gulf on Poplar. The total budget is USD 87; do not go over it. Choose the plan with the lowest total cost.

facts: cover `exactly_once`, cap `None`, forbidden `[]`, required `[['Poplar', 'Gulf']]`, budget `87`

**v2_scale-0002/r0** (6x8, binding)

> Each cargo may be lifted at most once; cargoes may be left unassigned. No vessel may carry more than two cargoes. Kestrel has to take the cargo for Reef. Minimise total cost.

facts: cover `at_most_once`, cap `2`, forbidden `[]`, required `[['Kestrel', 'Reef']]`, budget `None`

**v2_scale-0003/r0** (8x10, slack)

> Choose the plan with the lowest total cost. Each vessel can take at most two cargoes. All cargoes must be covered, each by a single vessel.

facts: cover `exactly_once`, cap `2`, forbidden `[]`, required `[]`, budget `None`

## v2_written

**v2_written-01/r0** (2x2, slack)

> Morning team. Two parcels this week, East and West, and both have to move, each on a single ship. Aster and Birch are open and can take one parcel each at most. Birch failed the East terminal's vetting, so she can't go there. Cheapest combination please.

facts: cover `exactly_once`, cap `1`, forbidden `[['Birch', 'East']]`, required `[]`, budget `None`

**v2_written-02/r0** (3x2, slack)

> Gulf and Coast are both spot cargoes: we can pass on either if the numbers don't work, but neither gets split between ships. One cargo per ship. Elm is the only one of our three cleared for the Gulf berth. Keep the whole thing at 30 dollars or less, and otherwise go as cheap as we can.

facts: cover `at_most_once`, cap `1`, forbidden `[['Cedar', 'Gulf'], ['Dahlia', 'Gulf']]`, required `[]`, budget `30`

**v2_written-03/r0** (2x3, binding)

> All three cargoes need lifting, each by one ship. Fern and Gorse can each do up to two. The Ridge receiver insisted on Fern, so Ridge goes on Fern. Lowest total cost.

facts: cover `exactly_once`, cap `2`, forbidden `[]`, required `[['Fern', 'Ridge']]`, budget `None`

**v2_written-04/r0** (3x3, slack)

> Three cargoes, all must ship, one vessel apiece. There is no limit on how many cargoes a vessel takes. Iris is restricted to Bay: Cape and Inlet are both outside her trading limits. Minimise cost.

facts: cover `exactly_once`, cap `None`, forbidden `[['Iris', 'Cape'], ['Iris', 'Inlet']]`, required `[]`, budget `None`
