"""Concrete effects of species traits (tags), taken from default/scripting/species/species_macros.

Each entry: tag -> text with numbers.  {W} is replaced by the weapon/shield factor of the game
(game rule RULE_SHIP_WEAPON_DAMAGE_FACTOR, normally 6).  Tags that have no gameplay effect of their
own (PEDIA_*, CTRL_*, AVERAGE_*) are not listed.
"""

_MULT = {"ULTIMATE": 3.0, "GREAT": 2.0, "GOOD": 1.5, "BAD": 0.75, "VERY_BAD": 0.5}


def _focus_scaling(res, focus, mult):
    return ("x%g on the %s that a %s-focused planet has collected before the scaling step (mainly the basic focus output "
            "0.2 per pop); most tech, building and policy bonuses are added after that step and are NOT multiplied, so the whole "
            "planet changes by much less than x%g. `fo planet <id>` shows the species line in the %s accounting."
            % (mult, res, focus, mult, res))


TRAITS = {}
for _q, _m in _MULT.items():
    TRAITS[_q + "_INDUSTRY"] = _focus_scaling("industry", "industry", _m)
    TRAITS[_q + "_RESEARCH"] = _focus_scaling("research", "research", _m)
TRAITS.update({
    "NO_INDUSTRY": "produces no industry at all (no industry focus).",
    "NO_RESEARCH": "produces no research at all (no research focus).",
    "NO_INFLUENCE": "produces no influence (no influence focus), but still pays colony upkeep.",
    "VERY_BAD_INFLUENCE": "influence-focused planets: influence -33% of the value before scaling (focus gives +1 per sqrt(pop) before this).",
    "BAD_INFLUENCE": "influence-focused planets: influence -20% of the value before scaling (focus gives +1 per sqrt(pop) before this).",
    "GOOD_INFLUENCE": "influence-focused planets: influence +25% of the value before scaling.",
    "GREAT_INFLUENCE": "influence-focused planets: influence +50% of the value before scaling.",
    "ULTIMATE_INFLUENCE": "influence-focused planets: influence +100% of the value before scaling.",
    "EXTREMELY_BAD_POPULATION": "target population -75% of the environment/tech part (applied at the population scaling step).",
    "VERY_BAD_POPULATION": "target population -50% of the environment/tech part (population scaling step).",
    "BAD_POPULATION": "target population -25% of the environment/tech part (population scaling step; e.g. Good Environment +12 -> -3).",
    "GOOD_POPULATION": "target population +25% of the environment/tech part (population scaling step).",
    "GREAT_POPULATION": "target population +50% of the environment/tech part (population scaling step).",
    "VERY_BAD_HAPPINESS": "target stability -5 on every planet of this species.",
    "BAD_HAPPINESS": "target stability -2.5 on every planet of this species.",
    "GOOD_HAPPINESS": "target stability +2.5 on every planet of this species.",
    "GREAT_HAPPINESS": "target stability +5 on every planet of this species.",
    "INDEPENDENT_HAPPINESS": "stability is not affected by the empire's policies being liked/disliked in the usual way (see fo pedia INDEPENDENT_HAPPINESS).",
    "VERY_BAD_SUPPLY": "planet supply range -1 from the species (average species get +1).",
    "BAD_SUPPLY": "planet supply range +0 from the species (average species get +1).",
    "AVERAGE_SUPPLY": "planet supply range +1 from the species.",
    "GREAT_SUPPLY": "planet supply range +2 from the species (average species get +1).",
    "ULTIMATE_SUPPLY": "planet supply range +3 from the species (average species get +1).",
    "BAD_OFFENSE_TROOPS": "troop pods on ships built at planets of this species carry x0.5 troops (GT_TROOP_POD 2 -> 1).",
    "GOOD_OFFENSE_TROOPS": "troop pods on ships built at planets of this species carry x1.5 troops (GT_TROOP_POD 2 -> 3).",
    "GREAT_OFFENSE_TROOPS": "troop pods on ships built at planets of this species carry x2 troops (GT_TROOP_POD 2 -> 4).",
    "NO_OFFENSE_TROOPS": "ships built at planets of this species cannot carry troops (troop pods give 0).",
    "BAD_WEAPONS": "ship weapons of ships crewed by this species: damage per shot -1/-2/-3/-5 x{W} at upgrade tiers 1/2/3/4 of "
                   "mass driver, laser, plasma, death ray (i.e. -{W1} per shot at tier 1); flak -1; fighters (hangars) -1 per fighter shot.",
    "GOOD_WEAPONS": "ship weapons: damage per shot +1/+2/+3/+5 x{W} at upgrade tiers 1/2/3/4 (+{W1} per shot at tier 1); fighters +1.5.",
    "GREAT_WEAPONS": "ship weapons: damage per shot +2/+4/+6/+10 x{W} at upgrade tiers 1/2/3/4 (+{W2} per shot at tier 1, e.g. a "
                     "mass driver 18 -> 30); fighters +3. `fo design` already includes it for the crew of the building planet.",
    "ULTIMATE_WEAPONS": "ship weapons: damage per shot +3/+6/+9/+15 x{W} at upgrade tiers 1/2/3/4; fighters +4.5.",
    "BAD_SHIP_SHIELDS": "ship shields: -0.5/-1/-1.5/-2/-2.5 x{W} for defense grid/deflector/plasma/multi-spectral/blackshield.",
    "GOOD_SHIP_SHIELDS": "ship shields: +0.5/+1/+1.5/+2/+2.5 x{W} for defense grid/deflector/plasma/multi-spectral/blackshield.",
    "GREAT_SHIP_SHIELDS": "ship shields: +1/+2/+3/+4/+5 x{W} for defense grid/deflector/plasma/multi-spectral/blackshield.",
    "ULTIMATE_SHIP_SHIELDS": "ship shields: +1.5/+3/+4.5/+6/+7.5 x{W} for defense grid/deflector/plasma/multi-spectral/blackshield.",
    "BAD_DETECTION": "planet detection range -20, ship detection range -9.",
    "GOOD_DETECTION": "planet and ship detection range +25.",
    "GREAT_DETECTION": "planet and ship detection range +50.",
    "ULTIMATE_DETECTION": "planet and ship detection range +100.",
    "BAD_STEALTH": "planets of this species have stealth -20 (easier to see).",
    "GOOD_STEALTH": "planets of this species have stealth +20; enemies need that much more detection strength to see them.",
    "GREAT_STEALTH": "planets of this species have stealth +40.",
    "ULTIMATE_STEALTH": "planets of this species have stealth +60.",
    "BAD_FUEL": "ships crewed by this species have max fuel -0.5.",
    "GOOD_FUEL": "ships crewed by this species have max fuel +0.5.",
    "GREAT_FUEL": "ships crewed by this species have max fuel +1.",
    "BAD_STOCKPILE": "imperial stockpile extraction: 0.5 x 0.02 = 0.01 PP per pop (average species 0.02 per pop).",
    "GOOD_STOCKPILE": "imperial stockpile extraction: 3 x 0.02 = 0.06 PP per pop (average 0.02 per pop).",
    "GREAT_STOCKPILE": "imperial stockpile extraction: 10 x 0.02 = 0.2 PP per pop (average 0.02 per pop).",
    "ULTIMATE_STOCKPILE": "imperial stockpile extraction: 15 x 0.02 = 0.3 PP per pop (average 0.02 per pop).",
    "GOOD_PLANETARY_SHIELDS": "planets of this species get extra max shield (see fo pedia GOOD_PLANETARY_SHIELDS).",
    "PHOTOTROPHIC": "target population depends on the star: blue +3, white +1.5, (yellow 0), orange/red -1, dim/no star -10, "
                    "each x planet size factor (tiny 1 ... huge 6 / gas giant 6 / asteroids 3). `fo targets` shows the star.",
    "SELF_SUSTAINING": "target population +3 x planet size factor on every planet (same as three growth specials).",
    "GASEOUS": "target population -50% of the environment/tech part; can live on gas giants (see environments).",
    "LIGHT_SENSITIVE": "target population -2 x size at blue stars, -1 x size at white stars.",
    "LITHIC": "class LITHIC: target population can be raised by the growth focus on planets with LITHIC growth specials "
              "(and by the growth techs that need them); no direct numbers.",
    "ORGANIC": "class ORGANIC: target population can be raised by growth specials of the organic class on growth-focused planets "
               "(and by organic hull techs); no direct numbers.",
    "ROBOTIC": "class ROBOTIC: target population can be raised by robotic-class growth specials on growth-focused planets.",
    "TELEPATHIC": "telepathic: sees populated planets nearby regardless of stealth and gets stability bonuses from some policies "
                  "(see fo pedia TELEPATHIC_DETECTION_DESC).",
    "XENOPHOBIC": "XENOPHOBIC: target stability of every planet of this species -0.5 x (5 - jumps) for each VISIBLE planet of "
                  "another species within 4 jumps (-2.5 in the same system, -0.5 at 4 jumps; Exobots/low-brainpower species and "
                  "planets with a Concentration Camp do not count; your own planets do not count if PLC_RACIAL_PURITY is "
                  "adopted). Other species near them also lose stability ('harassment'). Starts with tech CON_CONC_CAMP. "
                  "`fo planet <id>` lists the alien planets that count.",
    "ARTISTIC": "ARTISTIC: with policy PLC_ARTISAN_WORKSHOPS adopted, each planet of this species gives +2 influence when "
                "influence-focused (stability >= 1) or +0.5 otherwise (stability >= 10).",
    "ADAPTIVE": "ADAPTIVE: an empire owning a planet of this species pays half the research cost for GRO_SYMBIOTIC_BIO, "
                "GRO_XENO_GENETICS and GRO_XENO_HYBRIDS.",
    "NO_TERRAFORM": "planets of this species cannot be terraformed.",
    "STYLISH": "stylish: liked/disliked opinion effects of some buildings are stronger (no direct numbers in the scripts).",
    "SNEAKY": "sneaky: extra stealth for this species' planets and ships (see fo pedia SNEAKY_TEXT).",
    "LOW_BRAINPOWER": "low brainpower: does not count for xenophobic species, has no opinion effects.",
    "PRIMITIVE": "primitive native species: cannot build ships or colonise.",
    "CAN_NOT_COLONIZE": "cannot build colony ships / colony buildings.",
    "DESTROYED_ON_CONQUEST": "the population is destroyed when the planet is invaded.",
    "HAEMAESTHETIC_DETECTION": "special detection (see fo pedia HAEMAESTHETIC_DETECTION).",
    "INFINITE_DETECTION": "sees everything in detection range regardless of stealth.",
    "INFINITE_STEALTH": "cannot be detected.",
})

# stringtable keys that describe a tag (first that exists wins)
def desc_keys(tag):
    k = [tag + "_DESC", tag + "_SPECIES_TEXT", tag + "_TEXT", tag + "_TRAIT_DESC", tag + "_SPECIES_TRAIT_TEXT", tag + "_SPECIES_CLASS_DESC"]
    if tag.endswith("_SHIP_SHIELDS"):
        k.insert(0, tag[:-1] + "_DESC")
    if tag == "TELEPATHIC":
        k.insert(0, "TELEPATHIC_DETECTION_DESC")
    return k


SKIP_PREFIX = ("PEDIA_", "CTRL_", "AVERAGE_")


def gameplay_tags(sp):
    """All tags of a species that have a gameplay effect, in the species' own order."""
    out = []
    for tag in sp.tags:
        if tag.startswith(SKIP_PREFIX) and tag != "AVERAGE_SUPPLY":
            continue
        out.append(tag)
    return out


def effect_text(tag, weapon_factor=6.0):
    txt = TRAITS.get(tag)
    if not txt:
        return None
    w = weapon_factor
    return (txt.replace("{W}", "%g" % w).replace("{W1}", "%g" % w).replace("{W2}", "%g" % (2 * w)))
