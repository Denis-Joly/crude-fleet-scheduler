# Held-out inspection sample (generated): brief next to the facts it must state

## h_wording

**h_wording-0000/r0** (3x3, binding)

> Our budget for the programme is 36 USD, which cannot be exceeded. It has been agreed that Quince carries East. We place no limit on the number of cargoes per tanker. Not every cargo has to sail, and none sails on more than one tanker. The goal is to spend as little as possible.

facts: cover `at_most_once`, cap `None`, forbidden `[]`, required `[['Quince', 'East']]`, budget `36`

**h_wording-0001/r0** (2x3, slack)

> Of the plans that satisfy all this, choose the one with the smallest total cost. Not every cargo has to sail, and none sails on more than one tanker. Maple is not permitted to carry Coast. We place no limit on the number of cargoes per tanker.

facts: cover `at_most_once`, cap `None`, forbidden `[['Maple', 'Coast']]`, required `[]`, budget `None`

**h_wording-0002/r0** (3x1, binding)

> The goal is to spend as little as possible. No tanker other than Quince or Sorrel may take Inlet. Each cargo must be given to one tanker; skipping a cargo is not an option. It has been agreed that Sorrel carries Inlet. We place no limit on the number of cargoes per tanker. Our budget for the programme is 14 USD, which cannot be exceeded.

facts: cover `exactly_once`, cap `None`, forbidden `[['Poplar', 'Inlet']]`, required `[['Sorrel', 'Inlet']]`, budget `14`

## h_distractor

**h_distractor-0000/r0** (3x2, binding)

> The goal is to spend as little as possible. 41 USD is the most we can spend on the whole programme. Freight rates are stable this month. Keep Delta off Hazel. Port congestion at Cape has eased. Every tanker has space for two cargoes at the very most. No cargo stays ashore, and no cargo is shared between tankers. Cape on Hazel would be acceptable. Note again: 41 USD is the most we can spend on the whole programme.

facts: cover `exactly_once`, cap `2`, forbidden `[['Hazel', 'Delta']]`, required `[]`, budget `41`

**h_distractor-0001/r0** (3x2, slack)

> There is no objection to Kestrel taking Inlet. A tanker may be loaded with as many cargoes as needed. No cargo stays ashore, and no cargo is shared between tankers. Kestrel has a new master on board. Keep Sound off Kestrel. Freight rates are stable this month. No tanker other than Kestrel or Oak may take Inlet. Note again: Keep Sound off Kestrel. Please find the minimum-cost assignment.

facts: cover `exactly_once`, cap `None`, forbidden `[['Aster', 'Inlet'], ['Kestrel', 'Sound']]`, required `[]`, budget `None`

**h_distractor-0002/r0** (2x2, binding)

> Please find the minimum-cost assignment. There is no objection to Birch taking North. Every tanker has space for two cargoes at the very most. It has been agreed that Birch carries Bay. It is acceptable not to ship a cargo; shipping one cargo on two tankers is not. Freight rates are stable this month. Reminder: It is acceptable not to ship a cargo; shipping one cargo on two tankers is not.

facts: cover `at_most_once`, cap `2`, forbidden `[]`, required `[['Birch', 'Bay']]`, budget `None`

## h_scale

**h_scale-0000/r0** (6x8, binding)

> Of the plans that satisfy all this, choose the one with the smallest total cost. A tanker may be loaded with as many cargoes as needed. Isle cannot go on Fern or Rowan. Reef goes on Elm; that is fixed. Not every cargo has to sail, and none sails on more than one tanker. Sorrel is unable to take Reef. Elm is not permitted to carry Coast. Isle and Sound must all stay off Aster. It has been agreed that Oak carries Bay; Isle, however, is not allowed on it.

facts: cover `at_most_once`, cap `None`, forbidden `[['Aster', 'Isle'], ['Aster', 'Sound'], ['Elm', 'Coast'], ['Fern', 'Isle'], ['Oak', 'Isle'], ['Rowan', 'Isle'], ['Sorrel', 'Reef']]`, required `[['Elm', 'Reef'], ['Oak', 'Bay']]`, budget `None`

**h_scale-0001/r0** (8x10, slack)

> Please find the minimum-cost assignment. A tanker may be loaded with as many cargoes as needed. 79 USD is the most we can spend on the whole programme. Not every cargo has to sail, and none sails on more than one tanker.

facts: cover `at_most_once`, cap `None`, forbidden `[]`, required `[]`, budget `79`

**h_scale-0002/r0** (10x12, binding)

> Cargoes can be left out of the programme, but a cargo that sails uses one tanker. It has been agreed that Larch carries Isle. Hazel is not permitted to carry Fjord. Rowan must not be given East or Strait. Strait cannot go on Birch, Cedar, Dahlia, Fern, Gorse or Juniper. Cedar and Gorse are each barred from Point. Larch must not be given Lagoon or Strait. Point and Strait must all stay off Thistle. Fern is confirmed for Point, but it cannot be given Roads. Every tanker has space for two cargoes at the very most. The goal is to spend as little as possible.

facts: cover `at_most_once`, cap `2`, forbidden `[['Birch', 'Strait'], ['Cedar', 'Point'], ['Cedar', 'Strait'], ['Dahlia', 'Strait'], ['Fern', 'Roads'], ['Fern', 'Strait'], ['Gorse', 'Point'], ['Gorse', 'Strait'], ['Hazel', 'Fjord'], ['Juniper', 'Strait'], ['Larch', 'Lagoon'], ['Larch', 'Strait'], ['Rowan', 'East'], ['Rowan', 'Strait'], ['Thistle', 'Point'], ['Thistle', 'Strait']]`, required `[['Fern', 'Point'], ['Larch', 'Isle']]`, budget `None`
