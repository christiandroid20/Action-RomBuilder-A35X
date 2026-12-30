# Action ROM Builder — Galaxy A35 5G (SM-A356E)

This repository orchestrates the first source-built A35X ROM profile. The Builder consumes the device tree and vendor tree repositories; it does not contain a prebuilt ROM. Both trees are pinned to exact commit SHAs, and each build saves the resolved Android `repo manifest -r` for reproducibility.

## First compile profile (bring-up)

| Setting | Value |
|---|---|
| Device | Samsung Galaxy A35 5G / SM-A356E / a35x |
| Android | 15 |
| ROM | LineageOS 22.2 / `lineage-22.2` |
| Kernel | FPK v1 Stock, source-built, no KernelSU |
| Filesystem | EXT4 |
| GApps | Vanilla |
| Recovery | Not built in this first profile |

Android 16/17, other ROM families, GApps, EROFS and recovery builds remain gated until their exact source manifests and device/vendor integration are validated. The current vendor tree identifies Android 13 / SDK 33 (fingerprint `A356EXXS7CZA4`), not the target Android 15 firmware `A356EXXU4BYDC`; this first pipeline is a compile bring-up, not a boot-ready ROM.

## Repository roles

- **This repository:** orchestration, build profiles, preflight and integration scripts.
- **`christiandroid20/android_device_samsung_a35x_roms`:** A35X device tree.
- **`christiandroid20/vendor_samsung_a35x`:** proprietary vendor tree.
- **`christiandroid20/kernel-FPK-Galaxy-a356e-a35x-`:** independent kernel workflow and source-built kernel artifact.

## One-time setup

1. Add a fine-grained GitHub Actions secret named `KERNEL_REPO_TOKEN` to this repository.
2. Grant that token Actions read/write and Contents read access to the kernel repository.
3. Register the same local Linux machine as a GitHub self-hosted runner in BOTH this repository and the kernel repository, using the custom label `a35x-build`.
4. Ensure the runner has Git, Python 3, repo prerequisites, ccache, kmod/`modinfo`, at least 8 CPU threads, 24 GB available RAM and 250 GB free disk space.

Never store the token in workflow inputs or source files.

## Run

Open Actions and run any of these entrypoints:

- **A35X ROM Builder**
- **Build A35X ROM**
- **LineageOS A35X Builder**

All three call the same reusable workflow. It dispatches the pinned FPK kernel workflow, waits for its artifact, validates its checksums and module ABI, integrates the kernel/DTB/modules into the temporary device-tree workspace, then compiles LineageOS on the self-hosted runner.

## Output

The workflow publishes separate kernel and ROM artifacts, SHA-256 checksums, build manifest and diagnostics.

The kernel artifact is not a flashable package. The ROM build succeeding does not prove device boot or hardware compatibility. Review AVB, boot/vendor_boot, DTB/DTBO, module loading, recovery and rollback before any flashing.
