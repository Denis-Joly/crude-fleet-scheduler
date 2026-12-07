# Inspection sample (generated)

Two scenarios per slice × effect, first rendering.

**port_a/r0** · dev_hand · `cover=exact|cap=1|forbid` · binding · optimum 9 · binding ['cap', 'forbid:Aster>East']

> Lift both cargoes exactly once. Each vessel can take at most one cargo. Aster cannot enter the discharge port for East. Minimise total cost.

cost: Aster: East=1, West=4; Birch: East=5, West=1

reference: each_cargo == 1; each_vessel <= 1; x[Aster,East] == 0

**port_b/r0** · dev_hand · `cover=exact|cap=1|forbid` · slack · optimum 2 · binding []

> Lift both cargoes exactly once. Each vessel can take at most one cargo. Aster cannot enter the discharge port for East. Minimise total cost.

cost: Aster: East=4, West=1; Birch: East=1, West=5

reference: each_cargo == 1; each_vessel <= 1; x[Aster,East] == 0

**tied/r0** · dev_hand · `cover=exact|cap=1` · slack · optimum 3 · binding []

> Lift East exactly once. Each vessel can take at most one cargo. Minimise total cost.

cost: Aster: East=3; Birch: East=3

reference: each_cargo == 1; each_vessel <= 1

**budget_infeasible/r0** · dev_hand · `cover=exact|cap=1|forbid|budget` · infeasible · optimum None · binding ['cap', 'forbid:Aster>East', 'budget']

> Lift both cargoes exactly once. Each vessel can take at most one cargo. Aster cannot enter the discharge port for East. Total spend must not exceed USD 8. Minimise total cost.

cost: Aster: East=1, West=4; Birch: East=5, West=1

reference: each_cargo == 1; each_vessel <= 1; x[Aster,East] == 0; total_cost <= 8

**budget_feasible/r0** · dev_hand · `cover=exact|cap=1|forbid|budget` · binding · optimum 9 · binding ['cap', 'forbid:Aster>East']

> Lift both cargoes exactly once. Each vessel can take at most one cargo. Aster cannot enter the discharge port for East. Total spend must not exceed USD 10. Minimise total cost.

cost: Aster: East=1, West=4; Birch: East=5, West=1

reference: each_cargo == 1; each_vessel <= 1; x[Aster,East] == 0; total_cost <= 10

**dev_generated-0000-a/r0** · dev_generated · `cover=optional|cap=none|forbid|require` · binding · optimum 19 · binding ['require:Rowan>Coast']

> Choose the plan with the lowest total cost. Do not put Cape on Rowan. A vessel may carry any number of cargoes. Rowan must be assigned Coast. Do not put Cape on Birch. A cargo can be skipped, but never carried by two vessels.

cost: Birch: Cape=7, Coast=7; Dahlia: Cape=12, Coast=30; Rowan: Cape=27, Coast=19

reference: each_cargo <= 1; x[Birch,Cape] == 0; x[Rowan,Cape] == 0; x[Rowan,Coast] == 1

**dev_generated-0000-a-cf/r0** · dev_generated · `cover=optional|cap=none|forbid|require` · binding · optimum 26 · binding ['require:Birch>Cape', 'require:Rowan>Coast']

> Choose the plan with the lowest total cost. Do not put Cape on Rowan. A vessel may carry any number of cargoes. Rowan must be assigned Coast. Put Cape on Birch. A cargo can be skipped, but never carried by two vessels.

cost: Birch: Cape=7, Coast=7; Dahlia: Cape=12, Coast=30; Rowan: Cape=27, Coast=19

reference: each_cargo <= 1; x[Rowan,Cape] == 0; x[Birch,Cape] == 1; x[Rowan,Coast] == 1

**dev_generated-0002-a-cf/r0** · dev_generated · `cover=optional|cap=2|require|budget` · infeasible · optimum None · binding ['require:Nettle>Harbour', 'budget']

