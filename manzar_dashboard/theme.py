"""Palettes and GTK CSS generation."""
from __future__ import annotations

from .util import clamp, rgba_css, shift_color

CARD_IDS = ["clock", "media", "screentime", "mail", "focus", "topapps", "topsites", "dayprogress"]

DARK = {
    "page": "#0A1421",
    "card": "#142335",
    "clock_top": "#132D3F",
    "clock_bottom": "#0F3E49",
    "ink": "#F2F6FA",
    "soft": "#C6D2DE",
    "muted": "#8FA3B8",
    "accent": "#71E6CA",
    "accent_strong": "#75E5A5",
    "accent_hover": "#8DF0DE",
    "accent_strong_hover": "#8FF0B8",
    "on_accent": "#0B1B26",
    "blue": "#91C6FF",
    "blue_hover": "#A9D3FF",
    "on_blue": "#0B1B26",
    "amber": "#FFD08C",
    "purple": "#C5B4FF",
    "track": "#22384B",
    "btn": "#22384B",
    "btn_hover": "#2C4560",
    "border": "rgba(255, 255, 255, 0.05)",
    "sep": "rgba(255, 255, 255, 0.09)",
    "weather": "#F5C56B",
    "menu": "#101C2C",
    "input": "#0F1D2E",
    "notebook_bg": "#101C2C",
}

LIGHT = {
    "page": "#E8EEF3",
    "card": "#FFFFFF",
    "clock_top": "#D2F1E8",
    "clock_bottom": "#DCEBF7",
    "ink": "#12263A",
    "soft": "#40586D",
    "muted": "#6C8298",
    "accent": "#0C8F7C",
    "accent_strong": "#0E9C82",
    "accent_hover": "#0A7F6E",
    "accent_strong_hover": "#0B8A73",
    "on_accent": "#FFFFFF",
    "blue": "#3F7FD6",
    "blue_hover": "#3370C4",
    "on_blue": "#FFFFFF",
    "amber": "#C98A2E",
    "purple": "#8068D8",
    "track": "#DCE7EF",
    "btn": "#E4EDF4",
    "btn_hover": "#D5E3ED",
    "border": "rgba(18, 38, 58, 0.08)",
    "sep": "rgba(18, 38, 58, 0.10)",
    "weather": "#D2963B",
    "menu": "#FFFFFF",
    "input": "#F1F5F9",
    "notebook_bg": "#F4F7FA",
}

PALETTES = {"dark": DARK, "light": LIGHT}


def palette_for(settings):
    return PALETTES.get(settings.get("theme", "dark"), DARK)


def resolved_colors(settings):
    """Return the effective background colour for each card (None = clock gradient)."""
    pal = palette_for(settings)
    colors = settings.get("colors", {})
    shared = colors.get("shared")
    if not shared:
        shared = pal["card"]
    result = {}
    for card_id in CARD_IDS:
        if card_id == "clock":
            result[card_id] = colors.get("clock")  # None keeps the gradient
        else:
            result[card_id] = colors.get(card_id) or shared
    return result


