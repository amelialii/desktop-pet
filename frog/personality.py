"""How the frog talks and behaves at each personality level. Edit the lines freely."""
import random

LEVELS = ["Chill", "Normal", "Unhinged"]

# Seconds between unprompted reactions (None = never), per level.
RANDOM_REACT_EVERY = [None, (60, 150), (10, 30)]
# How hard the frog vibrates while working, in px.
WORK_JITTER = [1.0, 2.5, 6.0]
# Chance that an unprompted reaction is a full spin instead of a laugh.
SPIN_CHANCE = [0.0, 0.1, 0.35]

LINES = {
    "working": [
        ["on it."],
        ["on it!", "chewing…", "one sec"],
        ["NOM NOM NOM", "DESTROYING IT (lovingly)", "AAAAAAAAA", "brrrrrrrr"],
    ],
    "done": [
        ["done."],
        ["done!", "ta-da", "here you go"],
        ["HAHAHAHA DONE", "I AM SO GOOD AT THIS", "FEAR ME"],
    ],
    "fail": [
        ["couldn't do that."],
        ["hmm, nope", "that didn't work"],
        ["WHAT IS THIS", "I REFUSE", "spit it out. ptoo."],
    ],
    "cant_eat": [
        ["not something I can do."],
        ["I don't know what to do with that", "not my department"],
        ["I'M NOT EATING THAT", "that is NOT food"],
    ],
    "busy": [
        ["busy, one moment."],
        ["hold on, still working"],
        ["ONE THING AT A TIME"],
    ],
    "dragged": [
        [""],
        ["", "", "whoa"],
        ["PUT ME DOWN", "WHEEEE", "kidnapping!!", ""],
    ],
    "poke": [
        [""],
        ["", "", "hi"],
        ["what.", "HELLO", "don't.", "hehe"],
    ],
    "level": [
        ["ok. chill mode."],
        ["normal mode"],
        ["UNHINGED MODE ACTIVATED"],
    ],
    "focus_start": [
        ["focus time."],
        ["ok, reading time! you focus too", "let's focus"],
        ["BOOK. NOW. LOCK IN", "no more scrolling. READ"],
    ],
    "focus_done": [
        ["time for a break."],
        ["nice work! break time", "done! go stretch"],
        ["FREEDOM!!! STAND UP", "BOOK CLOSED. GO TOUCH GRASS"],
    ],
    "break_done": [
        ["break's over."],
        ["break's over, ready?", "back to it?"],
        ["BREAK OVER. GET BACK HERE", "the book is calling you"],
    ],
    "pocket_in": [
        ["in the pocket."],
        ["got it, it's in my pocket", "keeping it safe for you"],
        ["MINE NOW (jk it's in my pocket)", "*stuffs it in pocket*"],
    ],
    "pocket_out": [
        ["here."],
        ["here you go!", "there you go"],
        ["TAKE IT", "*spits it out*"],
    ],
    "pocket_empty": [
        ["pocket emptied."],
        ["pocket's empty now", "all clear"],
        ["pocket EMPTY. feed me more"],
    ],
    "caught": [
        ["screenshot caught."],
        ["caught it!", "got your screenshot!"],
        ["CAUGHT IT!!!", "*snatches screenshot*"],
    ],
    "copied": [
        ["copied."],
        ["copied!", "ready to paste"],
        ["COPIED. GO PASTE IT"],
    ],
    "tossed": [
        ["moved to Trash."],
        ["tossed it!", "in the trash it goes"],
        ["YEET", "*throws it in the trash*"],
    ],
    "link_cleaned": [
        ["link cleaned."],
        ["cleaned your link!", "trackers removed"],
        ["TRACKERS EATEN", "your link is CLEAN now"],
    ],
    "link_already_clean": [
        ["that link was already clean."],
        ["that link was already clean"],
        ["nothing to eat in that link :("],
    ],
}


def line(kind: str, level: int) -> str:
    return random.choice(LINES[kind][level])
