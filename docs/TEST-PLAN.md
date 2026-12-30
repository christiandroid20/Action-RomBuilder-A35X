# A35X first ROM build test

## First compile profile (bring-up; not yet boot-validated)

- Device: Samsung Galaxy A35 5G, SM-A356E (a35x).
- Firmware baseline: A356EXXU4BYDC.
- Device-tree vendor security patch: 2025-04-01 in the temporary build workspace.
- Android: 15 / LineageOS 22.2 (`lineage-22.2`).
- Build: vanilla (no GApps), EXT4.
- Kernel: FPK v1 Stock, source-built from the Samsung Android 15 kernel source; KernelSU disabled.
- Recovery: not built by this first profile.
- Biometrics: preserve the Samsung vendor HAL, TEE and KeyMint chain.
- Current vendor repository reports Android 13 / SDK 33 and fingerprint `A356EXXS7CZA4`, not the target firmware `A356EXXU4BYDC`. The preflight reports this mismatch but allows a compile-only bring-up; system/vendor compatibility and boot are unverified.

## One-time GitHub setup

Create a fine-grained token for the kernel repository and add it to the ROM Builder repository as the Actions secret:

`KERNEL_REPO_TOKEN`

The token needs:
- Actions: read and write (dispatch the kernel workflow and inspect its run/artifacts).
- Contents: read (read the public kernel repository source metadata).

Do not place the token in workflow inputs, source files, or logs.

The same local Linux machine must be registered as a self-hosted runner in BOTH repositories (`Action-RomBuilder-A35X` and the kernel repository), with the custom label `a35x-build`. Both runner agents must be online. The machine needs Git, Python 3, `modinfo` (kmod), ccache, repo prerequisites, sudo for the kernel host-dependency step, at least 8 CPU threads, at least 24 GB available RAM and at least 250 GB free disk space.

## Automated build sequence

1. The ROM Builder dispatches the pinned FPK kernel workflow at `integration/rom-builder-artifacts`; the kernel compile job runs on the same local machine through its kernel-repository self-hosted runner.
2. It waits for the Android 15 / FPK v1 Stock build and downloads the matching artifact.
3. It validates SHA-256 checksums, kernel identity, ARM64 Image, DTB, module inventory and individual DTBO outputs.
4. It injects `Image` and the matching DTB into the device-tree build workspace.
5. It registers the compiled `.ko` modules for `vendor_dlkm` and validates every module's vermagic against `kernel.release`.
6. It retains the device-tree `dtbo.img` from the A35X firmware baseline. Individual compiled DTBO overlays are archived for review; they are not concatenated into a fabricated image.
7. It syncs LineageOS 22.2 plus the A35X device and vendor trees, then builds the vanilla EXT4 ROM.
8. It publishes ROM images, checksums, build manifest and diagnostics as Actions artifacts.

## Compatibility gates

- The kernel artifact is a build payload, not a flashable installer. It does not contain a ready-made `boot.img`, recovery ZIP or Odin package.
- The ROM build succeeding does not prove that the device boots. Hardware validation is still required.
- Android 16/17, other ROM families, GApps integration, EROFS and recovery compilation remain disabled until their own manifests, device/vendor compatibility and packaging paths are verified.
- Do not flash a build until the output, kernel/vendor module compatibility, DTB/DTBO, AVB and recovery/rollback path have been manually reviewed.

## Hardware validation after a successful build

1. First boot and reboot stability.
2. Recovery boot, data mount and decryption.
3. Fingerprint enrollment, unlock, app authentication, removal and re-enrollment.
4. Camera sensors, preview, capture, focus, flash and video.
5. Audio, microphones, speakers, Wi-Fi, Bluetooth, NFC, GPS, sensors, USB, charging and suspend/resume.
6. Verify thermal behavior and all Samsung security services remain functional.

A successful GitHub build is only a compilation result, not a claim of a fully working ROM.
