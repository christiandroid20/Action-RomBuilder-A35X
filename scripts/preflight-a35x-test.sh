#!/usr/bin/env bash
set -Eeuo pipefail

TREE_DIR="\${1:?Usage: preflight-a35x-test.sh DEVICE_TREE_DIR [REPORT_FILE]}"
REPORT="\${2:-a35x-preflight-report.txt}"
BOARD_CONFIG="$TREE_DIR/BoardConfig.mk"
PREBUILT_DIR="$TREE_DIR/prebuilts"

exec > >(tee "$REPORT") 2>&1

echo "A35X ROM BUILDER PREFLIGHT"
echo "Device tree: $TREE_DIR"
echo "Expected firmware baseline: A356EXXU4BYDC"
echo "Android baseline: 15 / LineageOS 22.2"
echo "Kernel: FPK v1 Stock (source-built, no KernelSU)"
echo

[[ -s "$BOARD_CONFIG" ]] || { echo "BLOCKED: BoardConfig.mk is missing."; exit 10; }
[[ -s "$TREE_DIR/lineage_a35x.mk" ]] || { echo "BLOCKED: lineage_a35x.mk is missing."; exit 10; }
[[ -s "$TREE_DIR/AndroidProducts.mk" ]] || { echo "BLOCKED: AndroidProducts.mk is missing."; exit 10; }
grep -qx 'PRODUCT_MODEL := SM-A356E' "$TREE_DIR/lineage_a35x.mk" || {
  echo "BLOCKED: product model is not SM-A356E."
  exit 10
}
grep -q 'lineage_a35x-userdebug' "$TREE_DIR/AndroidProducts.mk" || {
  echo "BLOCKED: lineage_a35x-userdebug lunch target is missing."
  exit 10
}
grep -q '^TARGET_BOARD_PLATFORM := erd8835 || { echo "BLOCKED: source-built kernel Image is missing."; exit 11; }
[[ -s "$PREBUILT_DIR/dtb.img" ]] || { echo "BLOCKED: source-built DTB is missing."; exit 12; }
[[ -s "$PREBUILT_DIR/dtbo.img" ]] || { echo "BLOCKED: the device-tree dtbo.img is missing."; exit 13; }
[[ -s "$PREBUILT_DIR/kernel.release" ]] || { echo "BLOCKED: kernel.release provenance is missing."; exit 14; }
[[ -s "$PREBUILT_DIR/modules.load" ]] || { echo "BLOCKED: modules.load is missing."; exit 15; }
[[ -s "$PREBUILT_DIR/fpk-kernel-modules.mk" ]] || { echo "BLOCKED: vendor_dlkm module makefile is missing."; exit 16; }
[[ -s "$PREBUILT_DIR/fpk-kernel-integration.txt" ]] || { echo "BLOCKED: kernel integration report is missing."; exit 17; }

grep -q '^TARGET_FORCE_PREBUILT_KERNEL := true$' "$BOARD_CONFIG" || {
  echo "BLOCKED: device tree does not select the prebuilt kernel path."
  exit 18
}
grep -Fq 'include $(DEVICE_PATH)/prebuilts/fpk-kernel-modules.mk' "$BOARD_CONFIG" || {
  echo "BLOCKED: BoardConfig.mk does not include the FPK vendor module list."
  exit 19
}

MODULE_COUNT="$(find "$PREBUILT_DIR/modules" -type f -name '*.ko' | wc -l | tr -d ' ')"
LOAD_COUNT="$(grep -cve '^[[:space:]]*$' "$PREBUILT_DIR/modules.load" || true)"
if [[ "$MODULE_COUNT" -eq 0 || "$MODULE_COUNT" -ne "$LOAD_COUNT" ]]; then
  echo "BLOCKED: module payload and modules.load do not match (modules=$MODULE_COUNT, load=$LOAD_COUNT)."
  exit 20
fi

KERNEL_RELEASE="$(tr -d '\r\n' < "$PREBUILT_DIR/kernel.release")"
grep -qx "kernel_release=$KERNEL_RELEASE" "$PREBUILT_DIR/fpk-kernel-integration.txt" || {
  echo "BLOCKED: kernel release does not match the integration report."
  exit 21
}
grep -qx 'android=15' "$PREBUILT_DIR/fpk-kernel-integration.txt" || {
  echo "BLOCKED: kernel artifact is not Android 15."
  exit 22
}
grep -qx 'fpk=1' "$PREBUILT_DIR/fpk-kernel-integration.txt" || {
  echo "BLOCKED: FPK is not enabled in the kernel artifact."
  exit 23
}
grep -qx 'ksu=0' "$PREBUILT_DIR/fpk-kernel-integration.txt" || {
  echo "BLOCKED: KernelSU must remain disabled in this first ROM profile."
  exit 24
}

