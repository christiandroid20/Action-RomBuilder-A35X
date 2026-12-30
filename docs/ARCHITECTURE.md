# Galaxy AOSP Experience — A35X ROM Builder

## Adopted build profile

- Device: Samsung Galaxy A35 5G, SM-A356E (a35x).
- Target firmware baseline: A356EXXU4BYDC. The current vendor tree reports Android 13 / SDK 33 and a different firmware fingerprint; compatibility must be validated before claiming a bootable Android 15 ROM.
- Biometric strategy: BOTH, implemented as two separately testable paths:
  1. Stock vendor biometric HAL + original TEE/KeyMint chain preserved.
  2. Experimental AOSP compatibility path, isolated from the stock path.
- Google services: GApps selectable, never mandatory. AOSP/vanilla remains a supported output.
- Galaxy Experience: selective modules, all disabled by default until individually validated.
- Kernel: source-built FPK v1 Stock for the first Android 15 profile; stock-kernel mode remains a separate future profile.
- Filesystem: EXT4 baseline; EROFS only after device-tree, partition and OTA/package validation.

## Layered architecture

    ROM Builder / Build Orchestrator
      ├── Android source manifest (Android 15 / LineageOS 22.2 enabled; 16/17 gated)
      ├── Firmware catalog + binary compatibility validator
      ├── Device tree + vendor blobs
      ├── Kernel provider
      │     └── source: pinned FPK kernel workflow, verified Image/DTB, module inventory and vendor_dlkm integration
      ├── Filesystem provider (EXT4 / EROFS)
      ├── GApps provider (none / supported package)
      ├── Hardware compatibility
      │     ├── biometrics stock path
      │     ├── experimental AOSP path
      │     ├── TEE / KeyMint / Gatekeeper
      │     └── camera / audio / sensors / connectivity
      ├── Galaxy Experience module installer
      │     ├── Game Launcher
      │     ├── Game Booster
      │     ├── Galaxy Avatar / AR Zone
      │     ├── Samsung Camera
      │     ├── Samsung Keyboard
      │     └── Galaxy Services (allowlisted dependencies only)
      └── Validation + artifact manifest

## Local build runner topology

- GitHub coordinates the workflows and stores artifacts; every workflow job, including validation, dispatch, kernel compilation and Android compilation, runs on the local Linux machine.
- The kernel compilation job and Android ROM compilation job run on the same physical Linux machine.
- Register that machine separately as a self-hosted runner in both repositories, using the custom label `a35x-build`.
- The ROM workflow waits for the kernel workflow to finish, verifies the artifact, then starts the Android build. The two heavy compilations do not overlap; no GitHub-hosted build runner is used.
- Keep the runner work directories and ccache on the SSD; the workflow checks CPU, available RAM and free disk before syncing Android.

## Non-negotiable compatibility rules

1. Never replace or strip TEE, KeyMint, Gatekeeper, biometric vendor services, camera HALs, firmware or vendor libraries as generic debloat.
2. The stock biometric path is the reference implementation. The AOSP path is an experimental alternative, not a runtime overlay that races the stock HAL.
3. Do not claim under-display fingerprint support until enrollment, unlock, app authentication, reboot persistence and repeated enrollment/removal pass on the actual SM-A356E.
4. Each Galaxy module is optional and fail-open: missing packages, framework APIs or libraries must skip that module, not abort Android boot.
5. Samsung proprietary APKs and libraries must be extracted from firmware supplied by the user or obtained under an applicable license. Do not redistribute proprietary payloads in this repository or build artifacts.
6. Never use a package name alone as proof that a Samsung service is safe to remove. Debloat uses an explicit allowlist and dependency checks.
7. Do not disable thermal protections. Undervolt/overclock is unavailable unless the selected kernel exposes validated controls and the hardware is tested.
8. Keep the required baseline security patch 2025-04-01 for the stated test baseline; changing it requires an explicit firmware/test-baseline update.

## Build configuration contract

The canonical defaults live in config/rom-builder.defaults.json; Galaxy module metadata lives in config/galaxy-experience.modules.json.

Workflow inputs should be translated into a generated build config, validated before repo sync and before packaging. Do not interpolate free-form user input directly into shell commands. Validate enumerated values and pin external repositories to explicit revisions.

### Android source versions

Current enabled workflow mapping:
- Android 15 -> LineageOS lineage-22.2 (first compile profile).

Android 16 and 17 remain gated until their exact source manifest branches, device/vendor trees and matching kernel sources are verified. GitHub Actions workflow_dispatch choice lists are static; a discovery script can validate/update the catalog, but cannot populate a dropdown dynamically during the same run.

### GApps

- none: produce a clean vanilla build.
- gapps: disabled in the first profile until a supported integration method is implemented and validated for the selected ROM branch.
- Verify release metadata, checksum/signature where published, archive layout and install scripts.
- Do not inject an arbitrary flashable ZIP by copying its system/ folder into target-files.

### Kernel

- source: dispatch the pinned FPK kernel workflow, validate its immutable commit and SHA-256 manifest, then verify ARM64 Image, DTB, modules.order, modules.load and every module's vermagic before integrating modules into vendor_dlkm.
- stock: keep as a separate future profile; never mix stock and source-built kernel components.
- The kernel artifact is not a boot.img or flashable installer. The existing device-tree dtbo.img is retained; its firmware provenance must be confirmed before flashing. Do not fabricate a DTBO image by concatenating individual overlays.

### Biometrics

- both means build/test both implementation variants independently. It does not mean loading two biometric HAL providers simultaneously.
- Preserve vendor HAL, firmware, TEE and KeyMint for the stock path.
- The AOSP compatibility path may use a shim only after its interface and trust chain are proven. No bypassing secure authentication or faking successful authentication.
- Publish a compatibility report for each build variant.

### Galaxy Experience

Each module has its own dependency list, compatibility status, install manifest and test result. The installer must:
- verify required package/API/library dependencies;
- install only selected modules;
- preserve required Samsung framework components;
- skip unsupported modules with a clear report;
- avoid mandatory boot-time services unless proven necessary;
- extract proprietary content locally from the user's firmware.

### Filesystem

EXT4 is the only enabled first-run baseline. EROFS must remain unavailable until the device tree, dynamic partition sizing, AVB, target-files packaging, OTA metadata and recovery flashing path are validated. Never toggle only a workflow variable and assume the image is compatible.

## Validation gates

### Preflight
- Android source branch exists.
- Device and vendor trees are pinned and available.
- Firmware binary is catalogued and compatible with the Android/vendor baseline.
- Kernel mode has all required inputs.
- GApps package supports the Android version and install path.
- Filesystem is supported by BoardConfig, partition layout and packaging.
- Selected Galaxy modules have dependencies satisfied.

### Hardware
- Boot, reboot, recovery and encryption.
- Fingerprint enrollment, unlock, app authentication, removal and re-enrollment.
- Camera: all sensors, preview, capture, focus, flash and video.
- Audio, microphones, speakers, Wi-Fi, Bluetooth, NFC, GPS, USB and sensors.

### Release
- Generate SHA-256 checksums.
- Include build config, source revisions, firmware identifier, kernel mode, filesystem, GApps selection and module compatibility report.
- Keep debug logs and failed validation results as artifacts.