def _label_rules(p, fg):
    def c(key, alpha=1.0):
        return rgba_css(p[key], fg * alpha)

    return f"""
window {{ font-family: "Noto Sans", "Ubuntu", "DejaVu Sans", sans-serif; }}
.primary {{ color: {c('ink')}; }}
.secondary {{ color: {c('soft')}; }}
.muted {{ color: {c('muted')}; }}
.accent {{ color: {c('accent')}; }}
.accent-green {{ color: {c('accent_strong')}; }}
.blue {{ color: {c('blue')}; }}
.amber {{ color: {c('amber')}; }}
.purple {{ color: {c('purple')}; }}
.dim-label {{ color: {c('muted')}; }}

.t-card {{ font-size: 18px; font-weight: 700; color: {c('ink')}; }}
.t-tag {{ font-size: 10.5px; font-weight: 700; }}
.t-tag.tag-accent {{ color: {c('accent')}; }}
.t-tag.tag-green {{ color: {c('accent_strong')}; }}
.t-tag.tag-blue {{ color: {c('blue')}; }}
.t-tag.tag-amber {{ color: {c('amber')}; }}
.t-tag.tag-purple {{ color: {c('purple')}; }}
.t-muted {{ color: {c('muted')}; }}
.t-soft {{ color: {c('soft')}; }}

/* --- clock card --- */
.clock-city {{ font-size: 13px; font-weight: 700; color: {c('accent')}; }}
.clock-time {{ font-size: 112px; font-weight: 700; color: {c('ink')}; }}
.clock-ampm {{ font-size: 26px; font-weight: 700; color: {c('accent')}; }}
.clock-date {{ font-size: 23px; font-weight: 500; color: {c('ink', 0.94)}; }}
.t-weather {{ font-size: 12.5px; font-weight: 500; color: {c('soft')}; }}
.t-weather-strong {{ font-size: 12.5px; font-weight: 600; color: {c('ink')}; }}
.t-weather-dot {{ font-size: 12.5px; color: {c('muted')}; }}
.t-asof {{ font-size: 11px; color: {c('muted')}; }}
.t-section {{ font-size: 10.5px; font-weight: 700; color: {c('accent')}; }}
.t-context {{ font-size: 11px; color: {c('muted')}; }}
.t-forecast-day {{ font-size: 13px; font-weight: 500; color: {c('soft')}; }}
.t-forecast-day.today {{ color: {c('accent')}; font-weight: 700; }}
.t-temp-high {{ font-size: 16.5px; font-weight: 700; color: {c('ink')}; }}
.t-temp-low {{ font-size: 13px; font-weight: 500; color: {c('muted')}; }}
.t-prayer-name {{ font-size: 12.5px; font-weight: 500; color: {c('soft')}; }}
.t-prayer-name.next {{ color: {c('accent')}; font-weight: 700; }}
.t-prayer-time {{ font-size: 17.5px; font-weight: 700; color: {c('ink')}; }}
.t-prayer-time.next {{ color: {c('accent')}; }}

/* --- media --- */
.t-media-title {{ font-size: 14.5px; font-weight: 700; color: {c('ink')}; }}
.t-media-sub {{ font-size: 12px; color: {c('muted')}; }}

/* --- screen time / day progress --- */
.t-stat {{ font-size: 26px; font-weight: 700; color: {c('ink')}; }}
.t-stat.accent {{ color: {c('accent')}; }}
.t-stat-label {{ font-size: 12px; color: {c('muted')}; }}
.t-note {{ font-size: 11.5px; color: {c('muted')}; }}
.t-breakdown {{ font-size: 12.5px; font-weight: 600; color: {c('ink', 0.92)}; }}
.t-day-left {{ font-size: 13px; color: {c('muted')}; }}

/* --- mail --- */
.t-empty-title {{ font-size: 14.5px; font-weight: 700; color: {c('ink')}; }}
.t-empty-text {{ font-size: 12.5px; color: {c('muted')}; }}
.t-mail-sender {{ font-size: 12.5px; font-weight: 700; color: {c('ink')}; }}
.t-mail-subject {{ font-size: 12px; color: {c('soft')}; }}
.t-mail-tag {{ font-size: 9.5px; font-weight: 700; color: {c('blue')}; }}

/* --- focus --- */
.t-focus-time {{ font-size: 42px; font-weight: 700; color: {c('ink')}; }}
.t-focus-caption {{ font-size: 12.5px; color: {c('soft')}; }}
.t-focus-duration {{ font-size: 11px; font-weight: 700; color: {c('soft')}; }}

/* --- top apps / top websites --- */
.t-card-hint {{ font-size: 11px; color: {c('muted')}; }}
.t-app-name {{ font-size: 13px; font-weight: 600; color: {c('ink')}; }}
.t-app-time {{ font-size: 12.5px; font-weight: 700; color: {c('accent')}; }}
.t-app-empty {{ font-size: 13.5px; font-weight: 600; color: {c('ink')}; }}
.t-site-title {{ font-size: 12.5px; font-weight: 600; color: {c('ink')}; }}
.t-site-host {{ font-size: 10.5px; color: {c('muted')}; }}
.t-site-visits {{ font-size: 12px; font-weight: 700; color: {c('blue')}; }}
.t-site-pin {{ font-size: 13.5px; font-weight: 700; color: {c('accent')}; }}
.t-site-empty {{ font-size: 13px; font-weight: 600; color: {c('ink')}; }}

/* --- mini layouts --- */
.mini-city {{ font-size: 11.5px; font-weight: 700; color: {c('accent')}; }}
.mini-city-pano {{ font-size: 12px; font-weight: 700; color: {c('accent')}; }}
.mini-time-pano {{ font-size: 84px; font-weight: 700; color: {c('ink')}; }}
.mini-ampm-pano {{ font-size: 20px; font-weight: 700; color: {c('accent')}; }}
.mini-date-pano {{ font-size: 17px; font-weight: 500; color: {c('soft')}; }}
.mini-temp-pano {{ font-size: 36px; font-weight: 700; color: {c('ink')}; }}
.mini-cond-pano {{ font-size: 15px; font-weight: 500; color: {c('soft')}; }}
.mini-asof {{ font-size: 11px; color: {c('muted')}; }}
.mini-time-port {{ font-size: 86px; font-weight: 700; color: {c('ink')}; }}
.mini-ampm-port {{ font-size: 20px; font-weight: 700; color: {c('accent')}; }}
.mini-date-port {{ font-size: 14.5px; font-weight: 500; color: {c('soft')}; }}
.mini-temp-port {{ font-size: 34px; font-weight: 700; color: {c('ink')}; }}
.mini-cond-port {{ font-size: 14.5px; font-weight: 500; color: {c('soft')}; }}
.mini-detail {{ font-size: 12.5px; font-weight: 500; color: {c('accent')}; }}
.mini-time-comp {{ font-size: 44px; font-weight: 700; color: {c('ink')}; }}
.mini-ampm-comp {{ font-size: 14px; font-weight: 700; color: {c('accent')}; }}
.mini-date-comp {{ font-size: 11px; color: {c('muted')}; }}
.mini-temp-comp {{ font-size: 21px; font-weight: 700; color: {c('ink')}; }}
.mini-cond-comp {{ font-size: 11.5px; font-weight: 500; color: {c('soft')}; }}
"""


