# Teammate gaps: who teams with whom, and which pairs are suspiciously missing

Files:
- `pairs.py`: the analysis. Run it as `python3 analysis/teammate_gaps/pairs.py out.json`; it needs numpy and networkx. It reads `results/teams.json`, `results/legacy.json` and `results/ratings.json`.
- `out.json`: the full output, with the top 150 missing pairs. `data.json` is the trimmed copy the page loads (top 80 missing pairs, top 30 breakups).
- `teammate-gaps.html`: the report page. It fetches `data.json` from the same folder.

## Key stats and ML ideas (for a lesson, demo or notebook)

1. **Pick the data the question needs.** Only self-chosen teams can show whether a pair avoids each other. Drafts, mixers, leagues and Camp assign teams, so they were dropped. That leaves 163 bring-your-own-team events and 1,678 teams. Players with fewer than 4 events were dropped too, since they give too little evidence. That leaves 519 core players.

2. **Turn the graph into a pair × event dataset.** Each observation is one pair of players who both attended an event, and the label is whether they were on the same team. That gives 283k observations over 80k pairs, with a base rate of 4.2%. Absence becomes measurable: a pair who never met can't be "missing", but a pair who met 15 times and never teamed can.

3. **The model is a logistic regression fitted by hand with IRLS (Newton's method), with a tiny ridge term.** Features:
   - same home scene
   - log(1 + common teammates)
   - both are queens
   - log event size
   - log events attended
   - skill gap and skill sum (from Weng-Lin μ)
   - legacy event

   Same scene dominates, at about 23× the odds. Common teammates help mostly across scenes; the interaction term is negative. Bigger events dilute the chance of any one pairing.

4. **Avoid leakage when counting common neighbours.** If A and B were on a team with C, C would count as a common teammate only because A and B teamed. So common teammates are counted only from teams the pair did not share. Without this, pairs who teamed would always look more connected.

5. **Check calibration before trusting surprise.** Deciles of predicted probability match observed rates (top decile: 19% predicted, 18% observed), so the per-event probabilities can be used as a null model.

6. **Compute a surprise score from the null.** For a pair, expected teamings E = Σ pᵢ over shared events, and P(never teamed) = Π(1 − pᵢ). Rank pairs by E (or by P(never)) among those who never teamed. Top example: E = 4.3 over 15 shared events, P(never) ≈ 0.5%.

7. **Run a global excess test, the multiple-comparisons sanity check.** With 80k pairs, some low-probability zeros happen by chance. Under the model, the expected number of never-teamed pairs with P(never) < t is Σ P(never) over pairs with P(never) < t. Observed against expected:

   | P(never) below | Observed | Expected |
   |---|---|---|
   | 20% | 199 | 113 |
   | 5% | 21 | 5.5 |
   | 1% | 3 | 0.3 |

   That is a real excess of missing pairs, about 4× at the tail.

8. **Know the model's limits (good for a lesson).**
   - Pairs aren't independent: a team has five seats, so a hub with many friends must miss some. That alone produces some "excess". A better null would permute team assignments within each event while keeping team sizes and scene mix.
   - Home scene is the player's current scene, so movers look like they shared a scene the whole time.
   - "Never teamed" isn't proof of avoidance; both playing queen or schedules can explain it.

9. **Graph descriptives.**
   - The core co-team graph has 519 nodes and 7,244 edges, with average clustering 0.36.
   - Louvain communities reach modularity 0.48 and split cleanly by region: PDX/SEA, Carolinas/Columbus, Chicago, NYC/Mid-Atlantic, SF/SLC.

10. **Find temporal breakups.** These are pairs who teamed 3 or more times, then both attended 3 or more later events without teaming. It's a simple change-point view of the same graph; for example, 9 teams together, then 10 events apart.

Diversity sampling was not part of this work.