> Keep total cost as low as possible. The total budget is USD 14; do not go over it. Each cargo may be lifted at most once; cargoes may be left unassigned. Nettle has to take the cargo for Harbour. Each vessel can take at most two cargoes.

cost: Nettle: Delta=30, Ridge=15, Harbour=16; Rowan: Delta=5, Ridge=8, Harbour=8

reference: each_cargo <= 1; each_vessel <= 2; x[Nettle,Harbour] == 1; total_cost <= 14

**dev_generated-0003-a/r0** · dev_generated · `cover=optional|cap=none` · slack · optimum 0 · binding []

> No cargo should be carried more than once, and none is mandatory. A vessel may carry any number of cargoes. Find the cheapest plan.

cost: Poplar: Bay=2; Aster: Bay=24; Birch: Bay=4

reference: each_cargo <= 1

**dev_generated-0004-a-cf/r0** · dev_generated · `cover=optional|cap=none|forbid` · slack · optimum 0 · binding []

> Vessels can be reused for several cargoes without limit. Oak cannot enter the discharge port for Sound. No cargo should be carried more than once, and none is mandatory. Choose the plan with the lowest total cost.

cost: Oak: South=1, Sound=20; Cedar: South=3, Sound=30

reference: each_cargo <= 1; x[Oak,Sound] == 0

**dev_generated-0009-a-cf/r0** · dev_generated · `cover=optional|cap=1|forbid|require|budget` · infeasible · optimum None · binding ['cap', 'require:Nettle>East', 'require:Nettle>Gulf']

> Choose the plan with the lowest total cost. Nettle has to take the cargo for Gulf. Do not put Strait on Nettle. Nettle must carry East. Cargoes are optional: lift each one at most once. The total budget is USD 50; do not go over it. Each vessel can take at most one cargo.

cost: Kestrel: Strait=19, East=26, Gulf=23; Nettle: Strait=8, East=13, Gulf=13; Poplar: Strait=17, East=10, Gulf=26

reference: each_cargo <= 1; each_vessel <= 1; x[Nettle,Strait] == 0; x[Nettle,East] == 1; x[Nettle,Gulf] == 1; total_cost <= 50

**train-0000-a/r0** · train · `cover=exact|cap=1|require` · binding · optimum 39 · binding ['cap']

> Hazel must carry Point. Vessels are limited to one cargo each. Each cargo must be carried by exactly one vessel. Minimise total cost.

cost: Larch: Gulf=8, North=27, Point=17; Birch: Gulf=8, North=25, Point=20; Hazel: Gulf=14, North=21, Point=6

reference: each_cargo == 1; each_vessel <= 1; x[Hazel,Point] == 1

**train-0001-a/r0** · train · `cover=optional|cap=1|forbid` · slack · optimum 0 · binding []

> Keep total cost as low as possible. Fern cannot carry Delta. Thistle cannot carry Delta. Vessels are limited to one cargo each. Each cargo may be lifted at most once; cargoes may be left unassigned.

cost: Thistle: Delta=7, Cape=8; Fern: Delta=9, Cape=8

reference: each_cargo <= 1; each_vessel <= 1; x[Fern,Delta] == 0; x[Thistle,Delta] == 0

**train-0002-a/r0** · train · `cover=optional|cap=1|budget` · slack · optimum 0 · binding []

> Minimise total cost. A vessel lifts one cargo at most. No cargo should be carried more than once, and none is mandatory. Spend no more than USD 19 overall.

cost: Sorrel: West=16, Sound=18; Thistle: West=22, Sound=4

reference: each_cargo <= 1; each_vessel <= 1; total_cost <= 19

**train-0003-a-cf/r0** · train · `cover=optional|cap=1|forbid|require|budget` · binding · optimum 16 · binding ['require:Larch>Harbour']

> Do not put South on Nettle. A vessel lifts one cargo at most. Larch has to take the cargo for Harbour. No cargo should be carried more than once, and none is mandatory. Spend no more than USD 18 overall. Find the cheapest plan.

