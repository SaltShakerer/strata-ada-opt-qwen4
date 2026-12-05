"""Novel text generator + controlled verify-width cost.

Two problems this solves:

1. `prompt_size.build()` REPEATS a fixed unit. A repeated prompt is exactly what the lookup
   drafter exists to catch, so tpr rises (measured 1.88 on it) and tok/s flatters the engine
   without ms/round moving. The law says compare on ms/round, and the honest single-stream
   baseline is *undraftable* text (tpr ~1.0-1.1).

2. To measure the engine's cost per verify width T with no prompt dependence, pair
   `--spec-oracle` (every drafted row is accepted, so tpr == T by construction) with
   `STRATA_SPEC_T_CYCLE` (the width cycles 1..spec so one run prices every width).

Both are bench-only engine paths that already exist; no source change is needed.
"""
from __future__ import annotations

import random
import sys
import os
from pathlib import Path

HERE = Path(os.environ.get("STRATA_BENCH_ROOT", r"C:\Strata-Qwen4-Bench"))
sys.path.insert(0, str(HERE))

# A moderately large, morphologically dull vocabulary. Uniform sampling makes every
# token ~3.3 bits of surprise and gives the lookup drafter essentially nothing to match:
# the chance a k-gram recurs is tiny for k>=8.
_WORDS = """
abacus abstain absurd accent acclaim across adapt admire advice aerial afford agency agenda
albeit album alert algae align alloy almond alter alumni amaze amber ample anchor angel angle
animate annex annual answer anthem anxiety apart appeal appear apple apply appoint apron arch
ardent argue arise armor aroma array arrow artist ascend aspect aspire assert assign assist
assume astute atlas atom attain attic audible august author autumn avenue avoid awake award
aware axis bacon badge baffle bagel baker balance balcony ballad ballot bamboo bandit banner
banter barrel basalt basic basket batch batter beacon beading beamy bearer become bedrock
before begin behalf behave belfry belief belong below bench bengal berry beside better beyond
bicycle bidder binary binder biology birch biscuit bishop bistro bitter bivouac blazer bleach
blend bless blight blink blizzard block bloom blossom blue bluff blunt board boast bodily
boiler bold bolster bonfire bonnet bonus border borrow bottle bottom bought boulder bounce
bounty bout boxer bracket braid branch brand brass brave bread breeze brick bridge brief
bright brine brisk broad bronze brook broom brush bubble bucket buckle budget buffalo builder
bulky bullet bundle bunker burden bureau burst bushel butler butter button buyout buzzard
cabin cable cactus cadre cagey cairn calico calm camel camera camp campus canal candor canine
canopy canvas canyon capable cape capital caption capture carbon cargo carmel carpet carrot
carve cascade casino casual catalog catcher cattle caucus causal caution cavalry cedar ceiling
celery cellar cement census center ceramic cereal certain chafe chain chalk chamber champ
change channel chant chaos chapel charge charity charm chart chase chaste chatty cheap check
cheek cheer cheese cherry chess chest chew chicken chief child chili chime chimney chirp choice
choir choose chop chorus chrome chuckle cider cinder cinema circle circus citadel citizen civic
clad claim clamp clan clarity clash clasp class clause claw clay clean clear cleat clerk clever
cliff climate climb cling clinic clip cloak clock clone close cloth cloud clover clown club
clump cluster clutch coach coal coast cobalt cobble cocoa code coffee cohort coil coin collar
collect colony column comb combat comet comfort comic command comment common compact company
compass compel complex compost compute comrade concert concrete concur conduct cone confess
confide conifer connect conquer console consul consult contact contain content contest context
control convert convex convey convoy cook cool copper coral cord core corgi cork corn corner
corral corridor cosmic cottage cotton couch cough council count county couple coupon courage
course cousin cover covert cozy crab cradle craft crane crater crave crawl crayon create
creature credit creek creep crest crew cricket crimson crisp critic crochet crocus crop cross
"""
WORDS = _WORDS.split()


def novel(target_tokens: int, seed: int, tag: str = "novel",
          cpt: float = 5.348, words=None) -> str:
    """Uniform random word stream. No k-gram recurrence, so tpr stays ~1.0-1.1."""
    rng = random.Random(seed)
    w = words or WORDS
    want = max(64, int((target_tokens - 32) * cpt / 6.0))   # ~6 chars per word incl. space
    line = " ".join(rng.choice(w) for _ in range(want))
    return f"[{tag} {seed}] {line}\n\nIn three sentences, summarise the dominant theme above."


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "preview":
        t = novel(2048, 7)
        print(f"chars={len(t)} est_tokens={len(t)/5.348:.0f}")
        print(t[:400])
        return
    print(f"words={len(WORDS)}")


if __name__ == "__main__":
    main()
