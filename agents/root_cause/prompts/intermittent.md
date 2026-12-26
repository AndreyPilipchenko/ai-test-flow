This test failed in the first run and passed in the second run, although nothing changed: same application version, same test code, healthy application. So the failure is intermittent. That describes what was seen. It is not a cause.

- Find out what is unstable: the application, the test or the environment. A real defect of the application may appear only sometimes.
- Compare both runs in the order of time, and look for the first difference before the failed check.
- Files in second/ belong to the run that passed. Its log lines are not shown at first. They can be found with a search for the start of their time, for example "2026-01-31T10:15:2" for ten seconds. second/outcomes.json shows when the test ran.
- That the second run passed supports no cause and speaks against none. A quote must show what happened, not only the two results.
- If the evidence does not show what is unstable, the cause is not known.