cost: Larch: South=14, Harbour=16, Coast=1; Nettle: South=15, Harbour=8, Coast=30; Hazel: South=1, Harbour=14, Coast=21

reference: each_cargo <= 1; each_vessel <= 1; x[Nettle,South] == 0; x[Larch,Harbour] == 1; total_cost <= 18

**train-0008-a-cf/r0** · train · `cover=exact|cap=2|forbid|require` · infeasible · optimum None · binding ['require:Elm>Gulf', 'require:Sorrel>Gulf']

> Minimise total cost. Elm must be assigned Gulf. Each cargo must be carried by exactly one vessel. Sorrel cannot carry Coast. Put Gulf on Sorrel. Each vessel can take at most two cargoes.

cost: Sorrel: Gulf=7, Coast=15; Elm: Gulf=15, Coast=17

reference: each_cargo == 1; each_vessel <= 2; x[Sorrel,Coast] == 0; x[Elm,Gulf] == 1; x[Sorrel,Gulf] == 1

**train-0020-a/r0** · train · `cover=exact|cap=none|budget` · infeasible · optimum None · binding ['budget']

> Choose the plan with the lowest total cost. A vessel may carry any number of cargoes. Total spend must not exceed USD 34. Lift every cargo exactly once.

cost: Kestrel: South=30, North=22; Elm: South=29, North=7

reference: each_cargo == 1; total_cost <= 34

**val_seen_combo_new_phrasing-0000-a/r0** · val_seen_combo_new_phrasing · `cover=exact|cap=none|require|budget` · binding · optimum 22 · binding ['require:Larch>South']

> One ship may take on any number of cargoes. Each cargo gets exactly one vessel; none may be skipped. Total cost is capped at USD 22. South is reserved for Larch. Aim for the least expensive assignment.

cost: Juniper: South=20; Larch: South=22

reference: each_cargo == 1; x[Larch,South] == 1; total_cost <= 22

**val_seen_combo_new_phrasing-0001-a/r0** · val_seen_combo_new_phrasing · `cover=optional|cap=2|forbid|require` · binding · optimum 21 · binding ['require:Larch>North']

> Reef is off-limits for Larch. Lifting a cargo is optional, and no cargo goes on more than one vessel. No ship may be given more than two cargoes. North is reserved for Larch. Aim for the least expensive assignment.

cost: Sorrel: North=13, West=5, Reef=29; Larch: North=21, West=18, Reef=9

reference: each_cargo <= 1; each_vessel <= 2; x[Larch,Reef] == 0; x[Larch,North] == 1

**val_seen_combo_new_phrasing-0001-a-cf/r0** · val_seen_combo_new_phrasing · `cover=optional|cap=2|forbid` · slack · optimum 0 · binding []

> Reef is off-limits for Larch. Lifting a cargo is optional, and no cargo goes on more than one vessel. No ship may be given more than two cargoes. North is off-limits for Larch. Aim for the least expensive assignment.

cost: Sorrel: North=13, West=5, Reef=29; Larch: North=21, West=18, Reef=9

reference: each_cargo <= 1; each_vessel <= 2; x[Larch,North] == 0; x[Larch,Reef] == 0

**val_seen_combo_new_phrasing-0005-a/r0** · val_seen_combo_new_phrasing · `cover=optional|cap=2` · slack · optimum 0 · binding []

> Lifting a cargo is optional, and no cargo goes on more than one vessel. No ship may be given more than two cargoes. Aim for the least expensive assignment.

cost: Maple: Sound=27, Inlet=18, Cape=4; Oak: Sound=2, Inlet=5, Cape=5; Birch: Sound=1, Inlet=4, Cape=1

reference: each_cargo <= 1; each_vessel <= 2

**val_seen_combo_new_phrasing-0012-a-cf/r0** · val_seen_combo_new_phrasing · `cover=exact|cap=none|budget` · infeasible · optimum None · binding ['budget']

