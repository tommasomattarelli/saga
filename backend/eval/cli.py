"""Single entry point for SAGA evaluations; each subcommand keeps its own scope."""

import argparse
import asyncio
import importlib
import inspect
import sys

# TODO: fold remaining harnesses here once they expose a real main(); support/ and probes/
# are libraries, not commands, and recall still has no entry point.
TARGETS = {
    "cache": "eval.cache.probe",
    "smoke": "eval.smoke.model_smoke",
    "dialogue": "eval.dialogue.suite",
    "integrated-memory": "eval.integrated_memory.cli",
    "attribution": "eval.attribution.cli",
    "memory-scenarios-build": "eval.memory_scenarios.build",
    "scenario-build": "eval.scenario_tools.build",
    "memory-capture": "eval.memory_capture",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="list available harnesses")
    parser.add_argument("harness", nargs="?", choices=sorted(TARGETS))
    args, rest = parser.parse_known_args()
    if args.list:
        print("\n".join(sorted(TARGETS)))
        return
    if args.harness is None:
        parser.error("a harness is required (or use --list)")
    target = TARGETS[args.harness]
    module = importlib.import_module(target)
    sys.argv = [target, *rest]
    result = module.main()
    if inspect.isawaitable(result):
        asyncio.run(result)


if __name__ == "__main__":
    main()
