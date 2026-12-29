#!/usr/bin/env python3
"""Idempotent Switch Deko3D swapchain image count hook for extern/borealis.

Switch builds create the Swapchain with 2 images by default (lower display queue
latency); an empty `sdmc:/switch/levelup-nx/rx-swap3.flag` restores 3 images for
same-package A/B.

Usage: patch_borealis_swap2.py <switch_video.cpp>
"""
from __future__ import annotations

import sys
from pathlib import Path

SENTINEL = "LEVELUP_SWITCH_SWAP2_HOOK"

INCLUDE_OLD = """#include <nanovg_dk.h>
"""
INCLUDE_NEW = """#include <nanovg_dk.h>
#include <cstdio> // """ + SENTINEL + """
"""

OLD = """    // Create the swapchain using the framebuffers
    this->swapchain = dk::SwapchainMaker { this->device, nwindowGetDefault(), fbArray }.create();
"""

OLD_RX_BLOCK = """    // Create the swapchain using the framebuffers
    unsigned swapImageCount = FRAMEBUFFERS_COUNT;
#ifdef LEVELUP_RX_PROFILE
    // """ + SENTINEL + """: RX defaults to 2 swapchain images for lower display queue
    // latency; rx-swap3.flag restores the upstream 3-image path for A/B.
    if (FILE* f = std::fopen("sdmc:/switch/levelup-nx/rx-swap3.flag", "rb")) {
        std::fclose(f);
        swapImageCount = 3;
    } else {
        swapImageCount = 2;
    }
    brls::Logger::info("[Swap] images={}", swapImageCount);
#endif
    this->swapchain = dk::SwapchainMaker { this->device, nwindowGetDefault(), fbArray.data(), swapImageCount }.create();
"""

NEW = """    // Create the swapchain using the framebuffers
    unsigned swapImageCount = FRAMEBUFFERS_COUNT;
#ifdef LEVELUP_SWITCH_SWAP2
    // """ + SENTINEL + """: default to 2 swapchain images for lower display queue
    // latency; rx-swap3.flag restores the upstream 3-image path for A/B.
    if (FILE* f = std::fopen("sdmc:/switch/levelup-nx/rx-swap3.flag", "rb")) {
        std::fclose(f);
        swapImageCount = 3;
    } else {
        swapImageCount = 2;
    }
    brls::Logger::info("[Swap] images={}", swapImageCount);
#endif
    this->swapchain = dk::SwapchainMaker { this->device, nwindowGetDefault(), fbArray.data(), swapImageCount }.create();
"""


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    path = Path(sys.argv[1])
    text = path.read_text(encoding="utf-8")
    changed = False
    if OLD_RX_BLOCK in text:
        text = text.replace(OLD_RX_BLOCK, NEW, 1)
        changed = True
    elif NEW in text:
        pass
    elif OLD in text:
        text = text.replace(OLD, NEW, 1)
        changed = True
    else:
        print("swapchain creation block not found")
        return 1
    if "#include <cstdio> // " + SENTINEL not in text:
        if INCLUDE_OLD in text:
            text = text.replace(INCLUDE_OLD, INCLUDE_NEW, 1)
            changed = True
        else:
            timeline = text.find("namespace brls")
            if timeline < 0:
                print("include insertion point not found")
                return 1
            text = text[:timeline] + INCLUDE_NEW + "\n" + text[timeline:]
            changed = True
    if changed:
        path.write_text(text, encoding="utf-8")
        print("patched")
    else:
        print("already patched")
    return 0


if __name__ == "__main__":
    sys.exit(main())