def _widget_rules(p, fg, card_a):
    def c(key, alpha=1.0):
        return rgba_css(p[key], fg * alpha)

    return f"""
/* --- buttons --- */
.btn, button.btn {{
    border: none; box-shadow: none; text-shadow: none; -gtk-icon-shadow: none;
    background-image: none; border-radius: 999px; padding: 7px 18px;
    min-height: 0; min-width: 0; font-size: 13px; font-weight: 600;
}}
.btn:focus, button.btn:focus {{ outline: none; }}
.btn-focus {{ background-color: {rgba_css(p['accent_strong'], fg)}; color: {p['on_accent']}; }}
.btn-focus:hover {{ background-color: {rgba_css(p['accent_strong_hover'], fg)}; }}
.btn-focus label {{ color: {p['on_accent']}; font-weight: 700; }}
.btn-dark {{ background-color: {rgba_css(p['btn'], fg)}; color: {c('soft')}; }}
.btn-dark:hover {{ background-color: {rgba_css(p['btn_hover'], fg)}; }}
.btn-dark label {{ color: {c('soft')}; font-weight: 600; }}
.btn-soft {{ background-color: {rgba_css(p['btn'], fg)}; color: {c('ink')}; }}
.btn-soft:hover {{ background-color: {rgba_css(p['btn_hover'], fg)}; }}
.btn-soft label {{ color: {c('ink')}; font-weight: 600; }}
.btn-view {{ background-color: {rgba_css(p['blue'], fg)}; color: {p['on_blue']}; padding: 7px 16px; font-size: 12px; }}
.btn-view:hover {{ background-color: {rgba_css(p['blue_hover'], fg)}; }}
.btn-view label {{ color: {p['on_blue']}; font-weight: 700; }}
.btn-small {{ padding: 5px 12px; font-size: 11.5px; }}
button.btn.btn-step, .btn-step {{
    background-color: {rgba_css(p['btn'], fg)}; color: {c('soft')};
    padding: 0; min-width: 26px; min-height: 26px; border-radius: 999px;
    font-size: 16px; font-weight: 700;
}}
button.btn.btn-step:hover, .btn-step:hover {{ background-color: {rgba_css(p['btn_hover'], fg)}; }}
button.btn.btn-step:disabled, .btn-step:disabled {{ background-color: {rgba_css(p['track'], fg * 0.55)}; color: {c('muted', 0.6)}; }}
button.btn.btn-step label, .btn-step label {{ color: {c('soft')}; font-weight: 700; }}
button.btn.btn-step:disabled label, .btn-step:disabled label {{ color: {c('muted', 0.6)}; }}
.btn-round {{
    background-color: {rgba_css(p['track'], fg)}; color: {c('soft')};
    padding: 0; min-width: 36px; min-height: 36px; border-radius: 999px;
}}
.btn-round:hover {{ background-color: {rgba_css(p['btn_hover'], fg)}; }}
.btn-round:disabled {{ background-color: {rgba_css(p['track'], fg * 0.55)}; color: {c('muted', 0.6)}; }}
.btn-play {{
    background-color: {rgba_css(p['accent_strong'], fg)}; color: {p['on_accent']};
    padding: 0; min-width: 40px; min-height: 40px; border-radius: 999px;
}}
.btn-play:hover {{ background-color: {rgba_css(p['accent_strong_hover'], fg)}; }}
.btn-play:disabled {{ background-color: {rgba_css(p['track'], fg * 0.55)}; color: {c('muted', 0.6)}; }}
.btn-icon-card {{
    background-color: transparent; color: {c('soft')};
    padding: 0; min-width: 24px; min-height: 24px; border-radius: 999px;
    margin-top: -2px; margin-bottom: -2px;
}}
.btn-icon-card:hover {{ background-color: {rgba_css(p['btn_hover'], fg)}; }}
.btn-icon-card label {{ color: {c('soft')}; }}
.btn-icon-header {{
    background-color: {rgba_css(p['btn'], fg)}; color: {c('soft')};
    padding: 0; min-width: 34px; min-height: 34px; border-radius: 999px;
}}
.btn-icon-header:hover {{ background-color: {rgba_css(p['btn_hover'], fg)}; }}
.btn-icon-header label {{ color: {c('soft')}; }}

/* --- top apps / top websites rows --- */
.app-row, .site-row {{
    background-image: none; background-color: transparent; border: none;
    box-shadow: none; text-shadow: none; -gtk-icon-shadow: none;
    padding: 3px 7px; min-height: 0; border-radius: 10px;
}}
.app-row:hover, .site-row:hover {{ background-color: {rgba_css(p['btn'], fg * 0.85)}; }}
.app-row:active, .site-row:active {{ background-color: {rgba_css(p['btn_hover'], fg)}; }}
.app-row:focus, .site-row:focus {{ outline: none; }}
.app-row label, .site-row label {{ color: inherit; }}
.site-badge {{
    border-radius: 999px; min-width: 26px; min-height: 26px;
    font-size: 11px; font-weight: 700;
}}
.site-badge.badge-0 {{ background-color: {rgba_css(p['accent'], fg * 0.20)}; color: {c('accent')}; }}
.site-badge.badge-1 {{ background-color: {rgba_css(p['blue'], fg * 0.20)}; color: {c('blue')}; }}
.site-badge.badge-2 {{ background-color: {rgba_css(p['amber'], fg * 0.20)}; color: {c('amber')}; }}
.site-badge.badge-3 {{ background-color: {rgba_css(p['purple'], fg * 0.22)}; color: {c('purple')}; }}
"""


