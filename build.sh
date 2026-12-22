#!/usr/bin/env bash
# Regenerate every output, run all checks and copy the results to production/, renders/ and docs/architecture/.
# Usage: ./build.sh [--route]    --route also re-runs the board routing (seed 7, a few minutes) first.
# Needs Nix (nix-shell) for the Python environments, all from the nixpkgs revision locked in flake.lock
# (read through nix/nixpkgs.nix, so without the flakes feature).
# The independent sections run in parallel. Each one stops at its first failed step. Their outputs are printed
# in the order the sections are listed below, each in one piece once it and the ones before it have ended. The
# build fails (exit 1) if any section failed, after all of them have finished. Ctrl-C (or SIGTERM, SIGHUP,
# SIGQUIT) stops the routing and the sections and exits 1.
set -euo pipefail
cd "$(dirname "$0")"
case "${1:-}" in
  "" | --route) ;;
  *)
    echo "usage: ./build.sh [--route]" >&2
    exit 2
    ;;
esac
if ! command -v nix-instantiate >/dev/null; then
  echo "build.sh needs Nix (https://nixos.org/download). The tests (with pytest), the simulator, the MobiFlight" \
    "profiles and the simulator's zip run on python3 alone: docs/architecture/generators.md#scripts" >&2
  exit 1
fi
export PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 # no __pycache__ races between the sections
# every Nix package comes from the locked nixpkgs: nix/shells.nix imports it, and nix-shell takes its bash
# from <nixpkgs>
NIX_PATH="nixpkgs=$(nix-instantiate --eval nix/nixpkgs.nix | tr -d '"')"
export NIX_PATH
SHELLS=$PWD/nix/shells.nix # the environments
# start clean: an output a generator no longer writes must not survive into production/
rm -rf pcb/avionics-panel-rev1-* mech/avionics-panel-rev1-* # (make.py clears pcb/gerbers itself)
gen() { (cd "$1" && nix-shell "$SHELLS" -A gen --run "$2"); }
# gen without OpenCascade's STEP writer statistics (its lines that start with ** and its "Step File Name" line)
# and blank lines; stderr through the same pipe, so it stays in order
occ() { gen "$@" 2>&1 | sed 's/\x1b\[[0-9;]*m//g' | { grep -v '^\s*$\|^\*\*\|^ Step File Name : ' || true; }; }

# job COMMAND...: runs the command in the background. Job control gives each job a process group of its own,
# which stop() below ends as a whole. A job may write to the terminal also where `stty tostop` would stop it.
PIDS=()
job() {
  set -m
  (
    set +m # and everything the job starts stays in its group
    trap '' TTOU
    "$@"
  ) </dev/null &
  PIDS+=("$!")
  set +m
}
# The jobs are not in the terminal's process group, so Ctrl-C reaches only this shell: it ends every job's
# group and waits for them. Nothing outside the build is signalled, so a calling script goes on.
stop() {
  trap '' INT TERM HUP QUIT
  local pid
  for pid in "${PIDS[@]}"; do kill -- "-$pid" 2>/dev/null || true; done
  wait
  echo "stopped" >&2
  exit 1
}
trap stop INT TERM HUP QUIT

# Routing goes first and shows its progress: it takes a few minutes, and the board section reads its
# routed.json.
# Nothing else reads the routing (the other sections import board.py, which does not).
BOARD="python3 make.py >/dev/null && python3 make_bom.py >/dev/null && python3 check.py && python3 render.py >/dev/null && python3 make_schematic.py"
if [ "${1:-}" = --route ]; then
  echo "== placement check and routing"
  job gen pcb "python3 precheck.py && python3 run_route.py 7"
  wait "${PIDS[0]}" # a job, so that a signal reaches stop() at once
  PIDS=()
else
  BOARD="python3 precheck.py && $BOARD"
fi

# section NAME COMMAND...: the command as a job, its output in a log of its own
LOGS=$(mktemp -d)
trap 'rm -rf "$LOGS"' EXIT
NAMES=()
section() {
  local i=${#NAMES[@]}
  NAMES+=("$1")
  shift
  job "$@" >"$LOGS/$i.log" 2>&1
}
# Which generator reads which output: check_fit.py reads the knobs and the light pipes (make_knobs.py), the caps
# and the single caps (make_caps.py) and the body's STEP (make_mech.py), builds the plate and the plate's
# legends itself (it imports their generators; make_plate_step.py and make_plate_art.py read their STEP and DXF
# back against what they built) and writes the fits table of docs/architecture/mechanics.md; check.py reads the
# Gerbers (make.py) and the BOM and CPL (make_bom.py). Each runs in the section of the files it reads; no other
# generator reads another one's files.
# BUTTONS.md, which the tests read, and KEYS.md, then the tests, with their coverage of what .coveragerc names, as a
# table and as coverage.xml (CI sends it to Codecov)
section "firmware" nix-shell "$SHELLS" -A firmware \
  --run "(cd firmware && python3 make_buttons.py >BUTTONS.md && python3 make_keys.py >KEYS.md) && pytest -v --cov --cov-report=term-missing --cov-report=xml"
section "board" gen pcb "$BOARD"
section "plate artwork" gen mech "python3 make_plate_art.py && rsvg-convert -w 2400 avionics-panel-rev1-plate-preview.svg -o avionics-panel-rev1-plate-preview.png"
section "knobs, light pipes, caps, body, fits" occ mech \
  "python3 make_knobs.py && python3 make_caps.py --single && python3 make_mech.py && python3 check_fit.py"
section "plate, viewer data" occ mech "python3 make_plate_step.py && python3 make_viewer_data.py"

# A failed section does not stop the others: they take seconds, and a run then reports every failed check. In
# a GitHub workflow each one is also an error annotation of the run.
FAILED=()
for i in "${!NAMES[@]}"; do
  if wait "${PIDS[$i]}"; then status=0; else status=$?; fi
  echo "== ${NAMES[$i]}"
  cat "$LOGS/$i.log"
  if [ "$status" != 0 ]; then
    echo "== ${NAMES[$i]}: FAILED (exit $status)"
    [ -z "${GITHUB_ACTIONS:-}" ] || echo "::error::${NAMES[$i]} failed (exit $status)"
    FAILED+=("${NAMES[$i]}")
  fi
done
if [ ${#FAILED[@]} -gt 0 ]; then
  printf 'failed: %s\n' "${FAILED[@]}" >&2
  exit 1
fi

echo "== copy"
rm -f production/avionics-panel-rev1-* # a removed output then shows up as a deleted file
cp pcb/avionics-panel-rev1-{BOM,CPL,BOM-full,CPL-full,THT-LCSC}.csv pcb/avionics-panel-rev1-gerbers.zip production/
cp pcb/avionics-panel-rev1-schematic.pdf docs/architecture/
cp mech/avionics-panel-rev1-{body,plate,lightpipes}.step mech/avionics-panel-rev1-knob-*.step \
  mech/avionics-panel-rev1-caps-{,single-}{A,B,C,D}.zip mech/avionics-panel-rev1-plate.{dxf,pdf} production/
cp pcb/render-front.png renders/5-pcb-top.png
cp pcb/render-back.png renders/6-pcb-bottom.png
cp mech/avionics-panel-rev1-plate-preview.png renders/7-plate-artwork.png
cp mech/fit-check.png renders/8-fit-check.png
# the files to order agree with each other as copied (tests/test_production.py checks the committed ones, which the
# firmware section's pytest ran on before this copy)
echo "== production files against each other"
gen . "python3 tests/production_check.py production"
echo "done: production/ and renders/ are up to date (renders 1-4 and 9: viewer/shots.py)"
