# Policy

Risk tiers, repair rules and agent limits. Changes here always need the highest level of review.

`risk-tiers.json` maps file paths to tiers T0 to T3. The highest matching tier wins, and unknown paths are T2. `scripts/risk-tier.ts` prints the result. `risk-tiers-tests.json` does the same for the test repository. There, `scripts/check_case_changes.py` also keeps case changes and test changes in separate pull requests.
