# Monte Carlo reversal probabilities

```sh
python3 mixaudit.py examples/swebench.csv --simulate 10000 --tv-budget 0.05 --seed 42 -o simulation
```

Read `simulation.json` or open `index.html`. The TV argument is a fraction and the web control uses percent. The CLI simulates the primary dataset. The report supports each preset and dropped CSV independently. Changing a constraint or simulation input clears the result. Manual scenario sliders do not change the simulation origin. Use 1 to 1,000,000 draws and a seed from 0 to 4,294,967,295. Use a separate output folder per experiment.

### What was sampled?

For other distance laws see [batch experiments](experiments.md). The default law named `relative-radial-v1` keeps each observed group score fixed. In each independent draw, begin at the original weights w and leave locked groups unchanged.

1. Draw one uniform number u in [0,1) per unlocked group in UTF-16 sort order using Mulberry32. Compute the weighted mean m of those numbers over unlocked groups only.
2. Set d = w × (u − m) for each unlocked group and zero elsewhere. The entries sum to zero. This gives larger groups larger typical absolute changes.
3. Follow the ray w + t d until the first active group bound or the TV limit. The TV limit on t equals twice the budget divided by the sum of absolute entries of d. Draw t uniformly from zero to the resulting limit. The original weights remain fixed for zero budget, fewer than two free groups, or a zero direction.
4. Compare scores for each originally non-tied pair. Count a strict reversal when the challenger's lead exceeds 1e-12. Count the joint event once per draw if any pair flips. All baseline ties give an undefined event, represented by null.

Directions have unequal reach. This law does not sample the feasible region uniformly. Results are conditional on these choices. The 95% Wilson intervals quantify Monte Carlo error per event only. They do not cover uncertainty about future task mixes, group accuracy or simultaneous inference over many pairs. A zero count alone cannot prove impossibility. Use exact margins for that question.

### Reading the demo

In the bundled SWE-bench Verified snapshot, 12 of 53 non-tied pairs can reverse within a 5% budget, allowing each pair a different adversarial shift. With no extra constraints and seed 42, 665 of 10,000 random shifts reversed at least one pair (6.65%, Wilson interval 6.18%–7.16%). These quantities use different denominators.

### Reproducing comparisons

Run `python3 -m unittest -v` with Node installed for the parity test. CI sets up Node explicitly. Normal use requires no Node. Tests execute the math from report.html against ten presets and a boundary case, both with and without constraints. Counts and labels must agree exactly. Floating-point comparisons use absolute tolerance 1e-10. The browser uses a 1e-12 tolerance at the strict TV threshold. Python uses exact fractions for the deterministic audit.

Starting with 0.7, Python paired bootstrap also uses the browser's Mulberry32 stream. Earlier releases used Python's random.Random, so bootstrap endpoints can change relative to 0.6 with the same seed. CSV row order matters for resampling. The simulation and bootstrap use separately initialized streams. Keep the original input and software version with the exported settings.
