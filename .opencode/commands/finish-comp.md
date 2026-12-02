description: Run full tests, sync COMPONENT.md with real code, mark DONE
agent: build

Target component: $ARGUMENTS

You are running the FINISH step for the component above.

Run the complete test suite for this component. If anything fails, stop and report the failures. Do not mark DONE.
Read the real code. Update COMPONENT.md so that every schema, function signature and API contract matches the actual code exactly.
Check that every item in TASK.md is ticked "- [x]". If any is not, stop and list them.
Update PROGRESS.md: change this component to "- [x]" and set its status to DONE.
Print a short final report: tests run, tests passed, files created, and the final signatures other components will depend on.
