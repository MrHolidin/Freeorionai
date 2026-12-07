# r3b - war test of the `fo` text interface (game g3b, empire Hegemony, takeover at turn 70)

Everything below was learned only from `fo` output (no source, no docs folder, no `fo py`).

## 1. Verdict

**Yes, with caveats.** An AI can fight and win a war through this interface: in 37 turns I eliminated one empire,
took 4 planets (1 annexation, 3 invasions), doubled PP and lost only 4 ships. Scouting, fleet and planet views,
invasion feedback, drydock repair forecasts, queue ETAs and diplomacy are reliable.
The caveats are all in *prediction*: `fo simulate` overstated my damage on attack (a conditional policy bonus was
counted), cannot model an enemy fleet that is coming to me, and silently uses stale HP; the "repair pending" line
was wrong for 4 turns running; and planet troop maxima jump without notice. Each of these could cost a fleet or a
troop stack. Several status hints also name commands that do not work as written.

## 2. How the game went

- Turns played: 70 -> 107 (37 turns). `fo` commands run: about 390. The machine was restarted at turn 107; the game
  resumed from the autosave with nothing lost (no orders were open).
- Start (t70): 26.75 PP, 13.87 RP, 172 IP (+4.84), 4 planets, 18 ships (incl. 3 immobile decoys, 6 scouts), war with all 3.
- End (t107): 52.63 PP, 35.30 RP, 215.5 IP (+2.99), 10 planets (9 populated, 1 outpost), 15 ships (12 warships).
- Planets gained: Reul I (annexed from Integration, t71, 90.6 IP); Reul II (invaded, t72, 16 troops vs 12.6);
  Homeworld Avior α I (Integration capital, invaded t89, 44 vs 33 - **Integration eliminated**); Loki γ II (natives,
  pop 20, invaded t96, 30 vs 24); outposts Rana α II (t74, then colony building) and Reul IV (t107). Planets lost: none.
- Battles:
  | turn | where / against | result |
  |---|---|---|
  | 79 | Avior α: 5 ships vs 17 ships + capital planet | I lost 1, killed 9 (mostly troopers); retreated after seeing the round-2 estimate |
  | 85 | Rha β: 2 Integration "Nemesis" cruisers came out to my staging fleet | both destroyed, no loss |
  | 87-88 | Avior α, second assault: 6 damaged ships vs 8 ships + planet | lost 2, killed 8, planet shot to 0/0 -> invasion |
  | 96-97 | Wen-chang: guard monster (Dyson Forest, 2080 HP) | destroyed in 2 rounds, no loss |
  | 97 | Loki β: deliberate recon of Concord's home with one scout | scout lost, full enemy order of battle obtained |
  | 107 | Rana α: Floater monster | destroyed, no loss |
  Ships lost under my command: 4 (3 warships, 1 scout). Ships destroyed: 21.
- Diplomacy: peace with Joining accepted on t70 at once and held to the end. Concord refused on t70, t89 and t97.
- Standing at t107 (`fo empires`): me 51.5 PP / 34.3 RP / military stat 40.1M; Concord 24.4 / 11 / 59.8M (1 planet,
  23 ships, sits at home); Joining 31.9 / 13.8 / 21.1M (6 planets). At t70 my military stat was 2.0M against 8.9M.
- War economy: designed 4 ships (Lancer, Lander, LLancer, GLancer) on the cheap static multicellular hull, moved
  to lasers (Laser 2-4) and Defense Grid shields, built a forward shipyard + drydock at Reul II, swapped
  Technocracy -> Moderation and Capital Markets -> Bureaucracy, adopted Flanking.