> Each cargo gets exactly one vessel; none may be skipped. Total cost is capped at USD 38. One ship may take on any number of cargoes. Aim for the least expensive assignment.

cost: Aster: West=19, Sound=29; Juniper: West=20, Sound=28; Thistle: West=29, Sound=20

reference: each_cargo == 1; total_cost <= 38

**val_seen_combo_new_phrasing-0025-a-cf/r0** · val_seen_combo_new_phrasing · `cover=exact|cap=2|budget` · infeasible · optimum None · binding ['budget']

> Aim for the least expensive assignment. No ship may be given more than two cargoes. Each cargo gets exactly one vessel; none may be skipped. Total cost is capped at USD 30.

cost: Hazel: Reef=13, West=22, Inlet=4; Fern: Reef=8, West=21, Inlet=3

reference: each_cargo == 1; each_vessel <= 2; total_cost <= 30

**val_heldout_combo-0000-a/r0** · val_heldout_combo · `cover=exact|cap=2|require` · binding · optimum 35 · binding ['require:Oak>Bay']

> Lift every cargo exactly once. Put Bay on Oak. Vessels are limited to two cargoes each. Keep total cost as low as possible.

cost: Aster: Sound=20, Bay=3; Thistle: Sound=8, Bay=3; Oak: Sound=30, Bay=27

reference: each_cargo == 1; each_vessel <= 2; x[Oak,Bay] == 1

**val_heldout_combo-0001-a/r0** · val_heldout_combo · `cover=optional|cap=1|require|budget` · binding · optimum 18 · binding ['require:Oak>Ridge']

> Keep total cost as low as possible. Oak must be assigned Ridge. No cargo should be carried more than once, and none is mandatory. Vessels are limited to one cargo each. Spend no more than USD 33 overall.

cost: Kestrel: Ridge=2, Bay=27; Aster: Ridge=8, Bay=29; Oak: Ridge=18, Bay=26

reference: each_cargo <= 1; each_vessel <= 1; x[Oak,Ridge] == 1; total_cost <= 33

**val_heldout_combo-0002-a/r0** · val_heldout_combo · `cover=exact|cap=2|require` · slack · optimum 20 · binding []

> Put South on Maple. No vessel may carry more than two cargoes. Every cargo has to be lifted, and by one vessel only. Find the cheapest plan.

cost: Thistle: Inlet=5, South=19; Maple: Inlet=26, South=15

reference: each_cargo == 1; each_vessel <= 2; x[Maple,South] == 1

**val_heldout_combo-0004-a/r0** · val_heldout_combo · `cover=exact|cap=2|require` · slack · optimum 54 · binding []

> Rowan must be assigned Bay. Each cargo must be carried by exactly one vessel. A vessel lifts two cargoes at most. Minimise total cost.

cost: Iris: Strait=20, Bay=28, Gulf=4; Rowan: Strait=22, Bay=30, Gulf=16

reference: each_cargo == 1; each_vessel <= 2; x[Rowan,Bay] == 1

**val_heldout_combo-0005-a/r0** · val_heldout_combo · `cover=optional|cap=1|require|budget` · infeasible · optimum None · binding ['require:Gorse>Ridge', 'budget']

> Choose the plan with the lowest total cost. Total spend must not exceed USD 2. Put Ridge on Gorse. No vessel may carry more than one cargo. Cargoes are optional: lift each one at most once.

cost: Cedar: Ridge=26, Inlet=11; Gorse: Ridge=6, Inlet=22; Birch: Ridge=28, Inlet=13

reference: each_cargo <= 1; each_vessel <= 1; x[Gorse,Ridge] == 1; total_cost <= 2

**val_heldout_combo-0011-a/r0** · val_heldout_combo · `cover=optional|cap=1|require|budget` · infeasible · optimum None · binding ['require:Aster>Point', 'budget']

> The total budget is USD 21; do not go over it. Each vessel can take at most one cargo. No cargo should be carried more than once, and none is mandatory. Aster has to take the cargo for Point. Find the cheapest plan.

