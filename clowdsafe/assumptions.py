"""Every number the simulation rests on, in one place, with where it comes from.

The report prints this list (requirement Q-7). `status` is one of
  tested       checked by our own experiments (P-numbers: see docs/challenges.md)
  textbook     a published value we took over without testing it on real people
  placeholder  a guess that must be replaced by data before a result is trusted
"""
RADIUS = 0.17
DT = 0.05
DOOR_FLOW = 1.3
STAIR_SPEED = 0.55
STAIR_FLOW = {"straight": 1.01, "turning": 0.82}  # P7
STAIR_PLACES = 2.5
TOP_FLOOR_MARGIN = 0.09
ESCALATOR_SPEED = 0.5
ESCALATOR_FLOW = 1.67
STAIR_RUN = 1.8
WALK_MEAN, WALK_SD, WALK_MIN, WALK_MAX = 1.25, 0.2, 0.6, 2.0
KNOWS_REGULAR, KNOWS_VISITOR = 0.85, 0.10
REACT_SIGMA = {"alike": 0.3, "typical": 0.6, "mixed": 0.9}

ASSUMPTIONS = [
    ("tested", "Door flow", f"Doors of 1 m and wider let about {DOOR_FLOW} people per metre of width through each second. "
     f"We set the body size (radius {RADIUS} m) to reproduce this textbook value (P6), and limit exits to it."),
    ("tested", "Floors and stairs", "Each floor is simulated on its own and joined by stairs. Against a fully simulated stair the whole "
     "building was within 5 %. Single floors came out up to 9 % too fast, so floor times carry that margin (P7)."),
    ("tested", "Which exit people take", f"People use the exits they know, not simply the nearest. Everybody knows the entrance they came in "
     f"by. Regulars know each other exit with a chance of {KNOWS_REGULAR:.0%}, other visitors {KNOWS_VISITOR:.0%}. Checked on one real "
     "fire (P11); the chances themselves are estimates."),
    ("textbook", "Walking speed", f"{WALK_MEAN} m/s on average, most people between {WALK_MEAN - 2 * WALK_SD:.2f} and "
     f"{WALK_MEAN + 2 * WALK_SD:.2f} m/s. Children, older people and wheelchair users are not modelled separately yet."),
    ("textbook", "Running escalators", f"Carry people at {ESCALATOR_SPEED} m/s and up to {ESCALATOR_FLOW} people per metre of width each second."),
    ("placeholder", "Speed on stairs", f"{STAIR_SPEED:.0%} of the walking speed on the flat, up or down. Stair flow depends on it: "
     f"{STAIR_FLOW['straight']} people per metre and second on straight stairs, {STAIR_FLOW['turning']} on turning ones."),
    ("placeholder", "Reaction to the alarm", "The time before people start to leave is the value you typed, with a long tail of slow people. "
     "Published delays for shops have not been built in yet."),
    ("placeholder", "Arrivals over the day", "When the number of people is predicted, arrivals peak at lunch and in the early evening. "
     "The shape is invented until real visitor counts are used."),
    ("placeholder", "Nobody changes their mind", "People keep the exit they chose, even if it is crowded. They do not follow others, look for "
     "their family, or fall."),
]
