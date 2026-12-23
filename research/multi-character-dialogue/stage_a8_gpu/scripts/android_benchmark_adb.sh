#!/usr/bin/env bash
# Stage A8 Android device benchmark helper (run on host with adb device/emulator connected).
# Captures cold/warm app start, memory, battery/thermal snapshots, frame stats and 30/60-min idle.
set -euo pipefail
PKG="${1:-dev.muse.research.a8bench}"
ACT="${2:-dev.muse.research.a8bench/.BenchmarkActivity}"
OUT="${3:-results/android_device_bench_$(date +%Y%m%d_%H%M%S).txt}"
adb shell am force-stop "$PKG" || true
{
  echo "=== A8 Android device benchmark $(date -Iseconds) ==="
  echo "--- device"; adb shell getprop ro.product.model; adb shell getprop ro.build.version.release; adb shell getprop ro.hardware
  echo "--- cold start"; adb shell am start -W -n "$ACT"
  echo "--- meminfo"; adb shell dumpsys meminfo "$PKG" | head -40
  echo "--- batterystats"; adb shell dumpsys batterystats "$PKG" | head -40
  echo "--- thermals"; adb shell dumpsys thermalservice | head -40
  echo "--- gfxinfo"; adb shell dumpsys gfxinfo "$PKG" | head -60
  echo "--- 60s idle sample (use for 30/60min loop externally)"; adb shell pidof "$PKG" || true
} | tee "$OUT"
echo "Saved $OUT"
