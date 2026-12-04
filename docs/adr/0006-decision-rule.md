# ADR 0006: The decision rule and the minimum effect size

- **Status:** Accepted, my reading listed for the owner's confirmation (2026-12-04)
- **Context:** The brief: "fine-tune only if C beats A or B by X at a lower total cost, with no safety regression".
  "A or B" can be read two ways: beat either one (beating only the weakest arm would justify a change that loses to
  the API), or beat the same model untuned **and** hold up against the API.
- **Decision:** C (or D) must beat B* (the better-prompted B, chosen on dev) by X = 5 points with a paired interval
  above 0, **and** be within 2 points of A (interval lower bound ≥ −5), **and** cost less over 12 months at the base
  volume, **and** keep valid output ≥ 99%, **and** show no safety regression. Full text: `docs/preregistration.md` §8.
- **Why 5 points:** with 250 held-out cases, one case is 0.4 points; 5 points is about 12 cases, larger than the
  run-to-run spread Stage 12 saw (under 1 point) and large enough to matter to a team weighing a new serving stack.
- **Why non-inferior to A, not "beats A":** a tuned model that equals the API at a fraction of the cost is worth
  having; demanding it beat the API by 5 points would make the rule unmeetable near the ceiling.
- **Trade-off:** the cost line depends on volume assumptions. The memo reports the break-even volume, so a reader
  with a different volume can redo the line.
