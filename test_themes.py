"""Offline tests for T-019 themes + i18n completeness (no Qt needed)."""
import re

from i18n import STRINGS, tr
from themes import (
    DEFAULT_THEME, THEMES, THEME_ORDER, build_dialog_stylesheet,
    build_stylesheet, get_theme, theme_label,
)

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
CJK = re.compile(r"[一-鿿]")


def test_four_war_room_themes():
    assert THEME_ORDER == ["paper", "midnight", "sage", "lavender"]
    assert set(THEMES) == set(THEME_ORDER)
    assert DEFAULT_THEME == "lavender"  # approved preview default
    for theme in THEMES.values():
        for field in ("bg", "surface", "surface_alt", "text", "muted",
                      "accent", "on_accent", "border", "warn_bg",
                      "warn_text", "warn_border", "danger", "success"):
            assert HEX.match(getattr(theme, field)), (theme.id, field)
        assert theme.name_zh and theme.name_en


def test_get_theme_fallback():
    assert get_theme("midnight").id == "midnight"
    assert get_theme("LAVENDER").id == "lavender"
    assert get_theme("nope").id == "lavender"
    assert get_theme("").id == "lavender"
    assert get_theme(None).id == "lavender"


def test_stylesheets_carry_theme_colors():
    for theme in THEMES.values():
        for sheet in (build_stylesheet(theme),
                      build_dialog_stylesheet(theme)):
            assert theme.bg in sheet
            assert theme.accent in sheet
            assert theme.text in sheet
            assert "{" in sheet and "}" in sheet
            assert sheet.count("{") == sheet.count("}")


def test_theme_labels():
    assert theme_label(get_theme("lavender"), "zh-TW") == "lavender · 晨霧暮紫"
    assert theme_label(get_theme("paper"), "en") == "paper · Warm Paper"


def test_i18n_parity_and_no_chinese_in_english():
    zh, en = STRINGS["zh-TW"], STRINGS["en"]
    assert set(zh) == set(en), set(zh) ^ set(en)
    # English UI must have no Chinese residue (language names live in
    # LANGUAGE_OPTIONS / UI_LANGUAGES, not in these strings).
    offenders = {k: v for k, v in en.items() if CJK.search(v)}
    assert offenders == {}, offenders
    # New T-019 strings exist in both languages.
    for key in ("token_btn", "pkg_name_1", "pkg_name_5", "tag_no_send",
                "tag_transcript_sent", "capturing_label", "badge_translation",
                "usage_label", "results_title", "minutes_ai_badge",
                "minutes_local_badge", "export_minutes_btn", "back_setup_btn",
                "label_target_lang", "source_auto_label", "label_theme",
                "token_no_money", "token_estimated_note", "platform_status"):
        assert zh[key] and en[key], key
    assert "不顯示預估金額" in zh["token_no_money"]
    assert "擷取中（不存音檔）" == zh["capturing_label"]
    assert tr("en", "token_calls", n="42") == "42 calls"


def test_no_money_language_in_dashboard_strings():
    # The only money mention allowed is the removal notice itself.
    for lang in ("zh-TW", "en"):
        for key, value in STRINGS[lang].items():
            if key.startswith("token_") and key != "token_no_money":
                for banned in ("$", "USD", "TWD", "NT$", "price", "budget",
                               "金額", "價格", "預算", "幣"):
                    assert banned not in value, (lang, key, value)


if __name__ == "__main__":
    test_four_war_room_themes()
    test_get_theme_fallback()
    test_stylesheets_carry_theme_colors()
    test_theme_labels()
    test_i18n_parity_and_no_chinese_in_english()
    test_no_money_language_in_dashboard_strings()
    print("all tests passed")