- Not achieved: no attack on Concord (`fo simulate 0 --with 2617,3311`: "you lose 5.5 of 9 ships ... enemy loses
  9.2 of 23" - a clear no). 215 IP ended unspent: nothing annexable was left and all policy slots were full.

## 3. Findings (sorted by severity)

### HIGH

**H1. `fo simulate` counts the conditional Flanking bonus that the attack will not get** (t77 -> t79)
`fo simulate 85 --with 2617,2816`: "you: 5 ships (372 raw dmg/bout ...) you deal ~1410, you take ~791 ... you lose
0.5 of 5 ships; enemy loses 13.3 of 17". Real combat 133: dealt 1152, took 792, lost 1, enemy lost 9.
My ships showed "42 x1" per mass driver while parked (Flanking: +6 when I have more stationary armed ships than
the enemy); in the fight every shot did 36 (and 18 against the shielded cruiser). Same in the second assault
(t85: predicted deal 1173 / lose 1.1 / "enemy wiped out 100%"; actual 989 / lost 2 / one ship survived) and on
arrival at Wen-chang. `fo parts` also lists "Mass Driver ... on your ships now 42" as if unconditional.
Expected: the estimate should use the damage valid at the target (17 enemy ships there -> no bonus; arriving
fleets are not "stationary"), or at least print "includes +6 Flanking, only if ...". The 18% error turned
"lose half a ship" into a retreat.

**H2. No estimate for an enemy fleet that is coming to me; status points to a command that cannot do it** (t84)
`fo status`: "! THREAT: armed Integration(E4) fleet unnamed [2588] (2 ships, dmg/bout 216, HP 576) heading to
Rha β [335] ... (`fo simulate 335` estimates a fight there)". `fo simulate 335` -> "No known hostile ships or armed
planets at Rha β [335] ...; nothing to simulate." `fo help simulate` has no option to add an enemy fleet.
Decision at stake: stand and fight or evacuate 5 warships and 40 troops. I had to compute by hand (and won).
Expected: simulate should include hostile fleets whose destination is the system, or accept `--against <fleet>`.

**H3. "Repair pending at the end of this turn" was false four turns in a row** (t70-t74)
`fo fleet 2612`: "HP 310/376 ... Repair pending at the end of this turn (drydock, self-repairing hull, techs):
+16 HP -> 326/376" on t70, t71, t73 and t74; HP stayed 310. Cause, found by experiment: the fleet was `aggressive`
in a system with an (unarmed, 0-defence) native planet, so a 1-damage "combat" happened every turn and combat
blocks repair. After `fo stance ... obstructive` the +16 arrived (t75). Nothing in `fo fleet`, the combat line
("ME dealt 1") or the guide links stance -> pointless combat -> no repair. With a drydock the same trap blocks the
full repair (I set the fleet obstructive before docking at Reul only because of this experiment).
Expected: "no repair while the fleet fights; it will fight here because it is aggressive and planet X is a target".

**H4. Planet troop maxima jump without warning; the forecast covers one turn only** (t70-71, t85-88)
t70 `fo planet 275`: "troops 12.55/12.73 ... change at the end of the turn to ... troops 12.73". t71: "troops
12.55/25.50 ... change ... to: ... troops 21.60". t85-t87 `fo planet 395`: 33/33 became "troops 33/43 ... to: 38".
Both times nothing announced the new maximum, and both invasions only succeeded because my siege fleet kept
shooting (troops then do not regenerate) and I landed on the first possible turn. An approach takes 3-6 turns, so
"how many troops do I need on arrival" cannot be answered from the tool. With the capital I had 44 against a
maximum of 43. Expected: show the troop maximum with its cause, state that bombardment freezes regeneration,
and warn when a target's max troops changed.

**H5. `fo simulate` on remembered fleets uses stale HP in the headline** (t93 -> t96)
`fo simulate 175 --with 2617`: "enemy: monster - 1 ship (18 raw dmg/bout, 788 HP) ... you deal ~936, you take ~54
... chance the enemy is wiped out this turn: 100%", with a note "remembered from turn 69 (may have left or
changed)" and "fighters/hangars ... NOT modelled". `fo fleet 1419` showed "+56 HP" regeneration per turn. Real
combat 156: the monster had 2080 max HP, survived with 976, I took 192. The notes are honest, but the same "100%"
is repeated in the `fo move` warning. Harmless here; against an armed enemy 24 turns stale it would not be.
Expected: no percentage (or a range) when the target was last seen N turns ago and regenerates.

### MEDIUM

**M1. `fo simulate` gives no invasion-relevant output.** t83 `fo simulate 85 --with 2617,1886,2985` (warships plus
troop ships): only "you lose 5.5 of 12 ships; enemy ... HP left 327 of 1102" (ships and planet lumped). The two
questions that decide an invasion - is the planet's shield 0 afterwards, and how many troops survive - are not
answered. "enemy wiped out 100%" (t85) was also printed when the planet was merely depleted and a scout survived.

**M2. Value of a conquest cannot be foreseen.** `fo planets --all` showed the enemy capital at "ind 22/22 res
11/11"; after capture (t89) its target was industry 5, research 5, supply range 2 -> 0. `fo planet` had attributed
"+12.50" industry to "Cultural Archives" (a building the planet kept) - really a capital bonus. I planned the war
around +22 PP. Expected: mark effects that disappear on capture, or give an "if you owned it" estimate as
`fo focus` does.

**M3. Annexation info is missing or wrong in `fo planet`.** (a) t70 `fo planet 425` and `275` (enemy colonies that
status offered: "can be annexed NOW for 90.6 IP") show no cost or conditions, although `fo help annex` and the guide
say "`fo planet <id>` shows the current cost and which requirement is missing". (b) Natives, t89 and t92
`fo planet 375`: "annexation currently NOT possible. Missing: ... the planet was conquered last turn (wait a
turn)" - false both times (never conquered; on t92 it was visible; the real obstacle was presumably supply). The
price went 308.7 -> 444.5 IP in 3 turns ("Opinion ... -2" -> "-4") with no reason given.

