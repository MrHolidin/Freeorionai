# r4d: FreeOrion `fo` interface test with SP_CHATO (game r4chat, turns 40-60)

## 1. Verdict
**Yes, with caveats.** Every action I needed existed. The core numbers (ETAs, build and research times, focus what-if
tables, stability and influence breakdowns, invasion troop counts) were reliable. What the interface does badly is
explain the species. `fo species` gives only trait KEYS. Two of the seven traits (GREAT_SHIP_SHIELDS, BAD_WEAPONS) have
no number anywhere in the tool. The trait that matters most for colonising (PHOTOTROPHIC) is explained only in a pedia
entry you have to search for. `fo targets` neither shows the star colour nor breaks down its population estimate, so for
poor-environment planets at bright stars I could not tell whether the estimate already includes the star bonus.

## 2. The species as the tool showed it
`fo species SP_CHATO`: BAD_INFLUENCE, BAD_OFFENSE_TROOPS, BAD_POPULATION, BAD_WEAPONS, GREAT_RESEARCH, GREAT_SHIP_SHIELDS,
PHOTOTROPHIC. Good environment: toxic. Adequate: swamp, inferno. Poor: radiated, barren, terran, ocean. Hostile: tundra,
desert. Uninhabitable: asteroids, gas giants. Likes: FOCUS_RESEARCH, PLC_CONFORMANCE, PLC_DIVINE_AUTHORITY,
PLC_DREAM_RECURSION, PLC_MODERATION and some specials. Dislikes: PLC_ALGORITHMIC_RESEARCH, PLC_LIBERTY, PLC_ARTISAN_WORKSHOPS,
BLD_SCANNING_FACILITY, BLD_INTERSPECIES_ACADEMY, ECCENTRIC_ORBIT_SPECIAL and others. The output lists only the names, no effects.

| trait | how well the tool explained it |
|---|---|
| GREAT_RESEARCH | Good. `fo pedia GREAT_RESEARCH_DESC` says 200%, and `fo planet` shows "Chato (Great Research) +4.40" line by line. |
| BAD_POPULATION | Good. Pedia says 75%; `fo planet` shows "Bad Population -3.00". |
| BAD_INFLUENCE | Good. Pedia says 80%; planet breakdown "Bad Influence -0.55". |
| BAD_OFFENSE_TROOPS | Good. Pedia says 50%; designs show 3 troops for 3 pods (base 2 each), so the numbers include it. |
| PHOTOTROPHIC | Medium. Full table per star colour and size in `fo pedia PHOTOTROPHIC_SPECIES_TEXT` (reached only via a search hit list). An owned planet shows "Chato (Very bright star) +3.00". `fo targets` shows no star colour and no breakdown. |
| BAD_WEAPONS | Badly. "weapon damage reduced by one level", no number. Designs show Mass Driver 30/shot, base 18; the size of the penalty is not shown. |
| GREAT_SHIP_SHIELDS | Not at all. `fo pedia GREAT_SHIP_SHIELDS` gives "nothing found"; GREAT_SHIP_SHIELD_DESC says only "Stronger ship shields". I found the effect only by building a design: Defense Grid has base 18 and the design showed shields 24. |
| Likes/dislikes | Very good. `fo planet` and `fo policies` flagged at once that 2 of the 5 adopted policies (Algorithmic Research, Liberty) were DISLIKED, with -4 stability each. |

The pedia keys for traits are not the trait names: GREAT_RESEARCH -> GREAT_RESEARCH_DESC, but GREAT_SHIP_SHIELDS ->
GREAT_SHIP_SHIELD_DESC. I had to guess them. Nothing explains supply or stability traits for the species: there are none
beyond "Average Supply", which appears in planet breakdowns.

## 3. How the game went
- 20 turns played (turn 40 to 60), about 160 `fo` calls (counted by a wrapper log).
- Start (t40): 2 planets, 13 PP, 28.05 RP, 5 IP stockpile (+0.52/turn), 0 warships, 4 troop ships (12 troops), 1 idle outpost ship.
  Two disliked policies were adopted, Propaganda was not adopted, and the capital was correctly on research focus.