PATCH_LINE="$(grep -E '^VENDOR_SECURITY_PATCH := ' "$BOARD_CONFIG" || true)"
if [[ "$PATCH_LINE" != "VENDOR_SECURITY_PATCH := 2025-04-01" && "$PATCH_LINE" != "VENDOR_SECURITY_PATCH := 2024-09-01" ]]; then
  echo "BLOCKED: unexpected VENDOR_SECURITY_PATCH value: \${PATCH_LINE:-<missing>}"
  exit 25
fi

echo "PASS: source-built ARM64 kernel and DTB are present."
echo "PASS: existing device-tree DTBO image is preserved; its firmware provenance still needs review."
echo "PASS: $MODULE_COUNT kernel modules are registered for vendor_dlkm."
echo "PASS: kernel release $KERNEL_RELEASE, Android 15, FPK enabled, KernelSU disabled."
echo "PASS: vendor security patch value is known and may be normalized in the temporary build workspace."
echo "Preflight passed. The Android source build may continue."
 "$BOARD_CONFIG" || {
  echo "BLOCKED: device tree platform is not erd8835."
  exit 10
}
[[ -s "$PREBUILT_DIR/kernel" ]] || { echo "BLOCKED: source-built kernel Image is missing."; exit 11; }
[[ -s "$PREBUILT_DIR/dtb.img" ]] || { echo "BLOCKED: source-built DTB is missing."; exit 12; }
[[ -s "$PREBUILT_DIR/dtbo.img" ]] || { echo "BLOCKED: matching baseline dtbo.img is missing."; exit 13; }
[[ -s "$PREBUILT_DIR/kernel.release" ]] || { echo "BLOCKED: kernel.release provenance is missing."; exit 14; }
[[ -s "$PREBUILT_DIR/modules.load" ]] || { echo "BLOCKED: modules.load is missing."; exit 15; }
[[ -s "$PREBUILT_DIR/fpk-kernel-modules.mk" ]] || { echo "BLOCKED: vendor_dlkm module makefile is missing."; exit 16; }
[[ -s "$PREBUILT_DIR/fpk-kernel-integration.txt" ]] || { echo "BLOCKED: kernel integration report is missing."; exit 17; }

grep -q '^TARGET_FORCE_PREBUILT_KERNEL := true$' "$BOARD_CONFIG" || {
  echo "BLOCKED: device tree does not select the prebuilt kernel path."
  exit 18
}
grep -Fq 'include $(DEVICE_PATH)/prebuilts/fpk-kernel-modules.mk' "$BOARD_CONFIG" || {
  echo "BLOCKED: BoardConfig.mk does not include the FPK vendor module list."
  exit 19
}

MODULE_COUNT="$(find "$PREBUILT_DIR/modules" -type f -name '*.ko' | wc -l | tr -d ' ')"
LOAD_COUNT="$(grep -cve '^[[:space:]]*$' "$PREBUILT_DIR/modules.load" || true)"
if [[ "$MODULE_COUNT" -eq 0 || "$MODULE_COUNT" -ne "$LOAD_COUNT" ]]; then
  echo "BLOCKED: module payload and modules.load do not match (modules=$MODULE_COUNT, load=$LOAD_COUNT)."
  exit 20
fi

KERNEL_RELEASE="$(tr -d '\r\n' < "$PREBUILT_DIR/kernel.release")"
grep -qx "kernel_release=$KERNEL_RELEASE" "$PREBUILT_DIR/fpk-kernel-integration.txt" || {
  echo "BLOCKED: kernel release does not match the integration report."
  exit 21
}
grep -qx 'android=15' "$PREBUILT_DIR/fpk-kernel-integration.txt" || {
  echo "BLOCKED: kernel artifact is not Android 15."
  exit 22
}
grep -qx 'fpk=1' "$PREBUILT_DIR/fpk-kernel-integration.txt" || {
  echo "BLOCKED: FPK is not enabled in the kernel artifact."
  exit 23
}
grep -qx 'ksu=0' "$PREBUILT_DIR/fpk-kernel-integration.txt" || {
  echo "BLOCKED: KernelSU must remain disabled in this first ROM profile."
  exit 24
}

PATCH_LINE="$(grep -E '^VENDOR_SECURITY_PATCH := ' "$BOARD_CONFIG" || true)"
if [[ "$PATCH_LINE" != "VENDOR_SECURITY_PATCH := 2025-04-01" && "$PATCH_LINE" != "VENDOR_SECURITY_PATCH := 2024-09-01" ]]; then
  echo "BLOCKED: unexpected VENDOR_SECURITY_PATCH value: \${PATCH_LINE:-<missing>}"
  exit 25
fi

echo "PASS: source-built ARM64 kernel and DTB are present."
echo "PASS: matching device-tree DTBO image is preserved."
echo "PASS: $MODULE_COUNT kernel modules are registered for vendor_dlkm."
echo "PASS: kernel release $KERNEL_RELEASE, Android 15, FPK enabled, KernelSU disabled."
echo "PASS: vendor security patch value is known and may be normalized in the temporary build workspace."
echo "Preflight passed. The Android source build may continue."
