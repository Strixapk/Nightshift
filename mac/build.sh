#!/bin/sh
# Local tester uses the same Python framework as the system command-line tools.
set -eu
cd "$(dirname "$0")/.."
frameworks=/Library/Developer/CommandLineTools/Library/Frameworks
bundle=Nightshift.app/Contents
mkdir -p "$bundle/MacOS" "$bundle/Resources"
clang -O2 -fobjc-arc -mmacosx-version-min=14.0 -F"$frameworks" \
    -I"$frameworks/Python3.framework/Headers" -Wl,-rpath,"$frameworks" \
    -framework Python3 -framework AppKit -framework CoreText -framework QuartzCore \
    mac/main.m -o "$bundle/MacOS/Nightshift"
cp mac/Info.plist "$bundle/Info.plist"
cp Nightshift.icns "$bundle/Resources/Nightshift.icns"
# Synced folders can add Finder metadata to a freshly created bundle.
if xattr -p com.apple.FinderInfo Nightshift.app >/dev/null 2>&1; then
    xattr -d com.apple.FinderInfo Nightshift.app
fi
codesign --force --sign - Nightshift.app
