"""Tests for Lmod spider parsing helpers in modules blueprint."""

from __future__ import annotations

import json
from pathlib import Path

from blueprints.modules import (
    _categorize_module,
    _module_record,
    _natural_sort_key,
    _parse_spider_cache,
)


def test_natural_sort_key_orders_numeric_versions() -> None:
    versions = sorted(
        ["item/10.0", "item/2.0", "item/1.0"],
        key=_natural_sort_key,
    )
    assert versions == ["item/1.0", "item/2.0", "item/10.0"]


def test_categorize_module_uses_exact_and_prefix_matches() -> None:
    categories = {
        "Armadillo": "Math/Libraries",
        "rc/": "Research Computing modules",
        "rc": "Research Computing modules",
    }

    assert _categorize_module("Armadillo", categories) == "Math/Libraries"
    assert (
        _categorize_module("rc/3DSlicer", categories)
        == "Research Computing modules"
    )
    assert _categorize_module("unknown-module", categories) == "Misc"


SAMPLE_SPIDER_LUA = """\
spiderT = {
  ["/apps/modules/all"] = {
    ["gcc"] = {
      fileT = {
        ["gcc/11.4.0"] = {
          Version = "11.4.0",
          whatis = {"GNU Compiler Collection includes C, C++, Fortran"},
        },
        ["gcc/12.2.0"] = {
          Version = "12.2.0",
          whatis = {"GNU Compiler Collection includes C, C++, Fortran"},
        },
      },
    },
    ["CUDA"] = {
      fileT = {
        ["CUDA/11.8.0"] = {
          Version = "11.8.0",
          whatis = {"CUDA toolkit"},
        },
      },
    },
  },
}
"""


def test_parse_spider_cache_extracts_modules(tmp_path: Path) -> None:
    lua_file = tmp_path / "spiderT.lua"
    lua_file.write_text(SAMPLE_SPIDER_LUA)

    modules = _parse_spider_cache(lua_file)

    assert modules is not None
    assert "gcc" in modules
    assert "CUDA" in modules
    assert modules["gcc"]["versions"] == ["gcc/11.4.0", "gcc/12.2.0"]
    assert modules["CUDA"]["versions"] == ["CUDA/11.8.0"]
    assert "GNU Compiler" in str(modules["gcc"]["description"])


def test_parse_spider_cache_returns_none_for_missing_file(
    tmp_path: Path,
) -> None:
    result = _parse_spider_cache(tmp_path / "nonexistent.lua")
    assert result is None


def test_module_record_uses_draft_only_without_real_description() -> None:
    drafts = {"BWA": "Drafted text"}
    entry = {"versions": ["BWA/0.7.17"], "description": ""}

    drafted = _module_record("BWA", entry, None, {}, drafts)
    assert drafted["description"] == "Drafted text"
    assert drafted["description_is_draft"] is True

    official = _module_record("BWA", {**entry, "description": "Official"}, None, {}, drafts)
    assert official["description"] == "Official"
    assert official["description_is_draft"] is False


def test_draft_descriptions_match_known_modules() -> None:
    drafts = json.loads(Path("config/module_descriptions_draft.json").read_text("utf-8"))
    config = json.loads(Path("config/module_categories.json").read_text("utf-8"))
    known = (set(config) - {"descriptions"}) | set(config["descriptions"])

    assert set(drafts) <= known
    assert all(text.strip() for text in drafts.values())