- What I did:
  - Dropped Algorithmic Research and Bureaucracy. Bureaucracy cost about 2.7 IP/turn across the planets.
  - Moved Kwejian I to influence focus, then back to research once influence was healthy. Adopted Propaganda and Colonial Bootstrapping.
  - Invaded the Sleepers natives at Pay α I on t44: 12 troops against 6.2, captured, pop 17 now.
  - Settled Morrig α III (tiny swamp at a blue star, the phototrophic bonus) by outpost + BLD_COL_CHATO, and Pay γ I the same way.
  - Research: Force-Field, Symbiotic Bio, Orbital Construction (fixed a supply split), Translinguistics, Genetic Medicine;
    Deflector Shield half done (picked to exploit GREAT_SHIP_SHIELDS).
  - Designed "Crystal Guard": robotic hull, 2 mass drivers, 2 Zortrium, Defense Grid; shield 24.
- End (t60): 5 planets (4 populated, Pay γ I colony building finished on t60), 19.75 PP, 40.38 RP (highest of all
  empires: E2 29, E3 21, E4 12), 45 IP stockpile (+3.25/turn). PP is on par with E2 and behind E3 (32) and E4 (28).
  Military is weakest: 1 warship, strength stat 109k against 389k-778k.
- Diplomacy: peace with Concord (E2) accepted on t40. E3 and E4 refused twice. No battles happened in 20 turns.

## 4. Findings (by severity)
**HIGH**
1. **Two species traits have no numbers, and trait lookup needs guessed keys** (t40). `fo species SP_CHATO` gives only
   names. `fo pedia GREAT_SHIP_SHIELDS` -> "ERROR: nothing found". `fo pedia GREAT_SHIP_SHIELD_DESC` -> "++ Great ship
   Shields: Stronger ship shields". `fo pedia BAD_WEAPONS_DESC` -> "weapon damage reduced by one level". Whether to
   invest in shield techs, and how to weigh weapons against armour, are the core military decisions for this species.
   Expected: `fo species` should print each trait with its concrete effect (e.g. "+6 shield per shield part", "-6 damage per shot").
2. **`fo targets` population estimates for a phototrophic species cannot be checked** (t40, t53). `fo targets`: "Morrig α I
   [505] radiated medium poor (-4.5)", after Symbiotic "-0.8". The star is blue, and the pedia says a medium planet there
   gets +9. There is no star column and no breakdown. `fo planet 505` (unowned) gives no population estimate at all.
   I could not tell whether the +9 is already in -0.8; if it is not, the planet would be a good colony. The adequate
   tiny planet at the same star was estimated correctly (5, real target 4.8-5 with "Very bright star +3"). Expected: a
   star column in `fo targets` and the estimate broken down (environment / size / star / techs), as `fo planet` does
   for owned planets.