def build_css(settings):
    theme = settings.get("theme", "dark")
    p = PALETTES.get(theme, DARK)
    op = settings.get("opacity", {})
    dash_a = clamp(float(op.get("dashboard", 100)) / 100.0, 0.0, 1.0)
    card_a = clamp(float(op.get("card", 100)) / 100.0, 0.0, 1.0)
    fg_a = clamp(float(op.get("foreground", 100)) / 100.0, 0.1, 1.0)
    colors = resolved_colors(settings)
    colors_cfg = settings.get("colors", {})

    def fg_hex(key):
        return rgba_css(p[key], fg_a)

    card_rules = []
    for card_id in CARD_IDS:
        if card_id == "clock":
            continue
        colour = colors.get(card_id) or p["card"]
        card_rules.append(f".card-{card_id} {{ background-color: {rgba_css(colour, card_a)}; }}")
    clock_override = colors_cfg.get("clock")
    if clock_override:
        clock_rule = f"background-image: none; background-color: {rgba_css(clock_override, card_a)};"
        mini_rule = f"background-image: none; background-color: {rgba_css(clock_override, card_a)};"
    else:
        clock_rule = (
            "background-image: linear-gradient(to bottom right, "
            f"{rgba_css(p['clock_top'], card_a)}, {rgba_css(p['clock_bottom'], card_a)});"
        )
        mini_rule = (
            "background-image: linear-gradient(to bottom right, "
            f"{rgba_css(p['clock_top'], card_a)}, {rgba_css(p['clock_bottom'], card_a)});"
        )

    default_card = colors.get("media") or p["card"]
    # Opaque home-screen backdrop (replaces the wallpaper). Slightly deeper
    # than the page so the centred dashboard stands out.
    home_shift = -0.22 if theme != "light" else 0.05
    home_deep = shift_color(p["page"], home_shift)
    home_mid = shift_color(p["page"], home_shift * 0.45)

    return f"""
/* ===== auto generated by Manzar ===== */
window.manzar-window {{ background-color: transparent; }}
window.manzar-window.background {{ background-color: transparent; }}
window.manzar-window.home-mode {{ background-color: {p['page']}; }}
.home-root {{
    background-color: {p['page']};
    background-image: linear-gradient(135deg, {home_deep} 0%, {home_mid} 48%, {p['page']} 100%);
}}
.home-root .manzar-root {{
    border: 1px solid {rgba_css(p['accent'], 0.12)};
}}
.manzar-root {{
    background-color: {rgba_css(p['page'], dash_a)};
    border-radius: 24px;
    padding: 20px 24px 18px 24px;
}}
.manzar-root.compact {{ padding: 12px 14px 12px 14px; }}
.manzar-header {{ background-color: transparent; }}
.brand-title {{ font-size: 23px; font-weight: 800; color: {rgba_css(p['ink'], fg_a)}; }}
.t-status {{ font-size: 13px; font-weight: 700; color: {rgba_css(p['accent'], fg_a)}; }}
.card-wrap, .mini-wrap {{ background-color: transparent; }}
.card {{
    background-color: {rgba_css(default_card, card_a)};
    border-radius: 20px;
    border: 1px solid {p['border']};
    padding: 18px 22px 18px 22px;
}}
{chr(10).join(card_rules)}
.clock-card {{
    {clock_rule}
    border: 1px solid {rgba_css(p['accent'], 0.10)};
    padding: 20px 26px 18px 26px;
}}
.mini-root {{
    {mini_rule}
    border-radius: 22px;
    border: 1px solid {rgba_css(p['accent'], 0.10)};
    padding: 16px 22px;
}}
.manzar-sep {{ background-color: {rgba_css(p['ink'], fg_a * 0.10)}; min-height: 1px; }}
.manzar-sep-v {{ background-color: {rgba_css(p['ink'], fg_a * 0.12)}; min-width: 1px; }}
.tag-pill {{
    background-color: {rgba_css(p['btn'], fg_a)};
    border-radius: 999px; padding: 1px 8px;
}}
.tag-pill label {{ font-size: 9.5px; font-weight: 700; color: {rgba_css(p['blue'], fg_a)}; }}

/* ===== compact dashboard for smaller screens ===== */
.compact .card {{ padding: 13px 16px; }}
.compact .clock-card {{ padding: 14px 18px; }}
.compact .clock-time {{ font-size: 84px; }}
.compact .clock-date {{ font-size: 19px; }}
.compact .clock-ampm {{ font-size: 21px; }}
.compact .t-card {{ font-size: 16px; }}
.compact .t-stat {{ font-size: 23px; }}
.compact .t-focus-time {{ font-size: 34px; }}
.compact .t-media-title {{ font-size: 13px; }}
.compact .t-section, .compact .t-tag {{ font-size: 10px; }}
.compact .t-prayer-time {{ font-size: 15px; }}
.compact .t-temp-high {{ font-size: 14.5px; }}
.compact .t-temp-low {{ font-size: 12px; }}
.compact .t-forecast-day {{ font-size: 12px; }}
.compact .t-app-name {{ font-size: 12px; }}
.compact .t-app-time {{ font-size: 11.5px; }}
.compact .t-card-hint {{ font-size: 10.5px; }}
.compact .t-site-title {{ font-size: 11.5px; }}
.compact .t-site-host {{ font-size: 10px; }}
.compact .t-reset {{ font-size: 11px; }}
.compact .t-empty-title {{ font-size: 13px; }}
.compact .t-empty-text {{ font-size: 11.5px; }}
.compact .btn {{ padding: 5px 14px; font-size: 12px; }}
.compact .btn-view {{ padding: 5px 12px; font-size: 11px; }}

{_widget_rules(p, fg_a, card_a)}
{_label_rules(p, fg_a)}

/* ===== settings dialog ===== */
.settings-window {{
    background-color: {p['page']}; color: {fg_hex('ink')};
    font-family: "Noto Sans", "Ubuntu", "DejaVu Sans", sans-serif;
}}
.settings-window label {{ color: {fg_hex('ink')}; }}
.settings-window .dim-label {{ color: {fg_hex('muted')}; }}
.settings-window .settings-title {{ font-size: 19px; font-weight: 700; color: {fg_hex('ink')}; }}
.settings-window .settings-sub {{ font-size: 12px; color: {fg_hex('muted')}; }}
.settings-window .section-title {{ font-size: 14px; font-weight: 700; color: {fg_hex('ink')}; }}
.settings-window .row-title {{ font-size: 13px; font-weight: 600; color: {fg_hex('ink')}; }}
.settings-window .location-current {{ font-size: 16px; font-weight: 700; color: {fg_hex('accent')}; }}
.settings-window .value-label {{ font-size: 12px; font-weight: 600; color: {fg_hex('soft')}; min-width: 40px; }}
.settings-window .status-line {{ font-size: 12px; font-weight: 600; color: {fg_hex('soft')}; }}
.settings-window .status-ok {{ color: {fg_hex('accent_strong')}; }}
.settings-window .status-error {{ color: {fg_hex('amber')}; }}
.settings-window .code-block {{
    font-family: "DejaVu Sans Mono", "Liberation Mono", monospace; font-size: 11px;
    background-color: {p['input']}; color: {fg_hex('soft')};
    padding: 8px 10px; border-radius: 8px; border: 1px solid {p['border']};
}}
.settings-title {{ font-size: 19px; font-weight: 700; color: {fg_hex('ink')}; }}
.settings-sub {{ font-size: 12px; color: {fg_hex('muted')}; }}
.section-title {{ font-size: 14px; font-weight: 700; color: {fg_hex('ink')}; }}
.value-label {{ font-size: 12px; font-weight: 600; color: {fg_hex('soft')}; min-width: 40px; }}
.settings-window notebook {{ background-color: transparent; }}
.settings-window scrolledwindow, .settings-window viewport {{ background-color: transparent; border: none; }}
.settings-window list {{
    background-color: {p['input']}; border-radius: 10px; padding: 4px;
    border: 1px solid {p['border']};
}}
.settings-window list row {{ padding: 7px 10px; border-radius: 8px; background-color: transparent; }}
.settings-window list row:hover {{ background-color: {rgba_css(p['btn'], fg_a)}; }}
.settings-window colorbutton {{
    padding: 2px; min-width: 46px; min-height: 26px; border-radius: 8px;
    background-color: {rgba_css(p['btn'], fg_a)}; border: 1px solid {p['border']};
    box-shadow: none; background-image: none;
}}
.settings-window combobox button {{
    background-color: {p['input']}; color: {fg_hex('ink')}; border: 1px solid {p['border']};
    border-radius: 9px; padding: 6px 10px;
}}
.settings-window spinbutton button {{ border-radius: 7px; padding: 4px 8px; }}
.settings-window notebook header {{
    background-color: transparent; border: none; box-shadow: none; padding: 0;
}}
.settings-window notebook header tabs {{ background-color: transparent; }}
.settings-window notebook tab {{
    background-color: transparent; border: none; box-shadow: none;
    padding: 8px 14px; min-height: 0; outline: none;
}}
.settings-window notebook tab label {{ font-size: 12.5px; font-weight: 600; color: {fg_hex('muted')}; }}
.settings-window notebook tab:checked label {{ color: {fg_hex('accent')}; }}
.settings-window notebook tab:checked {{ box-shadow: inset 0 -2px {fg_hex('accent')}; }}
.settings-window notebook stack {{ background-color: transparent; }}
.settings-window entry, .settings-window spinbutton {{
    background-color: {p['input']}; color: {fg_hex('ink')};
    border: 1px solid {p['border']}; border-radius: 9px;
    padding: 6px 10px; min-height: 20px; box-shadow: none;
    caret-color: {fg_hex('ink')};
}}
.settings-window spinbutton entry {{ border: none; background: transparent; padding: 0; }}
.settings-window entry:focus {{ border-color: {rgba_css(p['accent'], 0.6)}; }}
.settings-window button {{
    background-image: none; background-color: {rgba_css(p['btn'], 1.0)};
    color: {fg_hex('ink')}; border: none; box-shadow: none; text-shadow: none;
    -gtk-icon-shadow: none; border-radius: 9px; padding: 6px 14px; min-height: 20px;
    font-size: 12.5px; font-weight: 600;
}}
.settings-window button:hover {{ background-color: {rgba_css(p['btn_hover'], 1.0)}; }}
.settings-window button:disabled {{ background-color: {rgba_css(p['track'], 0.5)}; color: {fg_hex('muted')}; }}
.settings-window button.suggested-action {{ background-color: {rgba_css(p['accent'], 1.0)}; color: {p['on_accent']}; }}
.settings-window button.suggested-action label {{ color: {p['on_accent']}; }}
.settings-window button.suggested-action:hover {{ background-color: {rgba_css(p['accent_hover'], 1.0)}; }}
.settings-window button label {{ color: {fg_hex('ink')}; }}
.settings-window button.suggested-action label {{ color: {p['on_accent']}; }}
.settings-window checkbutton, .settings-window radiobutton {{ color: {fg_hex('ink')}; }}
.settings-window checkbutton label, .settings-window radiobutton label {{ color: {fg_hex('ink')}; font-size: 12.5px; }}
.settings-window list {{ background-color: {p['input']}; border-radius: 10px; color: {fg_hex('ink')}; }}
.settings-window list row {{ padding: 7px 10px; border-radius: 8px; }}
.settings-window list row:selected {{ background-color: {rgba_css(p['btn_hover'], 1.0)}; }}
.settings-window list row label {{ color: {fg_hex('ink')}; }}
.settings-window list row label.dim-label {{ color: {fg_hex('muted')}; }}
.settings-window list row:selected label {{ color: {fg_hex('ink')}; }}
.settings-window scrolledwindow {{ border-radius: 10px; }}
.settings-window scale trough {{
    background-color: {rgba_css(p['track'], 1.0)}; border: none; border-radius: 5px;
    min-height: 5px; box-shadow: none;
}}
.settings-window scale highlight {{
    background-color: {rgba_css(p['accent'], 1.0)}; border-radius: 5px; border: none;
}}
.settings-window scale slider {{
    background-image: none; background-color: {rgba_css(p['ink'], 1.0)};
    border: none; box-shadow: none; min-width: 15px; min-height: 15px;
    margin: -6px; border-radius: 999px;
}}
.settings-window frame > border {{ border: none; }}
.settings-window combobox button {{ border-radius: 9px; }}
.settings-window separator {{ background-color: {rgba_css(p['ink'], 0.09)}; min-height: 1px; }}
.settings-window colorbutton button {{
    min-width: 26px; min-height: 22px; padding: 2px; border-radius: 7px;
    border: 1px solid {p['border']};
}}
.menu-frame {{ padding: 0; }}
menu {{
    background-color: {p['menu']}; border: 1px solid {p['border']};
    border-radius: 12px; padding: 6px; color: {fg_hex('ink')};
}}
menu menuitem {{
    padding: 6px 10px; border-radius: 7px; min-height: 20px;
}}
menu menuitem label {{ color: {fg_hex('ink')}; font-size: 12.5px; }}
menu menuitem:hover {{ background-color: {rgba_css(p['btn_hover'], 1.0)}; }}
menu menuitem:disabled label {{ color: {fg_hex('muted')}; }}
menu menuitem arrow {{ color: {fg_hex('soft')}; }}
menu separator {{ background-color: {rgba_css(p['ink'], 0.09)}; min-height: 1px; margin: 4px 2px; }}
tooltip {{
    background-color: {p['menu']}; color: {fg_hex('ink')};
    border: 1px solid {p['border']}; border-radius: 8px;
}}
tooltip label {{ color: {fg_hex('ink')}; font-size: 12px; }}
"""
