#!/usr/bin/env bash
set -Eeuo pipefail

VENDOR_DIR="${1:?Usage: preflight-vendor-a35x.sh VENDOR_DIR [REPORT_FILE]}"
REPORT="${2:-}"
BUILD_PROP="$VENDOR_DIR/proprietary/vendor/build.prop"

if [[ -n "$REPORT" ]]; then
  exec > >(tee "$REPORT") 2>&1
fi

echo "A35X VENDOR PREFLIGHT"
echo "Vendor tree: $VENDOR_DIR"

[[ -s "$VENDOR_DIR/a35x-vendor.mk" ]] || { echo "BLOCKED: a35x-vendor.mk is missing."; exit 30; }
[[ -s "$VENDOR_DIR/BoardConfigVendor.mk" ]] || { echo "BLOCKED: BoardConfigVendor.mk is missing."; exit 31; }
[[ -s "$BUILD_PROP" ]] || { echo "BLOCKED: proprietary/vendor/build.prop is missing."; exit 32; }

prop() {
  local key="$1"
  awk -F= -v key="$key" '$1 == key {sub(/^[^=]*=/, ""); print; exit}' "$BUILD_PROP"
}

MODEL="$(prop ro.product.vendor.model)"
DEVICE="$(prop ro.product.vendor.device)"
ANDROID_RELEASE="$(prop ro.vendor.build.version.release)"
ANDROID_SDK="$(prop ro.vendor.build.version.sdk)"
VNDK="$(prop ro.vndk.version)"
FINGERPRINT="$(prop ro.vendor.build.fingerprint)"
SECURITY_PATCH="$(prop ro.vendor.build.security_patch)"

[[ "$MODEL" == "SM-A356E" ]] || {
  echo "BLOCKED: vendor model mismatch: expected SM-A356E, found ${MODEL:-<missing>}."
  exit 33
}
[[ "$DEVICE" == "a35x" ]] || {
  echo "BLOCKED: vendor device mismatch: expected a35x, found ${DEVICE:-<missing>}."
  exit 34
}

required_files=(
  "proprietary/vendor/apex/com.samsung.android.biometrics.fingerprint.signed.apex"
  "proprietary/vendor/lib64/vendor.samsung.hardware.biometrics.fingerprint-V1-ndk.so"
  "proprietary/vendor/lib64/vendor.samsung.hardware.keymint-V2-ndk.so"
  "proprietary/vendor/lib64/vendor.samsung.hardware.camera.provider-V1-ndk.so"
  "proprietary/vendor/lib64/libsamsungcamerahal.so"
)
for relative in "${required_files[@]}"; do
  [[ -s "$VENDOR_DIR/$relative" ]] || {
    echo "BLOCKED: required vendor component is missing: $relative"
    exit 35
  }
done

TEE_COUNT="$(find "$VENDOR_DIR/proprietary/vendor/tee" -type f 2>/dev/null | wc -l | tr -d ' ')"
[[ "$TEE_COUNT" -gt 0 ]] || { echo "BLOCKED: proprietary TEE payload is missing."; exit 36; }
[[ -L "$VENDOR_DIR/proprietary/vendor/lib/modules" ]] || {
  echo "BLOCKED: vendor/lib/modules must point to the vendor_dlkm module directory."
  exit 37
}

echo "PASS: vendor tree identifies the correct SM-A356E / a35x device."
echo "Vendor Android release: ${ANDROID_RELEASE:-unknown}"
echo "Vendor SDK: ${ANDROID_SDK:-unknown}"
echo "Vendor VNDK: ${VNDK:-unknown}"
echo "Vendor fingerprint: ${FINGERPRINT:-unknown}"
echo "Vendor security patch: ${SECURITY_PATCH:-unknown}"
echo "TEE payload files: $TEE_COUNT"

if [[ "$ANDROID_RELEASE" != "15" || "$ANDROID_SDK" != "35" ]]; then
  echo "WARNING: vendor blobs are not from an Android 15 / API 35 baseline."
  echo "The build may compile, but system/vendor compatibility and device boot are NOT established."
fi
if [[ "$FINGERPRINT" != *"A356EXXU4BYDC"* ]]; then
  echo "WARNING: vendor fingerprint does not match the target firmware A356EXXU4BYDC."
fi
if [[ "$SECURITY_PATCH" != "2025-04-01" ]]; then
  echo "WARNING: vendor security patch differs from the selected BoardConfig baseline 2025-04-01."
fi

echo "Vendor preflight passed with the compatibility warning status above."
