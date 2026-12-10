# Held-out inspection sample (generated): brief next to the facts it must state

## r_size

**r_size-0000/r0** (10x12, binding)

> Any vessel may lift more than one cargo, with no upper limit. Oak must not be assigned Harbour. Iris must not be assigned Shoal. Spend no more than USD 75 overall. A cargo can be skipped, but never carried by two vessels. Juniper must not be assigned East. Kestrel cannot enter the discharge port for Point. Juniper cannot enter the discharge port for Shoal. Iris must carry Narrows. Juniper cannot carry Ridge. Find the cheapest plan.

facts: cover `at_most_once`, cap `None`, forbidden `[['Iris', 'Shoal'], ['Juniper', 'East'], ['Juniper', 'Ridge'], ['Juniper', 'Shoal'], ['Kestrel', 'Point'], ['Oak', 'Harbour']]`, required `[['Iris', 'Narrows']]`, budget `75`

**r_size-0001/r0** (12x14, slack)

> Overall cost may reach 345 USD but not a dollar more. All cargoes ship, and no cargo is split across two vessels. There is no per-ship cap on cargoes. We want the lowest-cost plan that respects all of this.

facts: cover `exactly_once`, cap `None`, forbidden `[]`, required `[]`, budget `345`

**r_size-0002/r0** (14x16, binding)

> Spend no more than USD 256 overall. Each vessel can take at most one cargo. No cargo should be carried more than once, and none is mandatory. Fern must carry Lagoon. Minimise total cost.

facts: cover `at_most_once`, cap `1`, forbidden `[]`, required `[['Fern', 'Lagoon']]`, budget `256`

## r_wording

**r_wording-0000/r0** (3x2, binding)

> Reef has been booked on Sorrel. Every cargo gets lifted once; none is dropped and none is split. Carriers have no maximum number of cargoes. Lifting Harbour with Gorse is ruled out. Minimise what the plan costs in total.

facts: cover `exactly_once`, cap `None`, forbidden `[['Gorse', 'Harbour']]`, required `[['Sorrel', 'Reef']]`, budget `None`

**r_wording-0001/r0** (3x3, slack)

> Find the valid plan that costs least. Pilots are available at short notice. Lifting Strait with Cedar is an option. We must move every cargo, using exactly one carrier per cargo. A carrier can lift any number of cargoes. We cannot spend beyond 20 US dollars overall. Once again: A carrier can lift any number of cargoes.

facts: cover `exactly_once`, cap `None`, forbidden `[]`, required `[]`, budget `20`

**r_wording-0002/r0** (3x3, binding)

> Poplar lifts Strait; this is agreed. No carrier lifts more than one cargo in this plan. Lifting a given cargo is up to us, but no cargo is lifted twice. Lowest total cost wins among the plans that fit these rules.

facts: cover `at_most_once`, cap `1`, forbidden `[]`, required `[['Poplar', 'Strait']]`, budget `None`

## r_both

**r_both-0000/r0** (10x12, binding)

> Birch is not cleared for West. Carriers have no maximum number of cargoes. Larch is not cleared for East or Strait. Oak is not cleared for Narrows or West. Every cargo gets lifted once; none is dropped and none is split. Juniper is not cleared for Harbour. Thistle may not lift Strait. Sorrel may not lift Reef. Juniper is not cleared for Reef. Harbour and Reef are all ruled out for Aster. Lifting Gulf with Sorrel is ruled out. Hazel is not cleared for Shoal. Find the valid plan that costs least.

facts: cover `exactly_once`, cap `None`, forbidden `[['Aster', 'Harbour'], ['Aster', 'Reef'], ['Birch', 'West'], ['Hazel', 'Shoal'], ['Juniper', 'Harbour'], ['Juniper', 'Reef'], ['Larch', 'East'], ['Larch', 'Strait'], ['Oak', 'Narrows'], ['Oak', 'West'], ['Sorrel', 'Gulf'], ['Sorrel', 'Reef'], ['Thistle', 'Strait']]`, required `[]`, budget `None`

**r_both-0001/r0** (12x14, slack)

> The Quay shipper sent updated documents. Carriers have no maximum number of cargoes. Any cargo may be dropped from the plan; none is lifted by two carriers. Poplar is cleared for Haven. Currency rates have moved little. Minimise what the plan costs in total.

facts: cover `at_most_once`, cap `None`, forbidden `[]`, required `[]`, budget `None`

**r_both-0002/r0** (10x12, binding)

> Coast and Haven are all ruled out for Rowan. Lifting Haven with Sorrel is ruled out. We are free to leave cargoes behind, though each cargo lifted uses one carrier. Poplar may not lift Coast. Delta is not to be lifted by Dahlia. Carriers have no maximum number of cargoes. Elm is booked to lift Bight. Aster is not cleared for Bight, Fjord or Lagoon. Kestrel lifts North; this is agreed. The plan's total cost has to be 68 USD or lower. Find the valid plan that costs least.

facts: cover `at_most_once`, cap `None`, forbidden `[['Aster', 'Bight'], ['Aster', 'Fjord'], ['Aster', 'Lagoon'], ['Dahlia', 'Delta'], ['Poplar', 'Coast'], ['Rowan', 'Coast'], ['Rowan', 'Haven'], ['Sorrel', 'Haven']]`, required `[['Elm', 'Bight'], ['Kestrel', 'North']]`, budget `68`
