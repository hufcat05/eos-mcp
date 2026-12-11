"""Unit tests for eos_patch command builders (fixture-type patching over OSC)."""

from __future__ import annotations

import pytest

from eos_mcp.eos_patch import (
    patch_address_command,
    patch_label_command,
    patch_type_command,
    unpatch_command,
)


def test_patch_type_underscores_multiword_names() -> None:
    # multi-word library names must be underscore-joined (spaces fail on Eos)
    assert (
        patch_type_command([10], "Martin", "Mac Aura Standard")
        == "Chan 10 Type Martin Mac_Aura_Standard #"
    )
    assert (
        patch_type_command([1, 2, 3], "ETC Fixtures", "Source Four LED")
        == "Chan 1 Thru 3 Type ETC_Fixtures Source_Four_LED #"
    )


def test_patch_type_single_word() -> None:
    assert patch_type_command([5], "Generic", "Dimmer") == "Chan 5 Type Generic Dimmer #"


def test_patch_type_requires_names() -> None:
    with pytest.raises(ValueError):
        patch_type_command([5], "", "Dimmer")
    with pytest.raises(ValueError):
        patch_type_command([5], "Martin", "  ")


def test_patch_address_command() -> None:
    assert patch_address_command([10, 11, 12], 201) == "Chan 10 Thru 12 At 201 #"


def test_patch_label_command() -> None:
    assert patch_label_command([5], "Mover SL") == "Chan 5 Label Mover SL #"


def test_unpatch_command_double_confirm() -> None:
    assert unpatch_command([60, 61]) == "Chan 60 + 61 Unpatch # #"
