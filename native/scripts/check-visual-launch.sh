#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
for mode in DEBUG RELEASE; do
  swiftc -swift-version 5 -D "$mode" ios/JustMarriage/Screens/VisualParityLaunch.swift \
    tests/VisualLaunchTest.swift -o "$out/launch"
  "$out/launch" -visual-screen match-detail
  VISUAL_SCREEN=match_detail "$out/launch"
done