cost: Aster: Point=24, Ridge=19; Kestrel: Point=13, Ridge=9

reference: each_cargo <= 1; each_vessel <= 1; x[Aster,Point] == 1; total_cost <= 21

**test_seen_combo_new_phrasing-0000-a/r0** · test_seen_combo_new_phrasing · `cover=exact|cap=1|budget` · binding · optimum 20 · binding ['cap']

> Every ship handles no more than one parcel. Every parcel needs one ship assigned to it, no more and no fewer. The whole programme must cost USD 78 or less. Pick whichever assignment costs least overall.

cost: Gorse: Sound=9, Inlet=4, Reef=22; Quince: Sound=26, Inlet=9, Reef=12; Maple: Sound=14, Inlet=28, Reef=2

reference: each_cargo == 1; each_vessel <= 1; total_cost <= 78

**test_seen_combo_new_phrasing-0000-a-cf/r0** · test_seen_combo_new_phrasing · `cover=exact|cap=1|budget` · infeasible · optimum None · binding ['cap', 'budget']

> Every ship handles no more than one parcel. Every parcel needs one ship assigned to it, no more and no fewer. The whole programme must cost USD 19 or less. Pick whichever assignment costs least overall.

cost: Gorse: Sound=9, Inlet=4, Reef=22; Quince: Sound=26, Inlet=9, Reef=12; Maple: Sound=14, Inlet=28, Reef=2

reference: each_cargo == 1; each_vessel <= 1; total_cost <= 19

**test_seen_combo_new_phrasing-0001-a/r0** · test_seen_combo_new_phrasing · `cover=exact|cap=2|forbid|budget` · binding · optimum 7 · binding ['forbid:Quince>Cape']

> Every parcel needs one ship assigned to it, no more and no fewer. The whole programme must cost USD 9 or less. Every ship handles no more than two parcels. Quince is barred from taking the Cape parcel. Pick whichever assignment costs least overall.

cost: Rowan: Inlet=26, Cape=6; Dahlia: Inlet=1, Cape=22; Quince: Inlet=6, Cape=2

reference: each_cargo == 1; each_vessel <= 2; x[Quince,Cape] == 0; total_cost <= 9

**test_seen_combo_new_phrasing-0005-a-cf/r0** · test_seen_combo_new_phrasing · `cover=exact|cap=none|require|budget` · infeasible · optimum None · binding ['require:Cedar>Point', 'require:Rowan>Point']

> The whole programme must cost USD 14 or less. Rowan is committed to taking the Point parcel. Cedar is committed to taking the Point parcel. Every parcel needs one ship assigned to it, no more and no fewer. Ships are uncapped: a single ship may handle every parcel. Pick whichever assignment costs least overall.

cost: Aster: Point=4; Rowan: Point=3; Cedar: Point=12

reference: each_cargo == 1; x[Cedar,Point] == 1; x[Rowan,Point] == 1; total_cost <= 14

**test_seen_combo_new_phrasing-0008-a/r0** · test_seen_combo_new_phrasing · `cover=optional|cap=1|forbid|budget` · slack · optimum 0 · binding []

> Pick whichever assignment costs least overall. Every ship handles no more than one parcel. Any parcel may stay unassigned, but none can be shared between two ships. The whole programme must cost USD 14 or less. Thistle is barred from taking the Sound parcel.

cost: Thistle: Sound=8; Rowan: Sound=8; Nettle: Sound=13

reference: each_cargo <= 1; each_vessel <= 1; x[Thistle,Sound] == 0; total_cost <= 14

**test_seen_combo_new_phrasing-0010-a/r0** · test_seen_combo_new_phrasing · `cover=optional|cap=none|budget` · slack · optimum 0 · binding []

> The whole programme must cost USD 5 or less. Any parcel may stay unassigned, but none can be shared between two ships. Ships are uncapped: a single ship may handle every parcel. Pick whichever assignment costs least overall.

