#!/bin/sh
# Exercise the Mac renderer without a window, a signed-in grader or any saves.
set -eu
cd "$(dirname "$0")/.."
work=$(mktemp -d "${TMPDIR:-/tmp}/nightshift-bench.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
mkdir "$work/quizzes" "$work/frqs"
cp mac_bursts.py student_workspace.py nightshift.py mac_pixel.py screen.py motion.py space.py frq.py quiz.py grader.py "$work/"
cp quizzes/01-government.txt quizzes/02-calculus.txt quizzes/03-gov-unit-5-full.txt "$work/quizzes/"
cp frqs/01-government.txt frqs/02-calculus.txt "$work/frqs/"
frameworks=/Library/Developer/CommandLineTools/Library/Frameworks
clang -O2 -fobjc-arc -mmacosx-version-min=14.0 -F"$frameworks" \
    -I"$frameworks/Python3.framework/Headers" -Wl,-rpath,"$frameworks" \
    -framework Python3 -framework AppKit -framework CoreText -framework QuartzCore \
    mac/benchmark.m -o "$work/benchmark"
"$work/benchmark" "$work"