**M4. Status hints name commands that do not work as written.**
- t71/t88/t95: "`fo invade 395` would take it this turn" -> `fo invade 395`: "ERROR: missing arguments. Usage:
  fo invade <ship|fleet>[,...] <planet>" (exit 2). The fleet id is missing from the hint.
- t94: "`fo explore 1456 --bold` sends it there anyway" -> "fleet Recon Fleet 1456: NOT started ... the remaining
  unexplored systems are behind armed hostiles at Loki β [0]". I used `fo move 1456 0`.

**M5. Research queue: a tech cannot be moved down, with a wrong reason.** t70 `fo research move
PRO_INDUSTRY_CENTER_I 7` (and `8`): "No change: ... is already at position 2 of the research queue (its
prerequisites must stay before it)". Its prerequisite is researched. Workaround: move everything else up.

**M6. Drydock: cost and build rule not shown.** t79 `fo building-type BLD_SHIPYARD_ORBITAL_DRYDOCK`: no cost, no
min turns, "cannot be enqueued at any of your planets right now (location requirements not met or already
built)" followed by a raw condition dump. After queuing a shipyard, `fo build BLD_SHIPYARD_ORBITAL_DRYDOCK 275`
worked (20 PP). The queue then showed "0 PP/turn ... no progress (not funded)" for 4 turns without saying it
waits for the shipyard. Stability needed for repair is also not stated (t89 events: "could not start repairs ...
due to low Stability" on the captured capital, no threshold).

**M7. Unexplained fleet speeds and one wrong ETA.** t72 scout 2230 (design speed 90) listed with speed 45 at
Rha β, "ETA 2 turns" for 54 uu; t95 scout 1456 (design 75) "ETA 3 turns (speed 55)" to Loki β, arrived after 2.
Nothing explains the reduced speed. All other move ETAs I checked (about 20) were exact.

**M8. `fo path` / `fo move` threat lines understate a stack.** t101 `fo path 80 0`: "THREAT: Concord(E2) fleet
unnamed [2009] (1 ship, 90 dmg/bout ...); ... [2206] ...; ... [2465] ..." - three fleets, no "+N more", while 10
armed fleets (852 dmg/bout) sat there. `fo simulate` had the true total. Expected: a per-system sum.

**M9. Routine overhead: every new ship is its own fleet.** Each ship needed `merge` (and usually `stance`,
`hold`) and produced a "STATIONARY FLEETS without orders" reminder; about 40 of my commands. There is no rally
point, no "new ships join fleet X", and `fo merge` takes one source at a time.

**M10. "Next turn enemy ships arrive!" does not say who.** 9 such events (t71 ... t107), every one an unarmed
Floater monster; each needed `fo system <id>` to rule out an attack. Real threats get a proper "! THREAT" line, so
the event is noise that looks like an alarm.

**M11. Influence went from +9.30 to -0.66 per turn without a warning** (t88-t96: new planets, Bureaucracy, focus
changes). Each order printed its own effect correctly, but "Needs attention" never mentioned the slide or the
negative income. Conversely nothing suggests what to do with 200+ idle IP.

**M12. `fo targets` hides the shield problem for remembered natives.** t70/t89: Loki γ II "invade (> 24 troops)"
with "[seen t56]", while `fo planet 375` showed "shield 0/80" (old). Other rows say "shield 56 must be shot to 0".
I learned only from my own scout that a peaceful neighbour was besieging it and keeping the shield at 0.

**M13. Colony building price contradicts the guide.** Guide: "usually the cheapest way", `fo targets`: "much
cheaper"; t74 `fo production options 420`: "Colony of Abaddoni ... 68" PP against 69.2 PP for an outpost base.

### LOW

- L1. Guide: AIs answer peace "at once ... look at `fo diplomacy` right after proposing"; `fo help diplomacy`:
  "check `fo diplomacy` next turn". (At once is right.)
- L2. t89 chat line "[[PLAYER_LEFT_GAME,AI_4]]" from "-1", printed twice, untranslated.
- L3. t83 `fo design 2281` (an enemy design): "can be built at: Royal Dyson I [390]" although I lacked the part.
- L4. `fo planet` on an enemy planet: "adopted policies this species LIKES: PLC_MODERATION, PLC_PROPAGANDA" -
  mine or theirs is not said (they were mine).
- L5. `fo status --brief`: "Production queue: 4 items: A; B; C" lists three without "..." (t76, t81).
- L6. t97 `fo research add A B --front` put B before A.
- L7. `fo fleet`: "18 x1 +fighters 59x5" is ambiguous; `fo ship` is clear ("59 in hangars, 5 damage each,
  launch 4 per bout").
- L8. `fo system 0`: owner column "?" while the notes say "OWNED BY Concord(E2)"; def/shd/troops "0/0/0" for a
  never-scanned planet looks like real zeros.
- L9. Stockpile forecasts when annexing or adopting use the old income (t70: predicted 63.22, actual 62.09).
- L10. Very wide rows: `fo planets` (building list in notes), `fo targets` (over 300 characters), and `fo research`
  always reports the 100+ techs the previous AI queued.
- L11. t70 status: "STATIONARY FLEETS ... and 3 more" truncates the list it asks me to act on.
- L12. `fo simulate` for a fleet passing a native planet counts "0 ships ... 2 planets (0 dmg/bout, 2 defence+
  shield+infrastructure)" as an enemy and reports "chance the enemy is wiped out: 100%" (t70).

## 4. Verified predictions

| turn | prediction (source) | what happened |
|---|---|---|
| 70 | Reul I "will be annexed next turn for 90.6 IP" (`annex`) | annexed t71 - correct |
| 70 | stockpile next turn 63.22 IP (`adopt`) | 62.09 - off by 1.1 (old income used) |
| 70 | troop fleet to Reul "ETA 1 turn"; outpost ship "ETA 3"; warship "ETA 4" (`move`) | t71, t73, t74 - correct |
| 70 | Laser Weapons "3 turns left"; troop ship "2 turns left" (queues) | t73 and t72 - correct |
| 70 | Lancer x2 "next unit in 4 turns" (`build-ship`) | produced t74 - correct |
| 70-74 | "Repair pending ... +16 HP -> 326/376" (`fleet`) | no repair on 4 turns - **false** (H3) |
| 71 | invade 16 troops, "defending troops: 12.6" (`invade`) | captured, garrison 3.5 - correct |
| 73 | Moderation: "expected next turn: 64.80 IP (income +7.46)" | 65.11, +8.80 - close |
| 77 | assault: deal ~1410, take ~791, lose 0.5 of 5, enemy loses 13.3 of 17 (`simulate`) | 1152 / 792 / 1 / 9 - own damage **overstated** (H1) |
| 79 | round 2: "you lose 2.3 of 4 ships" (`simulate`) | not tested, I retreated on it |
| 83 | drydock "5 turns left" (`production`) | produced t88 - correct |
| 85 | 2nd assault: deal ~1173, take ~283, lose 1.1 of 6, "wiped out 100%" | 989 / 288 / 2 / 7 of 8 ships - **overstated** |
| 85 | Lander x3 parallel "3 turns left"; Force-Field "4 turns left" | t88 and t89 - correct |
| 87 | capital troops "33 ... change at end of turn to 38" unless attacked again | 33 on t88 (still attacked) - correct as worded |
| 88 | invade 44 troops, "defending troops: 33, shield: 0" | captured, garrison 11 - correct |
| 88 | Bureaucracy: "expected next turn: 177.75 IP (income +6.88)" | 178.19, +6.34 - close |
| 92 | drydock: "+536 HP -> 1280/1280" (`fleet`); t100 "+288 -> 1584/1584" | fully repaired both times - correct |
| 92 | troop fleet to Loki γ "ETA 3 turns, fuel needed 2 of 2" | arrived t95 - correct |
| 93 | monster: deal ~936, take ~54, "wiped out 100%" (stale HP 788) | 1080 dealt, 192 taken, monster survived - **false** (H5) |
| 95 | scout to Loki β "ETA 3 turns (speed 55)" | arrived after 2 - **wrong** (M7) |
| 95 | invade 30 troops, "defending troops: 24" | captured, garrison 6 - correct |
| 96 | monster round 2: deal ~1248, take ~72, wiped 100% | 1248 dealt, destroyed, 192 taken (fighters not modelled, as noted) |
| 99 | GLancer "next unit in 3 turns"; Barrier Shield "4 turns left" | t102 and t103 - correct |
| 103 | Floater: "you deal ~348 ... wiped out 100%", home fleet "ETA 2 turns" | arrived t105, target had left; fought t107: dealt 348, destroyed - correct |

24 rows, 23 checked: 15 correct, 3 close, 5 wrong (4 of the 5 are combat or repair estimates).

## 5. What worked well

- The guide and `help` were enough to play from zero; error messages name the fix (`fo scrap <fleet>` -> the ship id).
- `fo invade` feedback: running total, defender troops, shield, and next turn "INVASION SUCCEEDED ... garrison is
  now 3.5 troops". The "! INVADE" and "! ANNEX ... can be annexed NOW for 90.6 IP" reminders found both early wins.
- `fo combat <id>`: per-ship shots, hits, HP. It let me find the cause of H1 and showed that a planet shoots with
  its *current* defence (90, 90, 90, 18). A lost scout's combat report gave Concord's whole order of battle.
- `fo simulate` once its inputs are fresh and no conditional bonus is involved (round 2 at Wen-chang, the
  Floater, the "do not attack Concord" answer), and the estimate repeated inside `fo move` warnings.
- `fo focus <planet>` what-if table and the immediate empire totals after `adopt` / `focus`; `fo policies`
  like/dislike column; `fo design-create` answering with real damage, HP and cost; `fo design` on enemy designs.
- Fog-of-war marking ("LAST SEEN turn 52", "ALL VALUES BELOW ARE OLD"), supply and fuel text in `fo move` /
  `fo path` ("fuel needed 2 of 2", "cannot reverse mid-lane"); no fleet was ever stranded.
- Diplomacy: the answer is visible at once in `fo diplomacy` and repeated next turn ("NOT accepted" / "ACCEPTED").
- Queue ETAs, drydock repair forecasts and move ETAs were exact with one exception (M7); `fo orders` / `fo undo`,
  `fo hold`, `fo explore`, `fo notes` and `--brief` kept quiet turns at 1-3 commands.
