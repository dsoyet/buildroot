#!/usr/bin/env bash
set -euo pipefail
cd /run/current-system/firmware
tar -chf - i915/xe2lpd_dmc.bin.zst xe/lnl_{guc_70,huc,gsc_1}.bin.zst \
    iwlwifi-bz-b0-fm-c0{-101.ucode,.pnvm}.zst regulatory.db{,.p7s}.zst \
    intel/sof-ipc4/lnl/sof-lnl.ri.zst intel/sof-ipc4-lib/lnl/B36EE4DA-006F-47F9-A06D-FECBE2D8B6CE.bin.zst \
    intel/sof-ipc4-tplg/sof-lnl-cs42l43-l0-cs35l56-l23-2ch.tplg.zst \
    cirrus/cs35l56-b0-dsp1-misc-10431e13{.wmfw,-amp{1..4}.bin}.zst