**MEDIUM**
3. **Unexplained stability and influence contributions** (t53). `fo planet 385`: "target stability: ... Protection Focus
   +15.00; unknown -12.00" and "target influence: ... unknown -1.00". By t57 the line had disappeared. This made me
   keep a 17-pop planet on protection (no output) for 4 more turns. Expected: the name of the effect (e.g. recently
   conquered, or the species' opinion).
4. **Supply split between two adjacent systems that both showed as mine** (t48). `fo galaxy`: "Pay δ [165] ... me" and
   "Pay α [375] ... me(isolated)", the two connected by a lane. `fo empire`: "SUPPLY IS SPLIT ... Connect groups by
   extending supply range". Nothing says why two adjacent supplied systems do not connect (range 0 left at both ends).
   I moved my only warship there (obstructive), hoping that would fix it. It did not; CON_ORBITAL_CON did, 5 turns later.
   The planet meanwhile had -10 stability and -1 IP ("Not Connected to Empire Capital").
5. **Contradiction about policy cost** (t40-t50). The guide and `fo policy` say "adoption cost ... (one-time)", but
   status says "Every new colony and adopted policy costs influence each turn". In practice (adopting Propaganda, then
   Bootstrapping) income did not drop, so it is one-time. The wrong sentence makes IP planning harder for a BAD_INFLUENCE species.
6. **Influence forecast off after a de-adoption** (t45). `fo empire` after `fo de-adopt PLC_BUREAUCRACY`: "expected stockpile
   next turn 9.55". Real value: 8.55. Propaganda costs 8, so I nearly missed it by one turn.
7. **The inherited research queue had 119 techs.** Weapon refits, asteroid hulls etc. were in front of
   growth and research techs. I needed about 8 `research move/add` calls to put species-fitting techs first. There is no
   "show only the first N that will finish in K turns" view and no species-aware suggestion. Research-boosting picks
   for a GREAT_RESEARCH species had to come from my own knowledge (the guide list is generic).

**LOW**
8. Hercules "5 turns left" (t40) was produced on t44, 4 turns, because PP rose. Harmless.
9. `fo production options 235` on an outpost with no population: "with a crew of Chato [SP_CHATO] - the species of Morrig α III".
10. `fo stats`: PLANETS_INVADED stays 0 for me after the successful invasion of Pay α I on t44 (checked on t60).
11. `fo empires`: "military strength stat 109440" for my single ship (60 dmg x 376 HP = 22560). The formula is not explained.
12. Design numbers include species skills ("dmg/bout 60 (base 36)", "shields 24") but do not say how much comes from
    refinement techs and how much from the species.
13. `fo explore` refused both scouts on t40 because all 12 unexplored systems are inside enemy supply. The message is clear,
    but it leaves no safe option, and I never learned what lies beyond.
14. The status influence line changes during a turn (+0.75 at turn start, +1.75 after adopting Propaganda). This is
    correct (orders are included) but looks inconsistent at first sight.
15. With 45 IP idle there is no hint about what IP can be used for except policies and annexing, and no natives were known.

## 5. Verified predictions
| turn | prediction (command) | what happened | ok? |
|---|---|---|---|
| 40 | troop fleet to Pay α, ETA 4 turns (`fo move`) | arrived t44 | yes |
| 40 | outpost ship ETA 2, settles on arrival (`fo colonize`) | arrived t42, outpost t43 | yes |
| 40 | Hercules warship "5 turns left" | produced t44 (4 turns; PP grew) | ~ |
| 40 | stockpile next turn 3.52 after focus switch | 3.53 | yes |
| 44 | invasion: 12 troops vs 6.2 defenders | INVASION SUCCEEDED, garrison 5.8 | yes |
| 43 | BLD_COL_CHATO at Morrig α III "6 turns left" | produced t49, colony t50 | yes |
| 40/50 | `fo targets` est. pop 5 for Morrig α III | real target 5 (4.8 at t60), with the star bonus listed | yes |
| 45 | warship ETA 3 to Pay α | arrived t48 | yes |
| 45 | stockpile next turn 9.55 (after de-adopting Bureaucracy) | 8.55 | NO (-1) |
| 46 | stockpile 2.30 after adopting Propaganda | 2.30 | yes |
| 48 | CON_ORBITAL_CON 4 turns left | researched t52; supply split gone t53 | yes |
| 50 | stockpile 7.71 after adopting Bootstrapping | 8.60 | NO (+0.89) |
| 55 | BLD_COL_CHATO at Pay γ I 5 turns | produced t60 | yes |
| 49 | Crystal Guard shield 24 for Chato (GREAT shields) | not built, so not verified in combat | n/a |

Result: 10 correct, 1 roughly right, 2 wrong (both influence forecasts across a policy change).

## 6. What worked well
- `fo focus <planet>`, the what-if table per focus with stability, troops and the transition cost, made the
  focus decisions easy and was always right.
- `fo planet` breakdowns of population, research, influence and stability per effect, incl. species traits and liked or
  disliked policies. This is how I found the two disliked policies and the cost of Bureaucracy.
- The INVADE attention line ("`fo invade 1674 385` would take it this turn") and the clear invasion report.
- `fo colonize` from anywhere (auto-move then settle), `fo targets` with species columns and "[cannot colonise]" for
  Sleepers, and the hint about outpost + BLD_COL_<SPECIES>.
- Design and production numbers are computed for the species of the building planet (troops halved, shields raised, damage lowered).
- SUPPLY SPLIT, INFLUENCE and POLICIES warnings in status. `fo simulate` is clear and fast.
- Order replies are verified and always state the consequences (ETA, fuel, empire totals after the change).