cost: Oak: Bay=11, Coast=5, Sound=30; Birch: Bay=8, Coast=11, Sound=25; Cedar: Bay=11, Coast=27, Sound=22

reference: each_cargo <= 1; total_cost <= 5

**test_heldout_combo-0000-a/r0** · test_heldout_combo · `cover=optional|cap=2|forbid|budget` · slack · optimum 0 · binding []

> Keep total cost as low as possible. A cargo can be skipped, but never carried by two vessels. Hazel cannot enter the discharge port for Bay. Each vessel can take at most two cargoes. Oak cannot enter the discharge port for Gulf. The total budget is USD 34; do not go over it.

cost: Hazel: Bay=22, Gulf=25; Poplar: Bay=7, Gulf=21; Oak: Bay=10, Gulf=7

reference: each_cargo <= 1; each_vessel <= 2; x[Hazel,Bay] == 0; x[Oak,Gulf] == 0; total_cost <= 34

**test_heldout_combo-0001-a/r0** · test_heldout_combo · `cover=optional|cap=none|require|budget` · binding · optimum 3 · binding ['require:Aster>Delta']

> A cargo can be skipped, but never carried by two vessels. The total budget is USD 24; do not go over it. There is no limit on how many cargoes one vessel can take. Aster must carry Delta. Find the cheapest plan.

cost: Fern: Delta=5, South=27, Strait=15; Aster: Delta=3, South=24, Strait=11

reference: each_cargo <= 1; x[Aster,Delta] == 1; total_cost <= 24

**test_heldout_combo-0002-a/r0** · test_heldout_combo · `cover=exact|cap=none|forbid|budget` · binding · optimum 4 · binding ['forbid:Oak>Reef']

> Keep total cost at or below USD 13. Oak cannot enter the discharge port for Reef. A vessel may carry any number of cargoes. Lift every cargo exactly once. Choose the plan with the lowest total cost.

cost: Sorrel: Reef=18; Cedar: Reef=4; Oak: Reef=1

reference: each_cargo == 1; x[Oak,Reef] == 0; total_cost <= 13

**test_heldout_combo-0004-a-cf/r0** · test_heldout_combo · `cover=exact|cap=2|forbid|require|budget` · infeasible · optimum None · binding ['budget']

> The total budget is USD 30; do not go over it. Each cargo must be carried by exactly one vessel. Elm must not be assigned Harbour. A vessel lifts two cargoes at most. Nettle must be assigned Harbour. Find the cheapest plan.

cost: Nettle: Point=14, Harbour=24; Elm: Point=22, Harbour=15; Cedar: Point=29, Harbour=19

reference: each_cargo == 1; each_vessel <= 2; x[Elm,Harbour] == 0; x[Nettle,Harbour] == 1; total_cost <= 30

**test_heldout_combo-0005-a-cf/r0** · test_heldout_combo · `cover=exact|cap=1|require|budget` · infeasible · optimum None · binding ['require:Rowan>Delta', 'budget']

> Spend no more than USD 16 overall. Vessels are limited to one cargo each. Each cargo must be carried by exactly one vessel. Rowan has to take the cargo for Delta. Find the cheapest plan.

cost: Dahlia: West=20, Delta=6; Rowan: West=5, Delta=14; Fern: West=7, Delta=3

reference: each_cargo == 1; each_vessel <= 1; x[Rowan,Delta] == 1; total_cost <= 16

**test_heldout_combo-0006-a/r0** · test_heldout_combo · `cover=optional|cap=2|forbid|budget` · slack · optimum 0 · binding []

> Choose the plan with the lowest total cost. Each cargo may be lifted at most once; cargoes may be left unassigned. Do not put Point on Larch. Total spend must not exceed USD 23. Vessels are limited to two cargoes each. Gorse must not be assigned West.

cost: Thistle: West=19, Point=10; Gorse: West=26, Point=15; Larch: West=29, Point=10

reference: each_cargo <= 1; each_vessel <= 2; x[Gorse,West] == 0; x[Larch,Point] == 0; total_cost <= 23
